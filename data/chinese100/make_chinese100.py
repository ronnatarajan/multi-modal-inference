"""Build data/chinese100: 100 random Chinese VIBE clips and all of their questions, sampled like data/test100.

The Chinese clips are the VIBE clips not in data/sampled100/english_videos.json (158 clips; see
data/sampled100/README.md for how language was determined). They are sorted by clip number, shuffled with a
fixed seed (577, as for test391/test100), and the first 100 are kept, with every question on each clip, so
everyone gets the same set.

Run from the repo root, with vibe/ in place:
    python3 data/chinese100/make_chinese100.py
"""
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "chinese100"
SEED = 577
N_CLIPS = 100

english = set(json.load(open(ROOT / "data" / "sampled100" / "english_videos.json"))["videos"])
items = [json.loads(line) for line in open(ROOT / "vibe" / "vibe_task.jsonl")]

by_video = {}
for item in items:
    if item["video"] not in english:
        by_video.setdefault(item["video"], []).append(item)

videos = sorted(by_video, key=lambda v: int(v.split("_")[1].split(".")[0]))
random.Random(SEED).shuffle(videos)
videos = videos[:N_CLIPS]

with open(OUT / "vibe_task.jsonl", "w") as f:
    for v in videos:
        for item in by_video[v]:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
(OUT / "video_ids.txt").write_text("\n".join(videos) + "\n")

# The runner reads <data>/videos/<file>. Link to the full dataset instead of copying clips into git.
link = OUT / "videos"
if not link.exists():
    link.symlink_to(Path("..") / ".." / "vibe" / "videos")

n = sum(len(by_video[v]) for v in videos)
print(f"wrote {n} questions on {len(videos)} Chinese clips (of {len(by_video)}) to {OUT.relative_to(ROOT)}/")
