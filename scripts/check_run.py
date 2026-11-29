"""Check what a results file actually used and recompute its score, straight from the file.

Usage (from the repo root):
    python3 scripts/check_run.py results/sampled100/mainprompt_v3_2.jsonl
    python3 scripts/check_run.py results/sampled100/decide/describe_speaker_and_surroundings_2__d2_negation.jsonl

For a describe run it prints the describe prompt recorded on every row, and compares the saved copy of the
prompt text (<run>.prompt.txt, written by the runner at run time) with the current prompt file.
For a decide run it also prints the decide prompt, the decider, whether the options were swapped, and the
source run, and checks that the source run used the same describe prompt.
In both cases it recomputes accuracy from the rows (pred vs answer), overall and on questions 51-238.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(path):
    path = Path(path).resolve()
    rows = [json.loads(line) for line in open(path)]
    print(f"file: {path.relative_to(ROOT)}  ({len(rows)} questions)")

    def one(field):
        vals = {r.get(field) for r in rows}
        return vals.pop() if len(vals) == 1 else f"MIXED {sorted(map(str, vals))}"

    describe = one("describe_prompt")
    print(f"describe prompt (every row): {describe}")

    if "decide_prompt" in rows[0]:
        print(f"decide prompt (every row):   {one('decide_prompt')}")
        print(f"decider: {one('decider')}   options swapped: {one('swapped')}")
        src = path.parent.parent / (path.stem.split("__")[0] + ".jsonl")
        if src.exists():
            src_rows = [json.loads(line) for line in open(src)]
            src_desc = {r["describe_prompt"] for r in src_rows}
            same_assert = all(a["assertions"] == b["assertions"] for a, b in zip(src_rows, rows))
            print(f"source run: {src.relative_to(ROOT)}  describe prompt {src_desc}  "
                  f"assertions identical: {same_assert}")
        saved = src.with_suffix(".prompt.txt") if src.exists() else None
    else:
        print("decide prompt: prompts/decide.txt (full pipeline run)")
        saved = path.with_suffix(".prompt.txt")

    if saved and saved.exists() and isinstance(describe, str) and not describe.startswith("MIXED"):
        prompt_file = ROOT / describe
        if prompt_file.exists():
            same = saved.read_text() == prompt_file.read_text()
            print(f"saved prompt copy ({saved.name}) identical to {describe} today: {same}"
                  + ("" if same else "  <- the prompt file changed after the run; the saved copy is what ran"))

    correct = sum(bool(r["correct"]) for r in rows)
    recheck = sum(r["pred"] == r["answer"] for r in rows)
    print(f"accuracy: {correct}/{len(rows)} = {correct / len(rows):.3f}   (pred == answer recount: {recheck})")
    if "sampled100" in path.parts and len(rows) == 238:
        # question order of data/sampled100, numbered as run_baseline.load_items does
        order, seen = [], {}
        for line in open(ROOT / "data/sampled100/vibe_task.jsonl"):
            tid = json.loads(line)["task_id"]
            order.append(f"{tid}_{seen.get(tid, 0)}")
            seen[tid] = seen.get(tid, 0) + 1
        by = {r["qid"]: r for r in rows}
        print(f"questions 51-238: {sum(bool(by[q]['correct']) for q in order[50:])}/188")


if __name__ == "__main__":
    for p in sys.argv[1:] or ["-h"]:
        if p == "-h":
            print(__doc__)
            break
        main(p)
        print()
