"""Accuracy tables for every run, one summary per dataset, so results can be tracked in one place.

Usage (from the repo root):
    python3 scripts/summarize_results.py            # print the tables
    python3 scripts/summarize_results.py --write    # also write results/<dataset>/SUMMARY.md

Datasets:
  sampled100 DEV set (data/sampled100): develop prompts here, e.g. in batches of 30 questions
             (`prompts/x 30:60`). Every run is compared with the baseline on the questions both have.
  test391    held-out TEST set (data/test391): run a finished method once; never tune on it.
  results/   (top level) early 15-question pilot runs on vibe/.
For both, each run is paired with the largest baseline run (describe_speaker_and_surroundings*) on the
questions both answered, with a sign test on the questions where they disagree.
Questions skipped because decompose failed (decompose_failed: true) count as wrong.
"""
import json
import sys
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "describe_speaker_and_surroundings"
DEV_N = 50


def sampled100_split():
    """(dev qids, test qids) for data/sampled100, numbered like run_baseline.load_items."""
    path = ROOT / "data" / "sampled100" / "vibe_task.jsonl"
    if not path.exists():
        return set(), set()
    qids, per_video = [], {}
    for line in open(path):
        item = json.loads(line)
        k = per_video.get(item["task_id"], 0)
        per_video[item["task_id"]] = k + 1
        qids.append((f"{item['task_id']}_{k}", item["video"]))
    dev_videos = {v for _, v in qids[:DEV_N]}
    return {q for q, _ in qids[:DEV_N]}, {q for q, v in qids[DEV_N:] if v not in dev_videos}


def acc(rows, qids=None, need=None):
    rows = [r for r in rows if qids is None or r["qid"] in qids]
    if not rows or (need is not None and len(rows) < need):
        return "-"
    c = sum(bool(r["correct"]) for r in rows)
    return f"{c}/{len(rows)} = {c / len(rows):.3f}"


def sign_p(a, b):
    m = a + b
    return min(1.0, 2 * sum(comb(m, i) for i in range(min(a, b) + 1)) / 2 ** m) if m else 1.0


def load_runs(folder):
    runs = {}
    for path in sorted(folder.glob("*.jsonl")):
        rows = [json.loads(line) for line in open(path)]
        if rows and "correct" in rows[0]:
            runs[path.stem] = rows
    return runs


def run_table(runs, split=None):
    head = "| Run | Prompt | Questions | Accuracy |"
    sep = "| --- | --- | --- | --- |"
    if split:
        head, sep = head + " Dev (first 50) | Test (held-out 187) |", sep + " --- | --- |"
    lines = [head + " Skipped |", sep + " --- |"]
    for name, rows in runs.items():
        line = f"| `{name}` | `{rows[0].get('describe_prompt', '?')}` | {len(rows)} | {acc(rows)} |"
        if split:
            line += f" {acc(rows, split[0], len(split[0]))} | {acc(rows, split[1], len(split[1]))} |"
        lines.append(line + f" {sum(bool(r.get('decompose_failed')) for r in rows) or ''} |")
    return lines


def paired_table(runs):
    """Every run vs the baseline run(s), on the questions both have."""
    bases = [n for n in runs if n.startswith(BASELINE)]
    if not bases:
        return []
    base = max(bases, key=lambda n: len(runs[n]))
    b = {r["qid"]: r for r in runs[base]}
    lines = [f"Paired with `{base}` on the questions both runs have:", "",
             "| Run | Shared | Baseline | Run | Only baseline right | Only run right | p (sign test) |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for name, rows in runs.items():
        if name == base or name.startswith(BASELINE):
            continue
        shared = [r for r in rows if r["qid"] in b]
        if not shared:
            continue
        only_b = sum(1 for r in shared if b[r["qid"]]["correct"] and not r["correct"])
        only_r = sum(1 for r in shared if r["correct"] and not b[r["qid"]]["correct"])
        lines.append(f"| `{name}` | {len(shared)} | {sum(b[r['qid']]['correct'] for r in shared)} "
                     f"| {sum(r['correct'] for r in shared)} | {only_b} | {only_r} | {sign_p(only_b, only_r):.3f} |")
    return lines


def decide_table(folder, runs):
    """Decide-only reruns (results/<set>/decide/): each paired with the same source run's original decide
    prompt (the source run itself, whose answers d0_original reproduces exactly)."""
    dfolder = folder / "decide"
    if not dfolder.exists():
        return []
    lines = ["## Decide-step reruns", "",
             "`scripts/run_decide.py` reruns only the decide step on a source run's saved assertions. "
             "Each row is paired with the source run (original decide prompt) on the same questions.", "",
             "| Source run (describe prompt) | Decide prompt | Decider | Options swapped | Accuracy "
             "| Only original right | Only this right | p (sign test) |",
             "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for path in sorted(dfolder.glob("*.jsonl")):
        rows = [json.loads(line) for line in open(path)]
        src_name = path.stem.split("__")[0]
        src = {r["qid"]: r for r in runs.get(src_name, [])}
        shared = [r for r in rows if r["qid"] in src]
        a = sum(1 for r in shared if src[r["qid"]]["correct"] and not r["correct"])
        b = sum(1 for r in shared if r["correct"] and not src[r["qid"]]["correct"])
        lines.append(f"| `{src_name}` (`{rows[0].get('describe_prompt', '?')}`) | `{rows[0].get('decide_prompt', '?')}` "
                     f"| {rows[0].get('decider', '?')} | {rows[0].get('swapped', '?')} | {acc(rows)} "
                     f"| {a} | {b} | {sign_p(a, b):.3f} |")
    return lines


SECTIONS = {
    "sampled100": ("DEV set: data/sampled100",
                   "238 questions on 100 clips. Develop prompts here, e.g. in batches of 30 "
                   "(`prompts/x 30:60` = questions 31-60), and compare with the baseline below.",
                   None, True),
    "test391": ("TEST set (held out): data/test391",
                "391 questions on 175 English clips not in sampled100. Run a finished method once; "
                "don't tune on it.", None, True),
}


def main():
    write = "--write" in sys.argv
    for dataset, (title, blurb, split, paired) in SECTIONS.items():
        folder = ROOT / "results" / dataset
        runs = load_runs(folder) if folder.exists() else {}
        if not runs:
            continue
        lines = [f"# {title}", "", blurb, "", "Generated by `python3 scripts/summarize_results.py --write`; "
                 "rerun it after each run. Skipped questions count as wrong. \"-\" = the run doesn't cover "
                 "that whole split.", ""]
        lines += run_table(runs, sampled100_split() if split else None)
        if paired:
            lines += [""] + paired_table(runs)
        lines += [""] + decide_table(folder, runs)
        text = "\n".join(lines) + "\n"
        print(text)
        if write:
            (folder / "SUMMARY.md").write_text(text)
            print(f"wrote {(folder / 'SUMMARY.md').relative_to(ROOT)}\n")

    pilot = load_runs(ROOT / "results")
    index = ["# Results", "", "- [DEV set (sampled100)](sampled100/SUMMARY.md): develop prompts here",
             "- [TEST set (test391)](test391/SUMMARY.md): final evaluation only", ""]
    if pilot:
        index += ["Early 15-question pilot runs on vibe/:", ""] + run_table(pilot)
    if write:
        (ROOT / "results" / "SUMMARY.md").write_text("\n".join(index) + "\n")
        print("wrote results/SUMMARY.md (index)")


if __name__ == "__main__":
    main()
