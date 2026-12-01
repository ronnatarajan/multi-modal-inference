# Stage 2 claim verification

The runner uses the baseline's speaker-focused description prompt, frame sampling (up to 36 frames), clip audio, GPT-OSS decomposition, and text-only Qwen A/B decision. Each clip is described once. A checkpoint at k=0 uses its original description and assertions, with no verification or revision. The original baseline runner remains available.

Each round assigns IDs to the decomposed observations, and GPT-OSS tags each with its evidence modality in one call. Qwen sees the original clip and the entire tagged claim list in a fresh context. It returns a judgment per claim. GPT-OSS applies the edit plan in one structured revision, keeping supported text, using explicit replacements, and omitting both deleted and unclear claims. Unclear claims keep their own action and evidence in the audit. The revision is a bullet description checked against the edit plan. If all claims are supported, the runner keeps the input description and skips the rewrite call. An empty factual description stays empty in later rounds.

The runner uses exact round counts. It re-decomposes the revised description for the next round or final decision. A checkpoint at k=3 uses the same trajectory as k=5. Corrected claims can be checked again in the next round. The last rewrite and decomposition have no extra verification pass. Qwen can preserve earlier errors, and evidence text and timestamps are model outputs. The target cue and choices enter at the text-only decision call. The gold answer is used for scoring.

## Scholar commands

From the Scholar login node, with the baseline environment and dataset already set up:

```bash
cd ~/cs577/multi-modal-inference
out="/scratch/scholar/$USER/multi-modal-inference/verification/first-pilot"
mkdir -p "$(dirname "$out")"
sbatch -A scholar --qos=normal --partition=spark-batch --time=00:30:00 \
  --nodes=1 --ntasks=1 --cpus-per-task=10 --gres=gpu:1 \
  --output="$out-%j.log" experiments/verification/batch.sh \
  --output "$out" --clips 3 --rounds 0 1
```

Use a new output directory for a new trajectory. To resume, wait until the original job exits, then repeat the same submission with `--resume` appended to the runner arguments. To save checkpoints at 0, 3, and 5, replace `--rounds 0 1` with `--rounds 0 3 5` and request enough Slurm time. A resume can add checkpoints or extend the previous trajectory with the same dataset, clip selection, prompts, model settings, and code. To select clips from the sampled test set, pass `--data data/sampled100` on the initial run and on resume.

On a fresh interactive Spark allocation, load `modtree/spark` and invoke `bash experiments/verification/start.sh --output "$out" --clips 3 --rounds 0 1` instead. The launcher waits for completion. View the live pane from a second shell on that compute node with `tmux attach -t vlm`. Detach with Ctrl+B, release, then D. Use `squeue` to check allocations and inspect any existing `vlm` pane before starting. vLLM is instantiated inside the runner, and a Python change needs a fresh runner. GB10 memory can remain occupied after exit, so use a fresh Spark allocation on a node with free memory before reloading. Do not start this alongside the baseline or a standalone smoke test.

## Checkpoints and annotation

- `manifest.json` records exact prompt templates, input identities, selected clip order, generation and frame settings, weights revision, Git revision, and source hashes. The verifier alone has a 2,048-token output cap for its per-claim JSON.
- Each `video-*/` stores the initial description, decomposition requests' responses, decisions, and one immutable `kN-snapshot.json` per completed checkpoint with the final description, assertions, and per-question prediction and score. Each `round-N/` stores input, modality-tagged claims, verification and revision responses, parsed records, and elapsed seconds. Failed steps get `*.errors.json` with error types, timing, and any malformed replies. Each step has up to two workflow attempts in addition to the existing RCAC client's transport retries. Failures stop the run so the manifest can be resumed.
- Export completed k=0,3,5 snapshots with `python3 experiments/verification/run_verification.py --output "$out" --export`. Each export shuffles records and assigns opaque output IDs. Share `blinded.json` with annotators and use its opaque IDs to associate the correct clips through the private mapping. Keep `private-mapping.json` separate from annotators. It contains the video, k, and condition.
- Human annotators fill each claim's `label` with `supported`, `contradicted`, or `unclear`. Report claim counts and contradicted / all labeled claims and unclear / all labeled claims. To measure retention, have reviewers match the initially supported k=0 observations to semantically equivalent claims in the later snapshot for the same clip, then divide retained initially supported claims by initially supported claims. Finish blind labeling before revealing the paired conditions. Use human labels for these metrics.

Run the mocked tests from the checkout with `python3 -m unittest discover -s experiments/verification -p 'test_*.py' -v`.

## Extend the saved sampled100 baseline

Run from the Scholar checkout root. The saved baseline inputs are validated against all 238 dataset questions before the clip limit is applied. Its saved descriptions and assertions seed round 1. This skips description generation, initial decomposition, and k=0 scoring.

```bash
out="/scratch/scholar/$USER/multi-modal-inference/verification/sampled100-seeded-$(date +%s)"
mkdir -p "$(dirname "$out")"
sbatch -A scholar --qos=normal --partition=spark-batch --time=04:00:00 \
  --nodes=1 --ntasks=1 --cpus-per-task=10 --gres=gpu:1 \
  --output="$out-%j.log" experiments/verification/batch.sh \
  --data data/sampled100 --clips 100 --rounds 3 5 --output "$out" \
  --baseline results/sampled100/describe_speaker_and_surroundings_2.jsonl \
  --baseline-prompt results/sampled100/describe_speaker_and_surroundings_2.prompt.txt
```

Add `--resume` with the same output directory and arguments after a stopped job. Once both checkpoints finish:

```bash
python3 experiments/verification/export_review.py "$out" "$out/annotation"
python3 results/annotation/annotate.py --name YOUR_NAME --clips 1:20 --claims PATH_TO_EXPORTED_CSV
```

Use the exported CSV alone for independent annotation. For review, append `--research PATH_TO_MATCHING_RESEARCH_JSON` and open **Review results**. Each neutral CSV name has a matching `.research.json` containing the run, checkpoint, and original per-video snapshots. Label files are separate for each CSV and annotator. Keep the research bundles separate during independent labeling. Use the same supported/contradicted rubric as k=0, recording ambiguous cases in notes for adjudication.

## Direct timeline pilot

Timeline mode generates ordered observations directly with Qwen using
`prompts/describe_timeline.txt`. Qwen checks factual claims and timing together.
The runner applies explicit edits, stops when both checks pass, and records
the actual round count. The flat-claim commands use their existing prompts.

```bash
out="/scratch/scholar/$USER/multi-modal-inference/verification/timeline-video52-$(date +%s)"
mkdir -p "$(dirname "$out")"
sbatch -A scholar --qos=normal --partition=spark-batch --time=00:45:00 \
  --nodes=1 --ntasks=1 --cpus-per-task=10 --gres=gpu:1 \
  --output="$out-%j.log" experiments/verification/batch.sh \
  --timeline-runner --data data/sampled100 --video video_52.mp4 --rounds 0 3 5 --output "$out"
```


The default batch entry point runs the flat experiment (`run_verification.py`).
Pass `--timeline-runner` as the first argument to select `run_timeline.py`.
Add `--persistent` immediately after it to keep the model loaded for repeat
tests. At `verification>`, enter the timeline runner arguments starting with
`--data`, or enter `q` to release the allocation. Each test should use its own
output folder. Edit `timeline.py` and the timeline prompts for timeline-only
changes. The runners share the existing model, decision, and checkpoint
utilities.
