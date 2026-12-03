"""Scholar entry point for Stage 2."""
import argparse
import fcntl
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import timeline
from baseline_input import load_baseline
from workflow import export, read, run, save

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))


class Models:
    def __init__(self, data, prompts):
        import llm
        import pipeline
        import qwen_omni as qwen

        self.data = data
        self.prompts = prompts
        self.pipeline = pipeline
        self.qwen = qwen
        self.ask = llm.ask_llm
        self.metadata = {
            "qwen": qwen.MODEL_DIR.name, "weights_revision": os.getenv("MODEL_REVISION"),
            "gpt_oss": llm.MODEL, "gpt_oss_temperature": 0,
            "temperature": qwen.SAMPLING.temperature, "seed": qwen.SAMPLING.seed,
            "max_tokens": qwen.SAMPLING.max_tokens, "verify_max_tokens": 2048,
            "frames": pipeline.N_FRAMES, "audio": pipeline.USE_AUDIO,
        }
        self.engine = self.processor = None

    def load(self):
        if self.engine is None:
            self.engine, self.processor = self.qwen.load_llm()
            print("Ready.", flush=True)

    def video_request(self, video, prompt):
        return self.pipeline.describe_request(self.processor, self.data / "videos" / video, prompt)

    def describe(self, video):
        self.load()
        if "timeline_verify" in self.prompts:
            sampling = self.qwen.SAMPLING.clone()
            sampling.max_tokens = self.metadata["timeline_description_max_tokens"]
            sampling.repetition_penalty = self.metadata["timeline_description_repetition_penalty"]
            output, = self.engine.generate([self.video_request(video, self.prompts["describe"])], sampling)
            return output.outputs[0].text.strip()
        return self.qwen.generate_in_chunks(
            self.engine, [video], lambda name: self.video_request(name, self.prompts["describe"]),
        )[0]

    def decompose(self, description):
        # Same client, exact baseline template, and template substitution.
        return self.ask(self.pipeline.fill(self.prompts["decompose"], description=description))

    def classify(self, claims):
        return self.ask(self.prompts["modalities"] + "\n" + json.dumps(claims, ensure_ascii=False))

    def verify(self, video, claims, feedback=None):
        self.load()
        prompt = self.prompts["verify"] + "\n" + json.dumps(claims, ensure_ascii=False)
        if feedback is not None:
            prompt = ("Watch the attached clip and reassess only these claims. For a movement, "
                      "check the starting position, actual motion, and ending position separately. "
                      "Seeing only the ending position does not support a claim about a transition. "
                      "If one part is not clear, use unclear. If a different observation is clearly "
                      "visible, use needs_update with a distinct replacement. For supported, unclear, "
                      "or delete, correction must be null. Return a JSON object with a judgments array. "
                      "Every entry needs claim_id, action, evidence, and correction.\n"
                      + json.dumps(claims, ensure_ascii=False))
        return self.verify_prompt(video, prompt)

    def verify_timeline(self, video, timeline_input):
        prompt = self.prompts["timeline_verify"] + "\n" + json.dumps(timeline_input, ensure_ascii=False)
        return self.verify_prompt(video, prompt)

    def verify_prompt(self, video, prompt):
        self.load()
        sampling = self.qwen.SAMPLING.clone()
        sampling.max_tokens = self.metadata["verify_max_tokens"]
        output, = self.engine.generate([self.video_request(video, prompt)], sampling)
        return output.outputs[0].text.strip()

    def revise(self, description, claims, judgments, edits):
        inputs = {"description": description, "claims": claims, "judgments": judgments, "edits": edits}
        return self.ask(self.prompts["revise"] + "\n" + json.dumps(inputs, ensure_ascii=False))

    def decide(self, assertions, questions):
        self.load()
        fields = ("fact", "inference_A", "inference_B")
        replies = self.qwen.generate_in_chunks(
            self.engine, questions, lambda item: self.pipeline.decide_request(
                self.processor, assertions, {key: item[key] for key in fields}),
        )
        results = []
        for item, reply in zip(questions, replies):
            pred = self.pipeline.parse_answer(reply)
            results.append({"qid": item["qid"], "reply": reply, "pred": pred,
                            **{key: item[key] for key in fields},
                            "chosen_interpretation": item[f"inference_{pred}"] if pred else None,
                            "answer": item["answer"], "correct": pred == item["answer"]})
        return results


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv=None, warm=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--data", type=Path, default=ROOT / "vibe")
    parser.add_argument("--clips", type=int, default=3, help="choose the first N video IDs in dataset order")
    parser.add_argument("--timeline", action="store_true")
    parser.add_argument("--video", help="select exactly this dataset video filename")
    parser.add_argument("--rounds", type=int, nargs="+", default=[0, 1])
    parser.add_argument("--baseline", type=Path, help="saved baseline question JSONL")
    parser.add_argument("--baseline-prompt", type=Path, help="saved description prompt for --baseline")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--export", action="store_true", help="export existing 0/3/5 snapshots without inference")
    args = parser.parse_args(argv)
    if args.export:
        print(export(args.output))
        return
    if args.clips < 1 or not set(args.rounds) <= {0, 1, 2, 3, 4, 5}:
        parser.error("Choose at least one clip and checkpoints in 0–5.")
    if not os.getenv("SLURM_JOB_ID"):
        parser.error("Inference requires a Slurm allocation.")

    if bool(args.baseline) != bool(args.baseline_prompt):
        parser.error("--baseline and --baseline-prompt must be supplied together")
    if args.timeline and args.baseline:
        parser.error("--timeline requires fresh descriptions")
    if args.baseline and 0 in args.rounds:
        parser.error("Use the saved k=0 decisions when starting from --baseline.")

    from run_baseline import load_items

    dataset = args.data.resolve()
    items = load_items(dataset)
    baseline = load_baseline(args.baseline, items) if args.baseline else None
    videos = list(dict.fromkeys(item["video"] for item in items))[:args.clips]
    if args.video:
        if not any(item["video"] == args.video for item in items):
            parser.error(f"Unknown video: {args.video}")
        videos = [args.video]
    if not videos:
        parser.error("Dataset has no clips.")
    chosen = set(videos)
    items = [item for item in items if item["video"] in chosen]
    paths = {
        "describe": args.baseline_prompt or ROOT / "prompts/describe_speaker_focused.txt",
        **{name: ROOT / "prompts" / f"{name}.txt" for name in ("decompose", "decide")},
        **{name: HERE / "prompts" / f"{name}.txt" for name in ("modalities", "verify", "revise")},
    }
    if args.timeline:
        paths["describe"] = ROOT / "prompts/describe_timeline.txt"
        paths["timeline_verify"] = HERE / "prompts/timeline_verify.txt"
    prompts = {name: path.read_text() for name, path in paths.items()}
    models = warm[0] if warm else Models(dataset, prompts)
    if warm is not None:
        if not warm:
            warm.append(models)
        models.data, models.prompts = dataset, prompts
    if args.timeline:
        models.metadata.update(timeline_description_max_tokens=768,
                               timeline_description_repetition_penalty=1.1)
    source = [HERE / name for name in ("workflow.py", "run_verification.py", "baseline_input.py")]
    source += [ROOT / name for name in ("pipeline.py", "qwen_omni.py", "llm.py", "run_baseline.py",
                                         "requirements.txt", "scripts/env.sh")]
    manifest = {
        "dataset": str(dataset), "questions_sha256": digest(dataset / "vibe_task.jsonl"),
        "videos": {name: [(stat := (dataset / "videos" / name).stat()).st_size, stat.st_mtime_ns]
                   for name in videos},
        "video_order": videos, "prompts": prompts, "generation": models.metadata,
        "source_sha256": {str(path.relative_to(ROOT)): digest(path) for path in source},
        "revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
    }
    if args.timeline:
        manifest["mode"] = "timeline"
        manifest["source_sha256"]["experiments/verification/timeline.py"] = digest(HERE / "timeline.py")
    if args.baseline:
        manifest["baseline"] = {"path": str(args.baseline.resolve()), "sha256": digest(args.baseline),
                                "prompt_sha256": digest(args.baseline_prompt)}
    old_umask = os.umask(0o077)
    try:
        args.output.mkdir(parents=True, exist_ok=args.resume)
        with (args.output / ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            path = args.output / "manifest.json"
            if path.exists():
                if manifest != read(path):
                    parser.error("Resume configuration differs. Choose a new output directory.")
            elif args.resume:
                parser.error("Resume requires an existing manifest.")
            else:
                save(path, manifest)
            print(f"Running {len(videos)} clips, {len(items)} questions, checkpoints {sorted(set(args.rounds))}",
                  flush=True)
            if args.timeline:
                timeline.run(args.output, items, set(args.rounds), models)
            else:
                run(args.output, items, set(args.rounds), models, baseline=baseline)
    finally:
        os.umask(old_umask)
    for k in sorted(set(args.rounds)):
        rows = [row for path in args.output.glob(f"video-*/k{k}-snapshot.json")
                for row in read(path)["predictions"]]
        print(f"k={k}: {sum(row['correct'] for row in rows)}/{len(rows)} correct, "
              f"{sum(row['pred'] is None for row in rows)} unparseable", flush=True)


def persistent(arguments):
    import shlex

    warm = []
    while True:
        try:
            main(arguments, warm)
        except (Exception, SystemExit) as error:
            print(f"Run stopped: {error}", flush=True)
        try:
            command = input("verification> ").strip()
            if command == "q":
                return
            arguments = shlex.split(command)
        except (EOFError, KeyboardInterrupt):
            return


if __name__ == "__main__":
    if sys.argv[1:2] == ["--persistent"]:
        persistent(sys.argv[2:])
    else:
        main()
