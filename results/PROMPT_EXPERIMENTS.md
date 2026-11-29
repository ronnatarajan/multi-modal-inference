# Description-prompt experiments (Stage 1): results summary


**Bottom line:** none of the description prompts tested (structured slots v1–v4, leaner VIBE-based
variants v5–v8, temporal segmentation) beats the baseline or VIBE's own prompt on questions they were not designed on
(the decide-step change `d4_both_orders` does better; see below). Every
change fixes some questions and breaks about as many. The two strongest clues to where the remaining errors
come from point at perception reliability and the decide step, not the description wording.

## Setup

Pipeline (unchanged in every run): Qwen3-Omni-30B describes the clip (36 frames + audio) → GPT-OSS-120B splits
the description into assertions (`prompts/decompose.txt`) → Qwen3-Omni, text only, picks A or B
(`prompts/decide.txt`). Only the describe prompt varies.

| Set | Folder | Role |
| --- | --- | --- |
| Dev | `data/sampled100` (238 questions, 100 clips) | develop prompts. **Questions 1–50 were used to design v1–v3**, so comparisons use **51–238** where possible. |
| Test | `data/test391` (391 questions, 175 English clips not in sampled100) | held out; run once per finished method |

**Baseline** = `prompts/describe_speaker_and_surroundings.txt` (speech; changes in the speaker's face and
body without adjectives or emotions; rest of the clip). Every prompt is compared with it below.

**VIBE prompt** = `prompts/describe_speaker_focused.txt`: VIBE's Appendix D prompts (Figs. 13, 14, 17,
checked against the paper's PDF) plus "Quote what the speaker says". It is kept as a second reference.

## Prompts tested

| Prompt | What it is |
| --- | --- |
| v1 `mainprompt` | Structured slots per proposal §3.1: setting, people, speaker face/gaze/body, contact, others, speech, tone, sounds, mismatches. `prompts/mainprompt` was edited later; the text v1 ran with is `results/sampled100/mainprompt_2.prompt.txt`. |
| v2 | v1 minus Mismatches slot and laugh track; no absence statements; more banned words; "describe changes over time". **8/24 descriptions looped** ("Her mouth opens again. Her mouth closes…") to the token cap. |
| v3 | v2 with change-over-time limited (start/end + at most two changes, no repeats, ≤4 sentences per slot). |
| v4 | v3 + intensity rule (slight / moderate / strong). |
| v5 | VIBE prompt + voice sentence + intensity rule. |
| v6 | v5 with a voice sentence based on sarcasm-prosody research (pitch contour, rate change, stretched syllables). |
| v7 | **VIBE prompt + one voice sentence** (pitch, loudness, speed, pauses, emphasis). Single change. |
| v8 | v7 + voice quality (shaky, breathy, tense, flat, strained) and stretched-out words. |
| v4 temporal m=2 | v4 through the temporal runner, clip split in halves. |

## Results on the dev set (sampled100)

### Full runs, all 238 questions

| Prompt | All 238 | Qs 1–50 (v1–v3 designed here) | **Qs 51–238** |
| --- | --- | --- | --- |
| **Baseline** (`describe_speaker_and_surroundings`) | 164 (0.689) | 28 | 136 (0.723) |
| VIBE prompt (`describe_speaker_focused`) | 170 (0.714) | 30 | **140 (0.745)** |
| v3 | **174 (0.731)** | **38** | 136 (0.723) |
| v7 | 163 (0.685) | 31 | 132 (0.702) |
| v8 | 161 (0.676) | 27 | 134 (0.713) |

v3's lead on all 238 comes entirely from questions 1–50. On 51–238, v3 ties the baseline (136) and the VIBE
prompt is ahead of every other prompt.

Paired with the baseline on all 238 (questions only one of the two got right):

| Prompt | Only baseline right | Only prompt right | p (sign test) |
| --- | --- | --- | --- |
| VIBE prompt | 12 | 18 | 0.36 |
| v3 | 23 | 33 | 0.23 |
| v7 | 25 | 24 | 1.00 |
| v8 | 23 | 20 | 0.76 |

By cue type (all 238):

| Cue | n | Baseline | VIBE prompt | v3 | v7 | v8 |
| --- | --- | --- | --- | --- | --- | --- |
| smile/laugh | 39 | 19 | 21 | **26** | 14 | 14 |
| face | 112 | 83 | 86 | 87 | **88** | 87 |
| hands/gesture | 30 | 20 | **22** | 19 | 18 | 18 |
| voice/speech | 21 | 13 | 14 | **16** | 14 | **16** |
| gaze | 19 | **15** | **15** | 14 | **15** | 14 |
| posture/movement | 17 | **14** | 12 | 12 | **14** | 12 |

Smile questions differ most: v3 gets 26/39, the VIBE prompt 21, the baseline 19, the voice-sentence variants 14.

### Partial runs (compared with the VIBE prompt on the same questions)

These batches were compared with the VIBE prompt, which has answers on every question.

| Prompt | Questions | Prompt | VIBE prompt | v3 | Only VIBE / only prompt right |
| --- | --- | --- | --- | --- | --- |
| v1 | 1–50 | 25 | 30 | 38 | 8 / 3 |
| v2 (4 qs skipped: looping) | 1–50 | 29 | 30 | 38 | 7 / 6 |
| `describe_speaker_and_surroundings` | 1–100 | 68 | 68 | 71 | 8 / 8 |
| v4 | 51–100 | 37 | 38 | 33 | 5 / 4 |
| v4 temporal m=2 | 51–100 | 33 | 38 | 33 | 9 / 4 |
| v5 | 101–170 | 40 | 43 | 49 | 5 / 2 |
| v6 | 101–170 | 40 | 43 | 49 | 7 / 4 |

