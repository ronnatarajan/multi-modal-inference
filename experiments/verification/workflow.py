"""Resumable Stage 2 orchestration, independent of model imports."""
import json
import random
import re
import time
import uuid
from collections import defaultdict
from pathlib import Path

MODALITIES = {"visual", "audio", "audio_visual"}
ACTIONS = {"supported", "needs_update", "delete", "unclear"}
ANNOTATION_ROUNDS = {0, 3, 5}


def save(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def read(path):
    return json.loads(path.read_text())


def step(directory, name, call, validate, attempts=2):
    """Persist each successful step and retain failures across resumes."""
    path = directory / f"{name}.json"
    if path.exists():
        return read(path)["value"]
    error_path = directory / f"{name}.errors.json"
    errors = read(error_path) if error_path.exists() else []
    for _ in range(attempts):
        start = time.monotonic()
        raw = None
        try:
            raw = call()
            value = validate(raw)
        except (Exception, KeyboardInterrupt) as error:
            # Error types are safe to store even for HTTP/client failures.
            errors.append({"type": type(error).__name__, "raw": raw,
                           "seconds": time.monotonic() - start})
            save(error_path, errors)
            if isinstance(error, KeyboardInterrupt):
                raise
        else:
            save(path, {"raw": raw, "value": value, "seconds": time.monotonic() - start})
            return value
    raise RuntimeError(f"{name} failed after {attempts} attempts. See {error_path}")


def object_json(raw, *, allow_array=False):
    # Some models wrap otherwise valid JSON in a single Markdown fence.
    raw = raw.strip()
    if raw.startswith("```"):
        match = re.fullmatch(r"```(?:json)?\s*\n(.*?)\n```", raw, re.DOTALL)
        if not match:
            raise ValueError("Invalid JSON fence")
        raw = match[1]

    def distinct(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("Duplicate JSON key")
        return obj

    value = json.loads(raw, object_pairs_hook=distinct)
    if not isinstance(value, dict) and not (allow_array and isinstance(value, list)):
        raise ValueError("Expected JSON object")
    return value


def claim_texts(raw):
    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    if any(not line.startswith("- ") or not line[2:].strip() for line in lines):
        raise ValueError("Expected one '- ' assertion per line")
    return [line[2:].strip() for line in lines]


def claim_ids(texts, number):
    return [{"claim_id": f"r{number}_c{i}", "text": text}
            for i, text in enumerate(texts, 1)]


def modalities(raw, claims):
    labels = object_json(raw)
    if set(labels) != {claim["claim_id"] for claim in claims}:
        raise ValueError("Modality IDs must exactly match claims")
    if any(label not in MODALITIES for label in labels.values()):
        raise ValueError("Invalid modality")
    return [dict(claim, modality=labels[claim["claim_id"]]) for claim in claims]


def by_claim(rows, claims):
    if not isinstance(rows, list) or len(rows) != len(claims):
        raise ValueError("Expected one row per claim")
    index = {row["claim_id"]: row for row in rows}
    if set(index) != {claim["claim_id"] for claim in claims}:
        raise ValueError("Unknown, duplicate or missing claim ID")
    return [index[claim["claim_id"]] for claim in claims]


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected nonempty text")
    return value


def judgments(raw, claims):
    payload = object_json(raw, allow_array=True)
    rows = by_claim(payload if isinstance(payload, list) else payload["judgments"], claims)
    for row in rows:
        action = row["action"]
        if action not in ACTIONS:
            raise ValueError("Invalid action")
        text(row["evidence"])
        correction = row.get("correction")
        if action == "needs_update":
            original = next(claim for claim in claims if claim["claim_id"] == row["claim_id"])
            if isinstance(correction, str) and "text" in original:
                normalize = lambda value: " ".join(value.casefold().split()).rstrip(".!?")
                if normalize(correction) == normalize(original["text"]):
                    raise ValueError("Correction repeats the original claim")
            if "\n" in text(correction) or "\r" in correction:
                raise ValueError("Correction must be one observation")
        elif correction is not None:
            raise ValueError("Unexpected correction")
    return rows


def verify_with_repair(models, video, claims, directory):
    """Retry invalid judgments only when the original response covers each ID."""
    failure = directory / "verify.errors.json"
    previous = read(failure)[-1]["raw"] if failure.exists() else None
    raw = None
    if previous:
        try:
            payload = object_json(previous, allow_array=True)
            by_claim(payload if isinstance(payload, list) else payload["judgments"], claims)
        except (ValueError, KeyError, TypeError):
            pass
        else:
            raw = previous
    if raw is None:
        raw = models.verify(video, claims)
    try:
        judgments(raw, claims)
        return raw
    except (ValueError, KeyError, TypeError):
        try:
            payload = object_json(raw, allow_array=True)
            rows = by_claim(payload if isinstance(payload, list) else payload["judgments"], claims)
        except (ValueError, KeyError, TypeError):
            return raw  # Let the checkpoint validator record the original failure.

    invalid, valid = [], {}
    for claim, row in zip(claims, rows):
        try:
            judgments(json.dumps([row]), [claim])
        except (ValueError, KeyError, TypeError):
            invalid.append(claim)
        else:
            valid[claim["claim_id"]] = row
    if not invalid or not valid:
        return raw
    audit_path = directory / "verify-repair-audit.json"
    audit = read(audit_path) if audit_path.exists() else []
    invalid_ids = {claim["claim_id"] for claim in invalid}
    rejected = [row for row in rows if row["claim_id"] in invalid_ids]
    retry = models.verify(video, invalid, feedback=rejected)
    audit.append({"original": raw, "retry": retry, "retried_ids": sorted(invalid_ids)})
    save(audit_path, audit)
    valid.update((row["claim_id"], row) for row in judgments(retry, invalid))
    return json.dumps({"judgments": [valid[c["claim_id"]] for c in claims]}, ensure_ascii=False)


def edit_plan(claims, verdicts):
    edits = []
    for claim, verdict in zip(claims, verdicts):
        action = verdict["action"]
        replacement = {"supported": claim["text"],
                       "needs_update": verdict.get("correction")}.get(action)
        edits.append({"claim_id": claim["claim_id"], "action": action, "text": replacement})
    return edits


def revision(raw, edits):
    result = object_json(raw)
    expected = [edit["text"].strip() for edit in edits if edit["text"] is not None]
    if result["edits"] != edits or claim_texts(result["description"]) != expected:
        raise ValueError("Revision must match the evidence-backed edit plan")
    return result


def checked_assertions(raw, strict, has_description):
    if strict and not claim_texts(raw) and has_description:
        raise ValueError("Expected observations for a nonempty description")
    return raw


def decisions(rows, questions):
    if [row["qid"] for row in rows] != [question["qid"] for question in questions]:
        raise ValueError("Decision IDs differ from the input questions")
    return rows


def run(directory, items, rounds, models, baseline=None):
    """Models expose describe, decompose, classify, verify, revise and decide."""
    groups = defaultdict(list)
    for item in items:
        groups[item["video"]].append(item)

    for index, (video, questions) in enumerate(groups.items()):
        work = directory / f"video-{index:05d}"
        work.mkdir(exist_ok=True)
        if all((work / f"k{k}-snapshot.json").exists() for k in rounds):
            continue
        carry = None
        seed = baseline[video] if baseline is not None else None
        description = step(work, "initial",
                           lambda: seed["description"] if seed else models.describe(video), text)
        for k in range(max(rounds) + 1):
            # Finalizing a snapshot and beginning the next round use the same decomposition.
            number = k + 1
            assertions = step(
                work, f"k{k}-decompose",
                lambda: (carry if carry is not None else
                         seed["assertions"] if seed and k == 0 else
                         models.decompose(description) if description.strip() else ""),
                lambda raw: checked_assertions(raw, max(rounds) > 0, bool(description.strip())),
            )
            if k in rounds:
                snapshot = work / f"k{k}-snapshot.json"
                if not snapshot.exists():
                    predictions = step(
                        work, f"k{k}-decision", lambda: models.decide(assertions, questions),
                        lambda rows: decisions(rows, questions),
                    )
                    save(snapshot, {"video": video, "k": k, "description": description,
                                    "final_claims": assertions, "predictions": predictions})
            if k == max(rounds):
                break

            round_path = work / f"round-{number}"
            round_path.mkdir(exist_ok=True)
            inputs = round_path / "input.json"
            if not inputs.exists():
                save(inputs, {"description": description, "assertions": assertions})
            claims = claim_ids(claim_texts(assertions), number)
            claims = step(round_path, "claims",
                          lambda: models.classify(claims) if claims else "{}",
                          lambda raw: modalities(raw, claims))
            verdicts = step(round_path, "verify",
                            lambda: verify_with_repair(models, video, claims, round_path) if claims else '{"judgments":[]}',
                            lambda raw: judgments(raw, claims))
            edits = edit_plan(claims, verdicts)
            if all(row["action"] == "supported" for row in verdicts):
                result = step(round_path, "revise", lambda: None,
                              lambda _: {"description": description, "edits": edits,
                                         "skipped": "all claims supported or empty"})
            else:
                result = step(round_path, "revise",
                              lambda: models.revise(description, claims, verdicts, edits),
                              lambda raw: revision(raw, edits))
            carry = assertions if result["description"] == description else None
            description = result["description"]


def export(directory):
    sample, private = [], {}
    for path in sorted(directory.glob("video-*/k*-snapshot.json")):
        snapshot = read(path)
        if snapshot["k"] not in ANNOTATION_ROUNDS:
            continue
        output_id = uuid.uuid4().hex
        claims = [{"claim_id": f"c{i}", "text": claim, "label": None}
                  for i, claim in enumerate(claim_texts(snapshot["final_claims"]), 1)]
        sample.append({"output_id": output_id, "claims": claims})
        private[output_id] = {"video": snapshot["video"], "k": snapshot["k"],
                              "condition": "baseline" if snapshot["k"] == 0 else "verification"}
    random.SystemRandom().shuffle(sample)
    # Each export is independent and retains its matching private map.
    destination = directory / f"annotation-{uuid.uuid4().hex}"
    destination.mkdir(mode=0o700)
    save(destination / "blinded.json", sample)
    mapping = destination / "private-mapping.json"
    mapping.touch(mode=0o600)
    save(mapping, private)
    mapping.chmod(0o600)
    return destination
