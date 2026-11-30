"""Build data/test100: 100 random clips from data/test391 (all of their questions), for annotation.

data/test391 holds the 175 English clips that are not in data/sampled100, already shuffled with a fixed
seed (577, see data/test391/make_test.py). Its first 100 clips are therefore a seeded random sample of
those 175; this keeps them, in the same order, with every question on each clip.

Run from the repo root:
    python3 data/test100/make_test100.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "data" / "test391"
OUT = ROOT / "data" / "test100"
N_CLIPS = 100

videos = [l.strip() for l in open(SRC / "video_ids.txt") if l.strip()][:N_CLIPS]
keep = set(videos)
items = [json.loads(l) for l in open(SRC / "vibe_task.jsonl")]

with open(OUT / "vibe_task.jsonl", "w") as f:
    for item in items:
        if item["video"] in keep:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
(OUT / "video_ids.txt").write_text("\n".join(videos) + "\n")

# The runner reads <data>/videos/<file>. Link to the full dataset instead of copying clips into git.
link = OUT / "videos"
if not link.exists():
    link.symlink_to(Path("..") / ".." / "vibe" / "videos")

sampled100 = {json.loads(l)["video"] for l in open(ROOT / "data" / "sampled100" / "vibe_task.jsonl")}
assert not keep & sampled100
n = sum(item["video"] in keep for item in items)
print(f"wrote {n} questions on {len(videos)} clips to {OUT.relative_to(ROOT)}/ (no clip overlap with sampled100)")
