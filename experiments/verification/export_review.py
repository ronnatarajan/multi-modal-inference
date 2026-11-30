"""Export exact checkpoint assertions for the existing browser annotator."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

from workflow import claim_texts, read, save


def export(run, destination, round_count):
    manifest = read(run / "manifest.json")
    snapshots = [read(path) for path in sorted(run.glob(f"video-*/k{round_count}-snapshot.json"))]
    by_video = {row["video"]: row for row in snapshots}
    order = manifest["video_order"]
    if len(snapshots) != len(order) or set(by_video) != set(order):
        raise ValueError(f"Incomplete or duplicate k={round_count} snapshots")
    identity = json.dumps([str(run.resolve()), manifest, snapshots], sort_keys=True)
    name = "claims-" + hashlib.sha256(identity.encode()).hexdigest()[:16]
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    claims_path = destination / f"{name}.csv"
    research_path = destination / f"{name}.research.json"
    rows = []
    for video in order:
        for i, claim in enumerate(claim_texts(by_video[video]["final_claims"]), 1):
            rows.append((video, f"{name}/{video}/{i}", claim, "", ""))
    if not research_path.exists():
        save(research_path, {"run": str(run.resolve()), "k": round_count,
                             "claims_file": claims_path.name, "videos": by_video})
    if not claims_path.exists():
        temp = claims_path.with_suffix(".tmp")
        with temp.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(["video", "assertion_id", "assertion", "label", "note"])
            writer.writerows(rows)
        temp.replace(claims_path)
    print(f"{claims_path} · {len(rows)} claims across {len(order)} videos "
          f"({len({row[0] for row in rows})} with claims), "
          f"{sum(len(row['predictions']) for row in snapshots)} predictions")
    return claims_path, research_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    for k in (3, 5):
        export(args.run, args.destination, k)
