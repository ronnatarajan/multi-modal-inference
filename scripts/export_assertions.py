"""Export one run's assertions to a CSV for hallucination annotation, one row per assertion.

Each clip is decomposed once, so its assertions repeat in every question row for that clip;
this keeps the first copy per clip, in data/test100/video_ids.txt order.

Usage (from the repo root):
    python3 scripts/export_assertions.py results/test100/describe_speaker_and_surroundings.jsonl \
        results/annotation/baseline_assertions.csv
    python3 scripts/export_assertions.py results/test100/mainprompt_v3.jsonl \
        results/annotation/v3_assertions.csv
"""
import csv
import json
import sys
from pathlib import Path


def main(run_path, out_path, ids_path="data/test100/video_ids.txt"):
    per_video = {}
    for line in open(run_path):
        row = json.loads(line)
        per_video.setdefault(row["video"], row["assertions"])

    order = [l.strip() for l in open(ids_path) if l.strip()]
    missing = [v for v in order if v not in per_video]
    if missing:
        sys.exit(f"{len(missing)} clips from {ids_path} are not in {run_path}, e.g. {missing[:3]}")

    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(out_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["video", "assertion_id", "assertion", "label", "note"])
        for video in order:
            claims = [l.strip()[2:].strip() for l in per_video[video].splitlines() if l.strip().startswith("- ")]
            for i, claim in enumerate(claims, 1):
                w.writerow([video, f"{Path(video).stem}_{i}", claim, "", ""])
                n += 1
    print(f"{n} assertions from {len(order)} clips -> {out_path}")


if __name__ == "__main__":
    main(*sys.argv[1:])
