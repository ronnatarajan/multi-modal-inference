# Multi-Modal Inference

Exploring how visual, audio, and textual information can improve social perception and emotion reasoning in video, with a focus on communication between vision-language models (VLMs) and large language models (LLMs).

## How to run this code (graders start here)

Pipeline: Qwen3-Omni-30B-A3B-Instruct (on vLLM) describes each VIBE clip from its video and audio → GPT-OSS-120B splits the description into single observations → Qwen3-Omni, text only, picks interpretation A or B. Every result in the report is saved in [`results/`](results/) (see [Results](#results) below).

**Requirements**

- Linux with one NVIDIA GPU, in the `nvidia/cuda:13.1.2-cudnn-devel-ubuntu24.04` container with `uv` installed. We ran everything on an NVIDIA GB10 (128 GB unified memory). The model weights alone are 66 GB, so the GPU needs well over 66 GB of memory; we have not tested other GPUs.
- About 80 GB of disk (66 GB of weights, ~10 GB of Python packages).
- The VIBE dataset ([Hugging Face](https://huggingface.co/datasets/taniarini/vibe/tree/main)), not included in this zip.
- A Purdue RCAC GenAI API key ([genai.rcac.purdue.edu](https://genai.rcac.purdue.edu)) for the GPT-OSS-120B step.

**1. Set up** (from this folder; downloads the pinned packages and the pinned model weights and verifies their checksums):

```bash
bash setup.sh
```

Everything goes to `.scratch/` in this folder (set `PROJECT_SCRATCH=/some/large/disk` to change that). `SKIP_MODEL=1 bash setup.sh` sets up only the Python environment.

**2. Add the dataset and the API key:**

```bash
mkdir -p vibe            # put vibe_task.jsonl and the videos/ folder from VIBE in here
cp .env.example .env     # then replace your-key-here with your RCAC GenAI API key
```

**3. Run.** The runner loads the model once (about 5.5 minutes), then reads one run per line from standard input. This runs the baseline on the first 5 questions of our test set:

```bash
source scripts/env.sh
printf 'prompts/describe_speaker_and_surroundings.txt 5\n' | .venv/bin/python run_baseline.py --data data/test100
```

On a GPU other than the GB10, add `VLM_GPU_MEMORY_UTILIZATION=0.92` in front of `.venv/bin/python` (the default, 0.70, leaves room for the CPU on the GB10's shared memory). Results go to `results/test100/<prompt name>.jsonl` (one line per question, with the description, the observations, the model's reasoning, its answer and whether it is correct), and the accuracy is printed at the end. Drop the `5` to run all 232 questions. Several lines can be piped in one run, so the model loads only once.

**Main experiments in the report** (one line each, piped as above; `--data data/test100` is the test set, `--data data/sampled100` the development set):

| Experiment | Input line |
| --- | --- |
| Baseline | `prompts/describe_speaker_and_surroundings.txt` |
| V3 describe prompt (also `mainprompt`, `mainprompt_v7`, `mainprompt_v8`, `describe_speaker_focused.txt` = VIBE prompt) | `prompts/mainprompt_v3` |
| Decide prompts d0–d4 | `prompts/describe_speaker_and_surroundings.txt decide=prompts/decide/d4_both_orders.txt` |
| Combined (V3 + d4) | `prompts/mainprompt_v3 decide=prompts/decide/d4_both_orders.txt` |

- Decide prompts on saved observations (no describe step): [`scripts/run_decide.py`](scripts/run_decide.py), e.g. `printf 'results/test100/mainprompt_v3.jsonl prompts/decide/d4_both_orders.txt\n' | .venv/bin/python scripts/run_decide.py`.
- Temporal prompting: [`experiments/temporal/README.md`](experiments/temporal/README.md). Verification loop: [`experiments/verification/README.md`](experiments/verification/README.md). Hallucination labels and removal: [`results/annotation/README.md`](results/annotation/README.md).
- Additional evaluations: `--data data/chinese100`, `--data data/nonliteral`, and the audio-level sets `--data data/test100_audio_<level>` (build their clips first with `.venv/bin/python data/test100_audio/make_audio.py`).

Outputs are deterministic for Qwen3-Omni on the same GPU type (greedy decoding, batch-invariant kernels), but the GPT-OSS-120B step runs on RCAC's server and can split a description differently between runs, so reruns can differ from our saved results by a few questions.

The sections below are the team's notes for running on Purdue's Scholar cluster.


## Running the baseline

Baseline: Qwen3-Omni-30B watches each clip (video + audio) and describes it → GPT-OSS-120B splits the description into single observations → Qwen3-Omni picks A or B. The model runs on vLLM on Scholar's **GB10 (spark) nodes**. All the Scholar-specific fixes are already in the code, so these steps should just work.

### Mac terminal workflow for Scholar

Replace `PURDUE_USERNAME` with your Purdue username. See the [Scholar SSH guide](https://www.rcac.purdue.edu/knowledge/scholar/accounts) and [Scholar Spark guide](https://www.rcac.purdue.edu/knowledge/scholar/scholar-spark).

**Mac terminal:** Connect to Scholar and keep this SSH session open while the interactive allocation runs.

```bash
ssh PURDUE_USERNAME@scholar.rcac.purdue.edu
```

**Scholar login node:** Create the checkout parent directory and request an interactive Spark allocation. Run setup and inference on the allocated node.

```bash
mkdir -p ~/cs577
sinteractive -A scholar --partition=spark-interactive --qos=normal \
  --time=02:00:00 --nodes=1 --cpus-per-task=10 --gres=gpu:1
```

**Allocated Spark compute node:** Initialize the Spark module tree and verify your allocation. Expect a `scholar-k*` or `scholar-l*` hostname, `aarch64`, and a Slurm job ID.

```bash
source /etc/profile
module load modtree/spark
hostname
uname -m
echo "$SLURM_JOB_ID"
```

For the initial checkout, clone the private repository into `~/cs577/multi-modal-inference` if GitHub authentication is configured on Scholar. Your Mac's GitHub authentication does not automatically carry over. Alternatively, copy your local clone once from a **second Mac terminal** after creating `~/cs577`:

```bash
rsync -av \
  --exclude='.venv' --exclude='.env' --exclude='models/' \
  --exclude='vibe/' --exclude='__pycache__/' \
  ~/Desktop/multi-modal-inference \
  PURDUE_USERNAME@scholar.rcac.purdue.edu:~/cs577/
```

For ongoing Codex development, edit the Scholar checkout directly with the RCAC MCP bridge. Check the registrations with `codex mcp list` on the Mac and confirm the session exposes remote file and command tools. Read `/etc/agents.d/AGENTS.md` before working on Scholar.

**Allocated Spark compute node, one-time setup:**

```bash
cd ~/cs577/multi-modal-inference
bash scripts/setup.sh
cp -n .env.example .env
nano .env
```

Enter `RCAC_API_KEY` privately in the editor and keep `.env` out of Git. Setup puts the pinned environment, model and caches on scratch. It uses the team's shared weights when accessible and downloads the pinned Qwen3-Omni-30B-A3B-Instruct weights to personal scratch if the shared config is unreadable. If the shared weights fail validation, use `SHARED_MODEL_DIR= bash scripts/setup.sh`. Reuse the installed environment and weights across sessions. Run setup again if scratch has purged them.

Place the [VIBE dataset](https://huggingface.co/datasets/taniarini/vibe/tree/main) at `vibe/vibe_task.jsonl` and `vibe/videos/`. The dataset is distributed separately from Git. If you already have it locally, put the large dataset on scratch and symlink it into the checkout. On Scholar, run `source scripts/env.sh`, check space with `myquota`, then run `mkdir -p "$PROJECT_SCRATCH/vibe"`. From the **second Mac terminal**, copy the dataset using the default scratch path:

```bash
rsync -av ~/Desktop/multi-modal-inference/vibe/ \
  PURDUE_USERNAME@scholar.rcac.purdue.edu:/scratch/scholar/PURDUE_USERNAME/multi-modal-inference/vibe/
```

Back in the **Spark shell**, if the checkout has no `vibe` entry, run `ln -s "$PROJECT_SCRATCH/vibe" vibe`.

**Allocated Spark compute node, each session:**

```bash
cd ~/cs577/multi-modal-inference
bash scripts/start.sh --limit 15
tmux attach -t vlm
```

For the 238-question sampled test set, start with `bash scripts/start.sh --data data/sampled100`. The launcher currently checks for the default `vibe/vibe_task.jsonl` even when `--data` is supplied.

**Application prompt:** Wait about 5.5 minutes for `Ready.`, then enter `prompts/describe_speaker_focused.txt` at `describe>`. Enter another description prompt path to rerun, or append a question limit, for example `prompts/describe_speaker_focused.txt 50`. To use a decide prompt other than `prompts/decide.txt`, append `decide=<file>`, for example `prompts/mainprompt_v3 decide=prompts/decide/d4_both_orders.txt` (results go to `<name>__d4_both_orders.jsonl`). The description, decomposition and decision prompts are read from disk for each run. Python changes take effect when a new runner starts.

Results go to `results/<prompt name>.jsonl` with the exact description prompt in `results/<name>.prompt.txt`. Reruns get suffixes such as `_2`. Results for `--data data/sampled100` go under `results/sampled100/`.

- Press **Ctrl+B**, release, then press **D** to detach without interrupting Python. Reattach with `tmux attach -t vlm` on the same compute node. A login-node shell sees its own tmux server.
- **Ctrl+C** interrupts the foreground operation. During a baseline run, the runner catches it and returns to `describe>`. During model startup, it can stop the loader.
- Keep the parent SSH session and interactive allocation open. The Slurm wall time applies even when tmux is detached.
- When finished, enter `q` at `describe>`, then exit the remaining tmux shell and leave the allocation. The launcher leaves the shell open to preserve errors. If it says `Already running`, attach and check whether you see `describe>`, loader output, or an idle shell.
- On GB10, model memory can stay occupied after Python exits. After a crash or an `Only N GB GPU memory free` error, follow the repository recovery procedure and start a fresh Spark session on a node with free memory. Keep one model load per session.

**Reproducibility check** (optional, in a fresh session; it uses up that session's memory): `.venv/bin/python scripts/smoke_test.py` must print `Alone vs batched identical: True` and fingerprint **`00a0f821ec7552e2`** (36 frames, current `prompts/describe_speaker_focused.txt`; editing that prompt or the frame count changes it). A different fingerprint means your setup differs from everyone else's: weights, package versions, or not a GB10.

**Other methods** live in `experiments/`, each with its own README, runner and results, and reuse the shared model code. Temporal change prompting: [`experiments/temporal/`](experiments/temporal/README.md).

Using Claude Code? `CLAUDE.md` tells it how to drive the tmux session for you.

## Motivation

Social reasoning depends on subtle cues: facial expressions, body language, gaze, interactions between people, and changes over time. A video description can omit an important cue, introduce an unsupported detail, or assign the wrong meaning to something that is visible. These errors can affect the downstream model's answer.

This project investigates whether better visual representations and more reliable VLM-to-LLM communication improve performance on video-based social perception tasks. It also compares VLM-based pipelines with potentially less expensive 3D convolutional neural network (CNN) approaches.

## Research Questions

- How does performance change when combining video, text, and audio?
- Can structured descriptions and targeted follow-up questions recover missed social cues?
- Can cue verification reduce the effect of hallucinated visual details?
- Does separating physical observations from interpretation improve reasoning?
- How do frozen and task-adapted 3D CNNs compare with VLM-to-LLM pipelines in accuracy and computational cost?
- How sensitive are results to frame sampling, model choice, and adaptation strategy?

## Proposed Approach
prompt modifications, finetune the vlm:
potential prompt mods:
give the vlm a format it must follow for its output to make sure it doesn't miss stuff (ex. Speaker face: … Speaker body: … Other people present: … What others are doing: … Physical contact between anyone: … Where the speaker is looking: … ) → dr goldwasser what their prompt was for vlm
Openai built in vs our own loop for formatting 
Back and forth between LLM and VLM: 
LLM-asks-VLM questioning (ChatCaptioner-style). The LLM reads the first description and asks targeted follow-ups: “What are the people in front of Phoebe doing?” 
Calibrated voting (VIBE-style). Run several pipelines and combine their answers, weighting each by its accuracy on a small calibration set. 
For prompt attach last k messages along with summary of conversation?  (ask goldwasser about this if its possible to do this with vibe dataset)

### Visual Encoder Comparison

Compare the existing multimodal architecture discussed in the project notes with a VLM-to-LLM pipeline:

| Approach | Planned role |
| --- | --- |
| Frozen 3D CNN | Reproduce the reference architecture's visual baseline |
| Adapted 3D CNN | Explore linear probing and task-specific fine-tuning |
| VLM + LLM | Generate visual observations, then combine them with available text and audio information for reasoning |

Explore alternative visual embedding formats and parameter-efficient adaptation, including LoRA where supported by the selected architecture.

### More Reliable Visual Descriptions

Organize experiments around three possible sources of error:

| Error type | Proposed methods |
| --- | --- |
| Missed cues | Structured descriptions, task-aware prompts, targeted LLM-to-VLM follow-ups, and separate descriptions of the beginning, middle, and end of a clip |
| Hallucinated cues | Verification questions, consistency across multiple descriptions, and visible/uncertain confidence tags |
| Misinterpreted cues | Observation-only descriptions and prompts that ask the LLM to consider counter-evidence before answering |

An initial structured description template is:

```text
Speaker face:
Speaker body:
Other people present:
What others are doing:
Physical contact between anyone:
Where the speaker is looking:
Uncertain or unclear observations:
```

The VLM should describe observable details without assigning emotions or motives. The LLM then interprets those details using the available context.

Task-aware descriptions will be tested separately because providing a suggested interpretation may bias the description. Evaluation prompts must avoid revealing target labels.

### Verification and Reasoning

The proposed pipeline is:

1. Sample frames from the video.
2. Generate structured visual observations.
3. Ask targeted follow-up questions about missing or ambiguous details.
4. Verify the cues that the reasoning model intends to use.
5. Condense observations and answers into a summary of relevant facts.
6. Combine the summary with available textual and audio information to produce a task prediction.

Additional experiments will compare descriptions across models and test calibrated voting across multiple pipelines. Voting weights should be estimated using a separate calibration set.

## Experimental Plan

### Datasets

- **VIBE:** Primary evaluation dataset proposed in the project notes.
- **MELD:** Additional dataset proposed for evaluation; task alignment and preprocessing remain to be defined.

Dataset access, licenses, splits, and preprocessing details will be documented before implementation.

### Modality Ablations

Evaluate the following input configurations:

| Configuration | Video | Text | Audio |
| --- | :---: | :---: | :---: |
| Video only | ✓ | | |
| Video + text | ✓ | ✓ | |
| Video + audio | ✓ | | ✓ |
| Video + audio + text | ✓ | ✓ | ✓ |

### Candidate Models

The brainstorming notes identify these candidates; final selection will depend on availability, hardware requirements, and support for the planned experiments:

- InternVL2: 4B, 8B, and 26B variants
- Qwen2.5-VL: 3B and 7B variants
- CogVLM2-Video
- GPT-4o mini as an optional comparison model

The main VLM experiments are intended to use open-source models. The downstream LLM and audio-processing approach remain to be selected.

### Variables to Compare

- Frame count and sampling strategy, including testing beyond the 30-frame limit discussed in the notes where model support permits.
- Free-form versus structured visual descriptions.
- Single-pass descriptions versus iterative VLM/LLM questioning.
- Unfiltered versus verified cues.
- Single descriptions versus consistency across repeated descriptions or different models.
- Frozen models versus task-specific adaptation.
- Individual pipelines versus calibrated ensembles.

### Evaluation

Report scores using the selected datasets' task-appropriate evaluation protocols. Also track computational cost and latency to assess tradeoffs between CNN and VLM approaches.

Keep training, calibration, and evaluation data separate. Review representative failures to distinguish omitted cues, unsupported details, and incorrect interpretations. Metrics, training parameters, and hardware details remain to be finalized.

## Related Work

The project notes draw on:

- VIBE and its discussion of visual social perception, observation-level cues, and calibrated voting.
- A multimodal video/text/audio paper using a 3D CNN visual component.
- ChatCaptioner-style iterative questioning between an LLM and a visual model.
- LLoVi-style summarization before downstream reasoning.
- Hu et al. (2025) and Liu et al. (2025b), mentioned in connection with frame sampling.

Full bibliographic references and links remain to be added after confirming the exact papers.

## Roadmap

- [ ] Confirm reference papers, dataset access, and evaluation tasks.
- [ ] Select models and define the compute budget.
- [ ] Reproduce the baseline pipeline.
- [ ] Run modality and frame-sampling ablations.
- [ ] Implement structured descriptions and iterative questioning.
- [ ] Evaluate cue verification and observation-only prompting.
- [ ] Compare model adaptation and calibrated voting.
- [ ] Report results, costs, and failure analysis.

## Pipeline

- `qwen_omni.py` loads Qwen3-Omni-30B-A3B-Instruct through the vLLM Python API.
- `llm.py` calls GPT-OSS-120B through RCAC GenAI.
- `pipeline.py` builds requests with `describe_request()` and `decide_request()`, calls GPT-OSS in `decompose()`, and extracts A or B with `parse_answer()`.
- `run_baseline.py` describes and decomposes once per video, then answers each question from its claims and writes one JSONL row per question.
- `prompts/` contains the baseline prompts. Select the description prompt at `describe>`.

### Describe prompt

We combined VIBE's Level 1 face and body prompts (from its emotion-prediction experiment) into one prompt and added speech. Speech only shows up if the prompt ends with a response format that has a `Speech: "..."` slot; a plain "quote what the speaker says" instruction is ignored.

Two candidates (which should we use?):

- [`prompts/describe_speaker_focused.txt`](prompts/describe_speaker_focused.txt): speaker-focused. Fewer assertions, but less room for hallucination. Sample: [`results/describe_speaker_focused.jsonl`](results/describe_speaker_focused.jsonl)
- [`prompts/describe_speaker_and_surroundings.txt`](prompts/describe_speaker_and_surroundings.txt): speaker + surroundings. More assertions, and more room for hallucination. Sample: [`results/describe_speaker_and_surroundings.jsonl`](results/describe_speaker_and_surroundings.jsonl)

## Results

### Notes for all experiments

- Dev set: 238 questions, used to develop prompts. Test set: 232 held-out questions.
- The step that splits each description into statements (GPT-OSS) uses the same prompt in every experiment. GPT-OSS runs on RCAC's server, not on our GPU, so we could not freeze it.

### 1. Baseline

**What:** Our starting pipeline. Every experiment is compared to it.

**Setup:** Baseline describe prompt + original decide prompt

**Results:**

- Dev set: 164 / 238 (68.9%)
- Test set: 170 / 232 (73.3%)

### 2. Structured prompting: describe prompt

**What:** Does a different describe prompt help?

**Setup:** Describe prompt changes, original decide prompt, dev set

**Results:**

- Baseline: 164 / 238 (68.9%)
- V3 (structured slots): **174 / 238 (73.1%)**
- V7 (VIBE prompt + voice): 163 / 238 (68.5%)
- V8 (V7 + voice quality): 161 / 238 (67.6%)
- VIBE prompt: 170 / 238 (71.4%)

**Takeaway:** V3 scored highest

### 3. Structured prompting: decide prompt

**What:** Does a different decide prompt help?

**Setup:** Baseline describe prompt, decide prompt changes, dev set

**Results:**

- d0 original: 164 / 238 (68.9%)
- d1 evidence: 163 / 238 (68.5%)
- d2 negation: 171 / 238 (71.8%)
- d3 few-shot: 165 / 238 (69.3%)
- d4 both orders: **175 / 238 (73.5%)**
- Order check (options A and B swapped): d0 gives 160 / 238 (67.2%), d4 gives 172 / 238 (72.3%)

**Takeaway:** d4 is the best decide prompt (+11 questions). D4 keeps its higher accuracy in swap test as well.

### 4. Temporal prompting

**What:** Does describing the clip piece by piece, in time order, help?

**Setup:** Clip split into m = 2 or 3 time pieces, described in order, original decide prompt

**Results:**

- Dev set: baseline 164 / 238 (68.9%), m=2 170 / 238 (71.4%), m=3 165 / 238 (69.3%)
- Test set: baseline 170 / 232 (73.3%), m=2 163 / 232 (70.3%), m=3 163 / 232 (70.3%)

**Takeaway:** No real effect either way, so it was not used.

### 5. Verification loop

**What:** Qwen re-watches the clip and fixes wrong statements, for up to 5 rounds.

**Setup:** Original decide prompt, dev set, two versions:

- Flat: starts from the baseline description; GPT-OSS rewrites it after each check
- Timeline: Qwen writes a time-ordered list and checks each statement and its timing

**Results:**

- Flat: Qwen flagged 1 of 6,457 statements. Score 164 / 238 (68.9%) before and after.
- Timeline: Qwen flagged 0 statements. Score 160 / 238 (67.2%) before and after.

**Takeaway:** Qwen approves its own statements, so the loop changes nothing.

### 6. Hallucination rate

**What:** How many of Qwen's statements are wrong? Humans watched each clip and labeled every statement.

**Setup:** Test set, statements from the baseline and V3 describe prompts

**Results:**

- Baseline: 211 / 1,284 statements wrong (16.4%), four annotators
- V3: 347 / 2,298 statements wrong (15.1%), four annotators

**Takeaway:** About 1 in 6 statements is wrong. V3 showed a little less hallucination rate.

### 7. Removing hallucinations

**What:** Since the loop caught nothing, we used the human labels to see whether removing wrong statements helps.

**Setup:** V3 describe prompt only, test set, two methods with two decide prompts each:

- Supported_only: wrong statements are deleted, so the decider never sees them
- Labeled: the decider sees every statement with its label

**Results** (V3 with nothing removed: 173 / 232, 74.6%):

| | Original decide | d4 decide |
|---|---|---|
| Supported_only | 170 / 232 (73.3%) | **177 / 232 (76.3%)** |
| Labeled | 169 / 232 (72.8%) | 174 / 232 (75.0%) |

**Takeaway:** With the original decide prompt, removing wrong statements does not help.

### 8. Additional evaluations

**What:** Does the pipeline hold up on Chinese clips, on sarcasm and contradiction, and at different audio volumes?

**Setup:** Two pipelines on each set: baseline (baseline describe + original decide) and combined (V3 describe + d4 decide). A question whose statement-splitting step failed counts as wrong.

**Results:**

| Set | Questions | Baseline | Combined (V3 + d4) |
|---|---|---|---|
| English test set | 232 | 170 (73.3%) | 170 (73.3%) |
| Chinese clips | 247 | 181 (73.3%) | **191 (77.3%)** |
| Sarcasm/contradiction, all | 105 | 56 (53.3%) | 56 (53.3%) |
| Sarcasm/contradiction, held-out only | 69 | 39 (56.5%) | 37 (53.6%) |

Audio volume (test set, 232 questions; 0 dB is the re-encoded control, so compare with it):

| Audio | Baseline | Combined (V3 + d4) |
|---|---|---|
| −12 dB | 165 (71.1%) | 165 (71.1%) |
| −6 dB | 164 (70.7%) | **178 (76.7%)** |
| 0 dB (control) | 163 (70.3%) | 177 (76.3%) |
| +6 dB | 157 (67.7%) | 175 (75.4%) |
| +12 dB | 164 (70.7%) | 172 (74.1%) |

Notes:

- English test set, combined: d4 run on V3's saved statements.
- Sarcasm/contradiction: held-out = 30 English held-out + 39 Chinese questions (the other 36 are dev-set questions). The baseline lost 4 questions to failed statement splitting.

**Takeaway:** Chinese clips score as well as English ones (different shows, so not a clean comparison). Sarcasm and contradiction are much harder (about 54%) for both pipelines. Volume changes of ±6 dB move the score by a few questions; combined stays above baseline at every level except −12 dB, where they tie.
