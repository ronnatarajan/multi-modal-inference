"""Scholar entry point for direct timeline verification."""
import argparse
import fcntl
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import timeline
import output_schema
from workflow import export, read, save

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))


class Models:
    def __init__(self, data, prompts):
        import pipeline
        import qwen_omni as qwen

        self.data = data
        self.prompts = prompts
        self.pipeline = pipeline
        self.qwen = qwen
        self.metadata = {
            "qwen": qwen.MODEL_DIR.name, "weights_revision": os.getenv("MODEL_REVISION"),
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
        return self.generate_video(video, self.prompts["describe"],
                                   self.metadata["timeline_description_max_tokens"],
                                   self.metadata["timeline_description_repetition_penalty"],
                                   schema=output_schema.DESCRIPTION if self.constrained else None)

    def verify_timeline(self, video, timeline_input, *, feedback=None):
        prompt = self.prompts["timeline_verify"] + "\n" + json.dumps(timeline_input, ensure_ascii=False)
        repeats = timeline.repeated_observations(timeline_input["claims"])
        if repeats:
            prompt += (
                "\nCheck these groups of matching observations against the clip: "
                + json.dumps(repeats)
                + ". For speech, listen for distinct utterances. For visible actions, look "
                "for distinct occurrences or evidence that a state persists. Keep genuine "
                "repeats at their supported moments. Do not count one occurrence more than "
                "once. Delete a duplicate only when you can establish it is a duplicate. "
                "Use unclear for an occurrence you cannot distinguish or place."
            )
        if feedback is not None:
            prompt += "\n" + feedback
        if self.constrained:
            prompt += output_schema.request_note(timeline=True)
            raw = self.generate_video(video, prompt, self.metadata["verify_max_tokens"],
                                      schema=output_schema.verification(timeline_input["claims"], timeline=True))
            return output_schema.ordered_verification(raw)
        return self.generate_video(video, prompt, self.metadata["verify_max_tokens"])

    def generate_video(self, video, prompt, max_tokens, repetition_penalty=1.0, schema=None):
        self.load()
        sampling = self.qwen.SAMPLING.clone()
        sampling.max_tokens = max_tokens
        sampling.repetition_penalty = repetition_penalty
        if schema is not None:
            output_schema.configure(sampling, schema)
        output, = self.engine.generate([self.video_request(video, prompt)], sampling)
        return output.outputs[0].text.strip()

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
    parser.add_argument("--constrained", action="store_true")
    parser.add_argument("--video", help="select exactly this dataset video filename")
    parser.add_argument("--rounds", type=int, nargs="+", default=[0, 1])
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

    from run_baseline import load_items

    dataset = args.data.resolve()
    items = load_items(dataset)
    videos = list(dict.fromkeys(item["video"] for item in items))[:args.clips]
    if args.video:
        if not any(item["video"] == args.video for item in items):
            parser.error(f"Unknown video: {args.video}")
        videos = [args.video]
    if not videos:
        parser.error("Dataset has no clips.")
    chosen = set(videos)
    items = [item for item in items if item["video"] in chosen]
    paths = {"describe": ROOT / "prompts/describe_timeline.txt",
             "decide": ROOT / "prompts/decide.txt",
             "timeline_verify": HERE / "prompts/timeline_verify.txt"}
    prompts = {name: path.read_text() for name, path in paths.items()}
    models = warm[0] if warm else Models(dataset, prompts)
    if warm is not None:
        if not warm:
            warm.append(models)
        models.data, models.prompts = dataset, prompts
    models.constrained = args.constrained
    models.metadata.update(timeline_description_max_tokens=768,
                           timeline_description_repetition_penalty=1.1)
    source = [HERE / name for name in ("workflow.py", "run_timeline.py", "timeline.py")]
    source += [ROOT / name for name in ("pipeline.py", "qwen_omni.py", "run_baseline.py",
                                         "requirements.txt", "scripts/env.sh")]
    manifest = {
        "dataset": str(dataset), "questions_sha256": digest(dataset / "vibe_task.jsonl"),
        "videos": {name: [(stat := (dataset / "videos" / name).stat()).st_size, stat.st_mtime_ns]
                   for name in videos},
        "video_order": videos, "prompts": prompts, "generation": models.metadata,
        "source_sha256": {str(path.relative_to(ROOT)): digest(path) for path in source},
        "revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
    }
    manifest["mode"] = "timeline"
    if args.constrained:
        manifest["output_schema_sha256"] = digest(HERE / "output_schema.py")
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
            timeline.run(args.output, items, set(args.rounds), models)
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
