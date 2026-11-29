"""Decide-only reruns: re-run stage 3 (decide) of a finished run with a different decide prompt, reusing its
saved assertions, so describe and decompose are not repeated (minutes instead of half an hour).

Qwen3-Omni as the decider (as in the pipeline), interactive like run_baseline.py; start it in tmux with
    bash scripts/start_decide.sh
then at the prompt:
    decide> results/sampled100/describe_speaker_focused.jsonl prompts/decide/d1_evidence.txt
    decide> results/sampled100/describe_speaker_focused.jsonl prompts/decide/d0_original.txt swap
GPT-OSS-120B (RCAC API) as the decider, no GPU needed:
    python3 scripts/run_decide.py --decider gpt-oss <results.jsonl> <decide prompt> [swap]

Position-bias check: use prompts/decide/d0_swap.txt (the original prompt with the two interpretations listed in
reverse order). The runner sees the reversed placeholders and maps the answer back to the original A/B. The
older "swap" argument does the same with any prompt. Output: results/<set>/decide/<run>__<prompt>[_swap][_gpt-oss].jsonl, same fields as the run,
with reply/pred/correct replaced and decide_prompt / decider / swapped added.
"""
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def fill(template, **values):
    for name, value in values.items():
        template = template.replace("{" + name + "}", value)
    return template


def parse_answer(reply):
    import re
    matches = re.findall(r"Answer:\s*\**\s*([AB])\b", reply or "")
    return matches[-1] if matches else None


def prompts_for(rows, template, swap):
    out = []
    for r in rows:
        a, b = (r["inference_B"], r["inference_A"]) if swap else (r["inference_A"], r["inference_B"])
        out.append(fill(template, assertions=r["assertions"] or "", fact_text=r["fact"], inference_A=a, inference_B=b))
    return out


def save(rows, replies, results_path, prompt_path, swap, decider):
    flip = {"A": "B", "B": "A"}
    tag = ("_swap" if swap and "swap" not in prompt_path.stem else "") + ("_gpt-oss" if decider == "gpt-oss" else "")
    out_dir = results_path.parent / "decide"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / f"{results_path.stem}__{prompt_path.stem}{tag}.jsonl"
    correct = unparsed = 0
    with open(out, "w") as f:
        for r, reply in zip(rows, replies):
            pred = parse_answer(reply) if r["assertions"] else None
            if pred and swap:
                pred = flip[pred]
            correct += pred == r["answer"]
            unparsed += pred is None
            row = dict(r, reply=reply, pred=pred, correct=pred == r["answer"],
                       decide_prompt=str(prompt_path.relative_to(ROOT)), decider=decider, swapped=swap)
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"Accuracy: {correct}/{len(rows)} = {correct / len(rows):.3f}   unparseable: {unparsed}   -> "
          f"{out.relative_to(ROOT)}", flush=True)


def parse_line(parts):
    if len(parts) not in (2, 3) or (len(parts) == 3 and parts[2] != "swap"):
        return "Usage: <results.jsonl> <decide prompt> [swap]"
    res = Path(parts[0]) if Path(parts[0]).is_absolute() else ROOT / parts[0]
    prm = Path(parts[1]) if Path(parts[1]).is_absolute() else ROOT / parts[1]
    for p in (res, prm):
        if not p.is_file():
            return f"No such file: {p}"
    return res, prm, len(parts) == 3


def template_swapped(template):
    """True if the prompt itself lists the interpretations in reverse order ({inference_B} under 'A.')."""
    return 0 <= template.find("{inference_B}") < template.find("{inference_A}")


def run(res, prm, swap, decide_fn, decider):
    rows = [json.loads(line) for line in open(res)]
    if template_swapped(prm.read_text()):
        swap = not swap  # a swap prompt file: map its answers back (and fill it normally)
    t0 = time.time()
    fill_swap = swap != template_swapped(prm.read_text())  # only the runner's own 'swap' changes the filling
    replies = decide_fn(prompts_for(rows, prm.read_text(), fill_swap))
    print(f"Decided {len(rows)} questions in {time.time() - t0:.0f}s with {decider}", flush=True)
    save(rows, replies, res, prm, swap, decider)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--decider", choices=["qwen", "gpt-oss"], default="qwen")
    parser.add_argument("args", nargs="*")
    args = parser.parse_args()

    if args.decider == "gpt-oss":
        from llm import ask_llm
        parsed = parse_line(args.args)
        if isinstance(parsed, str):
            raise SystemExit(parsed)

        def decide_fn(texts):
            with ThreadPoolExecutor(max_workers=4) as pool:
                return list(pool.map(ask_llm, texts))
        run(*parsed, decide_fn, "gpt-oss")
        return

    from qwen_omni import build_request, generate, load_llm
    t0 = time.time()
    llm, processor = load_llm()
    print(f"\nModel loaded in {time.time() - t0:.0f}s. Ready.", flush=True)

    def decide_fn(texts):
        return generate(llm, [build_request(processor, [{"type": "text", "text": t}]) for t in texts])

    while True:
        try:
            line = input("decide> ").strip()
        except EOFError:
            break
        if line in ("q", "quit", "exit"):
            break
        if not line:
            continue
        parsed = parse_line(line.split())
        if isinstance(parsed, str):
            print(parsed)
            continue
        try:
            run(*parsed, decide_fn, "qwen")
        except Exception as e:  # keep the model loaded
            print(f"Run failed: {type(e).__name__}: {e}", flush=True)


if __name__ == "__main__":
    main()
