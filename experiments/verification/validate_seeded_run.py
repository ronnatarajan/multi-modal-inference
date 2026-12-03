"""Check checkpoint coverage and the exact saved inputs used for a seeded run."""
import argparse
import json
from pathlib import Path

from workflow import read


def validate(run, expected_clips):
    manifest = read(run / "manifest.json")
    videos = manifest["video_order"]
    if len(videos) != expected_clips:
        raise ValueError("Unexpected clip count")
    source = {}
    with Path(manifest["baseline"]["path"]).open() as stream:
        for line in stream:
            row = json.loads(line)
            source.setdefault(row["video"], []).append(row)
    for k in (3, 5):
        correct = unparsed = total = 0
        for i, video in enumerate(videos):
            directory = run / f"video-{i:05d}"
            baseline = source[video]
            if (read(directory / "initial.json")["value"] != baseline[0]["description"]
                or read(directory / "k0-decompose.json")["value"] != baseline[0]["assertions"]
                or (directory / "k0-snapshot.json").exists()):
                raise ValueError(f"Seed or k=0 decision mismatch for {video}")
            snapshot = read(directory / f"k{k}-snapshot.json")
            if snapshot["video"] != video or snapshot["k"] != k:
                raise ValueError(f"Wrong checkpoint for {video}")
            if snapshot["final_claims"] != read(directory / f"k{k}-decompose.json")["value"]:
                raise ValueError(f"Checkpoint assertions differ for {video}")
            predictions = snapshot["predictions"]
            if [row["qid"] for row in predictions] != [row["qid"] for row in baseline]:
                raise ValueError(f"Question coverage differs for {video}")
            for row, reference in zip(predictions, baseline):
                for field in ("fact", "inference_A", "inference_B", "answer"):
                    if row[field] != reference[field]:
                        raise ValueError(f"Question metadata differs for {row['qid']}")
            total += len(predictions)
            correct += sum(row["correct"] for row in predictions)
            unparsed += sum(row["pred"] is None for row in predictions)
        if expected_clips == 100 and total != 238:
            raise ValueError("Expected 238 questions")
        print(f"k={k}: {len(videos)} clips, {correct}/{total} correct, {unparsed} unparseable")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("clips", type=int)
    args = parser.parse_args()
    validate(args.run, args.clips)
