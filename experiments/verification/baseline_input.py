"""Load the exact saved descriptions and assertions."""
import json
from workflow import claim_texts


def load_baseline(path, items):
    missing = {row["qid"]: row for row in items}
    videos = {}
    with path.open() as stream:
        for line in stream:
            row = json.loads(line)
            expected = missing.pop(row["qid"], {})
            if any(row[key] != expected.get(key) for key in
                   ("video", "fact", "inference_A", "inference_B", "answer")):
                raise ValueError(f"Baseline question mismatch: {row['qid']}")
            video = row["video"]
            seed = {key: row[key] for key in ("description", "assertions")}
            if row.get("decompose_failed") or not seed["description"].strip() or not claim_texts(seed["assertions"]):
                raise ValueError(f"Incomplete baseline inputs: {video}")
            if videos.setdefault(video, seed) != seed:
                raise ValueError(f"Inconsistent baseline inputs: {video}")
    if missing:
        raise ValueError("Baseline is missing dataset questions")
    return videos
