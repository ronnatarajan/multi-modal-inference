"""Build data/nonliteral: VIBE questions whose correct answer is a non-literal reading of the cue
(sarcasm or contradiction: the cue's usual meaning is not what it means here). Proposal §4.6.

Chosen from the question text and VIBE's correct answers only, never from model outputs, so the subset is
fixed before any model is scored on it. A question is kept if its CORRECT interpretation:

1. names sarcasm, masking or a mismatch (keyword: sarcastic, mocking, mask, despite, trying to appear, ...), or
2. contradicts the cue's usual meaning:
   - a positive-looking cue (smile, laugh, relaxed posture, ...) with a negative feeling (sadness, anger, ...),
     or saying it does NOT show the positive one ("the smile does not show she is pleased"), or
   - a negative-looking cue (frown, furrowed brows, tense, stern, tears, ...) with a positive feeling, or saying
     it does NOT show the negative one ("the stern expression does not suggest anger").

Emotion words are matched with the same rules as data/sampled100/tags.py. Keyword rules are approximate: a
few kept questions are borderline, so a human read-through of selection.jsonl is advised.

All of VIBE is searched (English and Chinese). Every kept question is listed with its split, so results can be
reported on all of them or on the held-out ones only (dev = data/sampled100, which prompts were tuned on).

Run from the repo root, with vibe/ in place:
    python3 data/nonliteral/make_nonliteral.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "nonliteral"
sys.path.insert(0, str(ROOT / "data" / "sampled100"))
import tags  # noqa: E402

KEYWORD = re.compile(
    r"\b(sarcas\w*|iron(y|ic\w*)|mock\w*|teas(e|es|ing)|jok(e|es|ing|ingly)|in jest|insincer\w*|not genuine|"
    r"fake\w*|forced (smile|laugh\w*)|feign\w*|pretend\w*|mask\w*|conceal\w*|hid(e|es|ing|den)|suppress\w*|"
    r"facade|façade|contradict\w*|at odds|despite|mismatch\w*|incongru\w*|belie\w*|deadpan|"
    r"trying to (appear|seem|look|maintain|stay|keep|hold)|outward\w*|composure|nervous (laugh\w*|smil\w*))\b",
    re.I)
POSITIVE_CUE = re.compile(r"\b(smil\w*|grin\w*|laugh\w*|chuckl\w*|giggl\w*|relaxed|open posture|"
                          r"lean\w* (in|forward|toward\w*)|nod\w*|thumbs up|cheer\w*)\b", re.I)
NEGATIVE_CUE = re.compile(r"\b(frown\w*|furrow\w*|scowl\w*|tear\w*|cry\w*|sob\w*|crossed arms|arms crossed|"
                          r"clench\w*|grimac\w*|downcast|slump\w*|tense|stern|glar\w*|"
                          r"rais\w* (his|her|their) voice|shout\w*|yell\w*)\b", re.I)
POSITIVE_FEELING = {"joy", "calm/relaxed"}
NEGATIVE_FEELING = {"anger", "disgust/contempt", "sadness", "fear/anxiety", "embarrassment"}
DENIAL = re.compile(r"\b(not|n't|no|neither|nor|without|rather than|instead of)\b", re.I)


def reasons(item):
    correct = item["inference_" + item["answer"]]
    found = []
    if KEYWORD.search(correct):
        found.append("keyword")
    feelings, denied = set(tags.emotions(correct)), bool(DENIAL.search(correct))
    if POSITIVE_CUE.search(item["fact"]) and (
            (feelings & NEGATIVE_FEELING and not denied) or (feelings & POSITIVE_FEELING and denied)):
        found.append("positive cue, negative meaning")
    if NEGATIVE_CUE.search(item["fact"]) and (
            (feelings & POSITIVE_FEELING and not denied) or (feelings & NEGATIVE_FEELING and denied)):
        found.append("negative cue, positive meaning")
    return found


def main():
    english = set(json.load(open(ROOT / "data" / "sampled100" / "english_videos.json"))["videos"])
    dev = {json.loads(line)["video"] for line in open(ROOT / "data" / "sampled100" / "vibe_task.jsonl")}
    test100 = {json.loads(line)["video"] for line in open(ROOT / "data" / "test100" / "vibe_task.jsonl")}
    chinese100 = {json.loads(line)["video"] for line in open(ROOT / "data" / "chinese100" / "vibe_task.jsonl")}

    kept, per_video = [], {}
    for item in (json.loads(line) for line in open(ROOT / "vibe" / "vibe_task.jsonl")):
        k = per_video.get(item["task_id"], 0)  # question ids as run_baseline.load_items numbers them on vibe/
        per_video[item["task_id"]] = k + 1
        why = reasons(item)
        if why:
            v = item["video"]
            split = "dev" if v in dev else ("english-heldout" if v in english else "chinese")
            kept.append((item, {"vibe_qid": f"{item['task_id']}_{k}", "video": v, "split": split,
                                "in_test100": v in test100, "in_chinese100": v in chinese100,
                                "reasons": why, "fact": item["fact"],
                                "correct": item["inference_" + item["answer"]]}))

    with open(OUT / "vibe_task.jsonl", "w") as f:
        for item, _ in kept:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
    with open(OUT / "selection.jsonl", "w") as f:
        for _, info in kept:
            f.write(json.dumps(info, ensure_ascii=False) + "\n")
    videos = list(dict.fromkeys(info["video"] for _, info in kept))
    (OUT / "video_ids.txt").write_text("\n".join(videos) + "\n")
    link = OUT / "videos"
    if not link.exists():
        link.symlink_to(Path("..") / ".." / "vibe" / "videos")

    infos = [info for _, info in kept]
    count = lambda pred: (sum(map(pred, infos)), len({i["video"] for i in infos if pred(i)}))
    print(f"wrote {len(infos)} questions on {len(videos)} clips to {OUT.relative_to(ROOT)}/")
    for name in ("dev", "english-heldout", "chinese"):
        print(f"  {name:16} {count(lambda i: i['split'] == name)[0]:3} questions on {count(lambda i: i['split'] == name)[1]:3} clips")
    print(f"  in test100: {count(lambda i: i['in_test100'])[0]} questions, in chinese100: "
          f"{count(lambda i: i['in_chinese100'])[0]} questions")


if __name__ == "__main__":
    main()