No difference here is statistically significant.


## Findings

1. **Description changes trade wins for losses.** On 188 untouched dev questions and on 200 test questions,
   every variant lands within a few questions of the baseline. Single 50-question batches are misleading:
   which prompt "wins" flips from batch to batch (e.g. v3 last on 51–100, first on 121–170).
2. **Voice is what v3 adds, but it cuts both ways.** On 51–238, v3's reasoning cites the speaker's voice in
   18 of its 21 wins over the baseline (and 14 of 17 over the VIBE prompt); the baseline's reasoning on the
   same questions cites voice in 5. Voice-quality words act like emotion labels for the decider: "strained" helped on anger
   and frustration and hurt on passion and "not anger"; "clear and steady" pushed answers toward "calm".
3. **Extra slots give the decider more to over-read.** 91% of question cues are the speaker's own face and
   body, which VIBE's prompt already targets. In the 20 questions v7 got right and v3 missed, v3's reasoning
   cited other people or contact in 6, versus 1 of v3's 19 wins over v7 (e.g. reasoning about Person B on a
   question about the speaker).
4. **v3 errs toward negative readings.** In 17 of the 20 questions where v7 was right and v3 wrong, v3 chose
   the non-positive option.
5. **Perception is not stable across prompts.** On `video_280` (a man shouting), v3's description says
   "loud, forceful"; v7's says "low". Same audio, same model. A verification step could catch this; prompt
   wording cannot.
6. **The VIBE prompt never names the smile.** In the 27 smile questions in 51–238, the VIBE prompt and v8
   descriptions never mention a smile (their "no adjectives" rule); the baseline mentions it in 6, v3 in 15.
   It doesn't predict accuracy, since the decider receives the fact anyway.
7. **Temporal segmentation (m=2) hurt v4** on 51–100 (33 vs 37); all losses were on split clips. No temporal
   baseline run exists to tell whether this holds for every prompt.

## Noise to keep in mind

- **GPT-OSS decompose is not deterministic across runs.** The VLM descriptions for a prompt are identical
  between runs, but 16/50 decompositions differed in one check, and v7 scored 137 vs 132 on the same 188
  questions in two runs. That is about ±5 questions from decompose alone, larger than most prompt gaps.
- Same check with the baseline: its full run and an earlier 50-question run give identical descriptions on
  questions 1–50 (50/50), but 3 of the 50 answers differ (47/50 the same), again from decompose.
- One question is 0.4 points on 238, 2 points on 50, 5 points on 20.

## Decide-step experiments (in progress)

`scripts/run_decide.py` reruns only the decide step from a finished run's saved assertions, with a different
decide prompt (`prompts/decide/`) or GPT-OSS-120B as the decider. Re-running the original decide prompt
reproduces all 238 answers exactly, so differences come from the change being tested.

On the VIBE prompt's assertions (all 238):

| Decide variant | Accuracy | vs original: only original right / only variant right |
| --- | --- | --- |
| `d0_original` (control) | 170 (0.714) | — |
| `d0_swap` (options in reverse order) | 158 (0.664) | 50 answers change with the order, all toward the second-listed option (see `results/ORDER_BIAS.md`) |
| `d1_evidence` (list support and contradictions for each option) | 157 (0.660) | 29 / 16 |
| `d2_negation` (handle "does not" pairs and non-literal readings) | 171 (0.718) | 14 / 15 |
| GPT-OSS-120B as decider (original prompt) | 170 (0.714) | 19 / 19 |

On v3's assertions, GPT-OSS-120B as decider: 174, the same as Qwen (20 / 20).

On the baseline's assertions (`describe_speaker_and_surroundings`, all 238):

| Decide variant | Accuracy | vs original: only original right / only variant right |
| --- | --- | --- |
| `d0_original` (control; reproduces the baseline run's 238 answers exactly) | 164 (0.689) | — |
| `d0_swap` | 160 (0.672) | 56 answers change with the order, 54 toward the second-listed option |
| `d1_evidence` | 163 (0.685) | 26 / 25 |
| `d2_negation` | **171 (0.718)** | 13 / 20 (p = 0.30); all of the net gain is on "does / does not" pairs (80 → 87) |
| `d3_fewshot` | 165 (0.693) | 17 / 18 |
| `d4_both_orders` (rate each option 1-5 on its own, re-check in reverse order) | **175 (0.735)** | 9 / 20 (p = 0.06); 172 with options swapped; questions 51-238: 141 |

`d4_both_orders` is the best result so far: 175/238 on the baseline's assertions, above the VIBE prompt
(170) and v3 (174) with the original decide prompt, and 141 on questions 51-238, above every description
variant. It holds in both option orders (172 swapped) but does not reduce order dependence (55 answers still
change with the order). `d2_negation` gains only on "does / does not" pairs, the error type it targets.
Neither is significant on 238 questions; both should be run with v3, v7 and v8 and confirmed on test391.
Per-error examples behind each decide prompt: `results/DECIDER_ERRORS.md`.

## Next steps

- **Decide step:** score methods in both option orders; try `d2_negation` with other descriptions (v3) and
  confirm on test391.

- **Verification loop** (proposal §3.2), motivated by finding 5.
- **Final test:** run the chosen method and the baseline once on all of test391.

All runs: `results/sampled100/`, `results/test391/`, `experiments/temporal/results/`. Per-question
side-by-sides (v3, v7 and the VIBE prompt): `results/sampled100/v3_v7_baseline_disagreements.md`. Score tables:
`python3 scripts/summarize_results.py --write`.
