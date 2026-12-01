"""Direct timeline generation and verification, without claim decomposition."""
from collections import defaultdict
import json

from workflow import decisions, judgments, object_json, save, step, text

KINDS = {"speech", "face", "body", "surroundings"}


def observation_key(value):
    return " ".join(value.casefold().split()).rstrip(".!?")


def repeated_observations(claims):
    matches = defaultdict(list)
    for claim in claims:
        matches[claim["kind"], observation_key(claim["text"])].append(claim)
    return [
        [{"claim_id": c["claim_id"], "moment": c["moment"]} for c in group]
        for group in matches.values() if len({c["moment"] for c in group}) > 1
    ]


def validate_claims(claims):
    if len(claims) > 24:
        raise ValueError("Timeline exceeds 24 observations")
    within_moment = set()
    for claim in claims:
        value = text(claim["text"])
        if len(value) > 240 or len(value.splitlines()) != 1 or claim["kind"] not in KINDS:
            raise ValueError("Expected a short, typed observation")
        normalized = observation_key(value)
        key = (claim["moment"], normalized)
        if key in within_moment:
            raise ValueError("Repeated timeline observation")
        within_moment.add(key)


def initial_timeline(raw):
    payload = object_json(raw, allow_array=True)
    moments = payload if isinstance(payload, list) else payload["moments"]
    if not isinstance(moments, list) or not 1 <= len(moments) <= 6:
        raise ValueError("Expected 1–6 moments")
    claims = []
    for moment, item in enumerate(moments, 1):
        observations = item["observations"]
        if not isinstance(observations, list) or not observations:
            raise ValueError("Expected observations in every moment")
        for row in observations:
            claims.append({"claim_id": f"c{len(claims) + 1}", "moment": moment,
                           "kind": row["kind"], "text": row["text"]})
    validate_claims(claims)
    return {"claims": claims, "groups": [[i] for i in range(1, len(moments) + 1)],
            "timing_status": "proposed"}


class TimingDisagreement(ValueError):
    pass


def checked_timing(timing, old_groups, claims, retained):
    status, groups, moves = (timing.get(key) for key in ("status", "groups", "moves"))
    moments = {m for group in old_groups for m in group}
    if not isinstance(groups, list) or any(
        not isinstance(group, list) or not group or any(type(m) is not int for m in group)
        for group in groups
    ):
        raise TimingDisagreement("Malformed timing groups")
    if (status not in ("supported", "needs_update", "unclear")
        or sorted(m for group in groups for m in group) != sorted(moments)
        or not isinstance(moves, dict) or not set(moves) <= retained):
        raise TimingDisagreement("Invalid timing status, group membership, or move claim ID")
    invalid = [m for m in moves.values() if type(m) is not int or m not in moments]
    if invalid:
        raise TimingDisagreement(f"Invalid move destinations: {invalid}")
    original_moments = {claim["claim_id"]: claim["moment"] for claim in claims}
    effective_moves = {key: moment for key, moment in moves.items()
                       if original_moments[key] != moment}
    if (groups != old_groups or bool(effective_moves)) != (status == "needs_update"):
        raise TimingDisagreement("Timing action and edit disagree")
    return status, groups, effective_moves


def checked_verification(raw, timeline, *, allow_unclear_fallback=False):
    reply = object_json(raw)
    claims = timeline["claims"]
    rows = judgments(raw, claims)
    timing = reply.get("timing")
    old_groups = timeline["groups"]
    retained = {row["claim_id"] for row in rows if row["action"] in {"supported", "needs_update"}}
    try:
        if not isinstance(timing, dict):
            raise TimingDisagreement("Missing or malformed timing object")
        status, groups, effective_moves = checked_timing(timing, old_groups, claims, retained)
    except TimingDisagreement as error:
        if not allow_unclear_fallback:
            raise
        status, groups, effective_moves = "unclear", old_groups, {}
        timing = {"status": status, "groups": groups, "moves": {},
                  "missing_evidence": str(error), "fallback": "invalid_timing"}
    revised = []
    for claim, row in zip(claims, rows):
        if claim["claim_id"] in retained:
            revised.append(dict(claim, moment=effective_moves.get(claim["claim_id"], claim["moment"]),
                                text=row.get("correction") or claim["text"]))
    active = {claim["moment"] for claim in revised}
    groups = [[m for m in group if m in active] for group in groups]
    groups = [group for group in groups if group]
    validate_claims(revised)
    return {"judgments": rows, "timing": timing,
            "timeline": {"claims": revised, "groups": groups, "timing_status": status},
            "converged": status == "supported" and all(r["action"] == "supported" for r in rows)}


def verify_round(folder, models, video, timeline):
    feedback = None

    def generate():
        if feedback is None:
            return models.verify_timeline(video, timeline)
        return models.verify_timeline(video, timeline, feedback=feedback)

    def validate(raw):
        nonlocal feedback
        try:
            return checked_verification(raw, timeline, allow_unclear_fallback=feedback is not None)
        except TimingDisagreement as error:
            moments = sorted(m for group in timeline["groups"] for m in group)
            feedback = (
                f"{error}. Valid moment IDs are {moments}. Use needs_update only for an actual reorder, grouping change, "
                "or claim move. For supported or unclear, keep the input groups and "
                "return an empty moves object. Recheck against the clip."
            )
            raise

    return step(folder, "verify", generate, validate)


def render(timeline):
    uncertain = " (timing uncertain)" if timeline["timing_status"] == "unclear" else ""
    return "\n".join(f"- Moment {i}{uncertain}: {claim['text']}"
                     for i, group in enumerate(timeline["groups"], 1)
                     for claim in timeline["claims"] if claim["moment"] in group)


def run(directory, items, rounds, models):
    by_video = defaultdict(list)
    for item in items:
        by_video[item["video"]].append(item)
    for index, (video, questions) in enumerate(by_video.items()):
        work = directory / f"video-{index:05d}"
        work.mkdir(exist_ok=True)
        timeline = step(work, "initial", lambda: models.describe(video), initial_timeline)
        actual, converged = 0, False
        for k in range(max(rounds) + 1):
            if k and not converged and timeline["claims"]:
                folder = work / f"round-{k}"
                folder.mkdir(exist_ok=True)
                path = folder / "input.json"
                if not path.exists():
                    save(path, timeline)
                result = verify_round(folder, models, video, timeline)
                timeline, converged = result["timeline"], result["converged"]
                actual = k
            if k not in rounds:
                continue
            snapshot = work / f"k{k}-snapshot.json"
            if snapshot.exists():
                continue
            assertions = render(timeline)
            predictions = step(work, f"rounds-{actual}-decision",
                               lambda: models.decide(assertions, questions),
                               lambda rows: decisions(rows, questions))
            save(snapshot, {"video": video, "k": k, "actual_rounds": actual,
                            "converged": converged, "timeline": timeline,
                            "description": json.dumps(timeline, ensure_ascii=False),
                            "final_claims": assertions, "predictions": predictions})
