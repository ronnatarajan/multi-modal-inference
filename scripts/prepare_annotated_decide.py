"""Prepare the two test100 v3 annotation conditions without model calls."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

FIELDS = ("qid", "video", "fact", "inference_A", "inference_B", "answer")


def jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def index(rows, fields):
    result = {}
    for row in rows:
        key = tuple(row[field] for field in fields)
        if key in result:
            raise ValueError(f"Duplicate key: {key}")
        result[key] = row
    return result


def check_keys(left, right):
    if left.keys() != right.keys():
        raise ValueError(f"Missing: {sorted(left.keys()-right.keys())}; unexpected: {sorted(right.keys()-left.keys())}")


def prepare(root, output):
    annotation = root / "results/annotation"
    with (annotation / "v3_assertions.csv").open(newline="") as stream:
        claims = index(csv.DictReader(stream), ("video", "assertion_id"))
    labels = index(jsonl(annotation / "labels/v3_assertions__merged.jsonl"), ("video", "assertion_id"))
    check_keys(claims, labels)
    supported, labeled = defaultdict(list), defaultdict(list)
    for key, claim in claims.items():
        video, _ = key
        label = labels[key]["label"]
        if label not in ("supported", "contradicted"):
            raise ValueError(f"Invalid label for {key}: {label}")
        bullet = claim["assertion"]
        labeled[video].append(f"- [{label.upper()}] {bullet}")
        if label == "supported":
            supported[video].append(f"- {bullet}")

    counts = Counter()
    dataset = jsonl(root / "data/test100/vibe_task.jsonl")
    for row in dataset:
        task = row["task_id"]
        row["qid"] = f"{task}_{counts[task]}"
        counts[task] += 1
    questions = index(jsonl(root / "results/test100/mainprompt_v3.jsonl"), ("qid",))
    reference = index(dataset, ("qid",))
    check_keys(questions, reference)
    for key, row in questions.items():
        if any(row[field] != reference[key][field] for field in FIELDS):
            raise ValueError(f"Question mismatch: {key}")
    videos = {row["video"] for row in questions.values()}
    if set(supported) != videos or set(labeled) != videos:
        raise ValueError("Claims must cover every question video with supported evidence")
    output.mkdir(parents=True, exist_ok=False)
    legend = "[SUPPORTED] claims are backed by the clip. [CONTRADICTED] claims should not be treated as evidence.\n"
    for name, groups, prefix in (("supported_only", supported, ""), ("labeled", labeled, legend)):
        with (output / f"v3_{name}.jsonl").open("x") as stream:
            for row in questions.values():
                record = {field: row[field] for field in FIELDS}
                record["assertions"] = prefix + "\n".join(groups[row["video"]])
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"{len(videos)} videos, {len(questions)} questions, {Counter(r['label'] for r in labels.values())}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    prepare(Path(__file__).resolve().parents[1], parser.parse_args().output)
