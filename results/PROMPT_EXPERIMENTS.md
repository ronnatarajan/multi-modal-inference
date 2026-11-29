# Description-prompt experiments (Stage 1): results summary

Sophia Yang · last updated 2026-11-29

**Bottom line:** none of the description prompts tested (structured slots v1–v4, leaner VIBE-based
variants v5–v8, temporal segmentation) beats VIBE's own prompt on questions they were not designed on. Every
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

**Baseline** = `prompts/describe_speaker_focused.txt`. It is VIBE's Appendix D prompts (Figs. 13, 14, 17,
checked against the paper's PDF) plus "Quote what the speaker says", so it is the proposal's "VIBE's original
prompt" (§4.3). `describe_speaker_and_surroundings.txt` adds a "Rest of the clip" section and is not VIBE's.

## Prompts tested

| Prompt | What it is |
| --- | --- |
| v1 `mainprompt` | Structured slots per proposal §3.1: setting, people, speaker face/gaze/body, contact, others, speech, tone, sounds, mismatches. |
| v2 | v1 minus Mismatches slot and laugh track; no absence statements; more banned words; "describe changes over time". **8/24 descriptions looped** ("Her mouth opens again. Her mouth closes…") to the token cap. |
| v3 | v2 with change-over-time limited (start/end + at most two changes, no repeats, ≤4 sentences per slot). |
| v4 | v3 + intensity rule (slight / moderate / strong). |
| v5 | Baseline + voice sentence + intensity rule. |
| v6 | v5 with a voice sentence based on sarcasm-prosody research (pitch contour, rate change, stretched syllables). |
| v7 | **Baseline + one voice sentence** (pitch, loudness, speed, pauses, emphasis). Single change. |
| v8 | v7 + voice quality (shaky, breathy, tense, flat, strained) and stretched-out words. |
| v4 temporal m=2 | v4 through the temporal runner, clip split in halves. |

## Results on the dev set (sampled100)

### Full runs, all 238 questions

| Prompt | All 238 | Qs 1–50 (v1–v3 designed here) | **Qs 51–238** |
| --- | --- | --- | --- |
| **Baseline** (`describe_speaker_focused`) | 170 (0.714) | 30 | **140 (0.745)** |
| v3 | **174 (0.731)** | **38** | 136 (0.723) |
| v7 | 163 (0.685) | 31 | 132 (0.702) |
| v8 | 161 (0.676) | 27 | 134 (0.713) |

v3's lead on all 238 comes entirely from questions 1–50. On 51–238 the baseline is ahead of every variant.

Paired with the baseline on all 238 (questions only one of the two got right):

| Prompt | Only baseline right | Only prompt right | p (sign test) |
| --- | --- | --- | --- |
| v3 | 23 | 27 | 0.67 |
| v7 | 22 | 15 | 0.32 |
| v8 | 22 | 13 | 0.18 |

By cue type (all 238):

| Cue | n | Baseline | v3 | v7 | v8 |
| --- | --- | --- | --- | --- | --- |
| smile/laugh | 39 | 21 | **26** | 14 | 14 |
| face | 112 | 86 | 87 | 88 | 87 |
| hands/gesture | 30 | **22** | 19 | 18 | 18 |
| voice/speech | 21 | 14 | 16 | 14 | 16 |
| gaze | 19 | 15 | 14 | 15 | 14 |
| posture/movement | 17 | 12 | 12 | 14 | 12 |

Smile questions differ most: v3 gets 26/39, the baseline 21, the voice-sentence variants 14.

### Partial runs (compared with the baseline on the same questions)

| Prompt | Questions | Prompt | Baseline | v3 | Only baseline / only prompt right |
| --- | --- | --- | --- | --- | --- |
| v1 | 1–50 | 25 | 30 | 38 | 8 / 3 |
| v2 (4 qs skipped: looping) | 1–50 | 29 | 30 | 38 | 7 / 6 |
| `describe_speaker_and_surroundings` | 1–100 | 68 | 68 | 71 | 8 / 8 |
| v4 | 51–100 | 37 | 38 | 33 | 5 / 4 |
| v4 temporal m=2 | 51–100 | 33 | 38 | 33 | 9 / 4 |
| v5 | 101–170 | 40 | 43 | 49 | 5 / 2 |
| v6 | 101–170 | 40 | 43 | 49 | 7 / 4 |

No difference here is statistically significant.

## Results on the test set (test391, first 200 questions)

| Prompt | Accuracy |
| --- | --- |
| `describe_speaker_and_surroundings` | 147/200 = 0.735 |
| v3 | 146/200 = 0.730 (18 vs 17 disagreements, p = 1.0) |

The baseline (`describe_speaker_focused`), v7 and v8 have not been run on test391.

## Findings

1. **Description changes trade wins for losses.** On 188 untouched dev questions and on 200 test questions,
   every variant lands within a few questions of the baseline. Single 50-question batches are misleading:
   which prompt "wins" flips from batch to batch (e.g. v3 last on 51–100, first on 121–170).
2. **Voice is what v3 adds, but it cuts both ways.** 14 of v3's 17 wins over the baseline on 51–238 cite the
   speaker's voice. Voice-quality words act like emotion labels for the decider: "strained" helped on anger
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
6. **The baseline never names the smile.** In all 27 smile questions in 51–238, the baseline and v8
   descriptions never mention a smile (the "no adjectives" rule). It doesn't predict accuracy, since the
   decider receives the fact anyway.
7. **Temporal segmentation (m=2) hurt v4** on 51–100 (33 vs 37); all losses were on split clips. No temporal
   baseline run exists to tell whether this holds for every prompt.

## Noise to keep in mind

- **GPT-OSS decompose is not deterministic across runs.** The VLM descriptions for a prompt are identical
  between runs, but 16/50 decompositions differed in one check, and v7 scored 137 vs 132 on the same 188
  questions in two runs. That is about ±5 questions from decompose alone, larger than most prompt gaps.
- One question is 0.4 points on 238, 2 points on 50, 5 points on 20.

## Next steps

- **Decide step** (in progress): `scripts/run_decide.py` reruns only the decide step from saved assertions.
  Four decide prompts in `prompts/decide/` (original with A/B swap for position bias, evidence weighing,
  explicit negation handling, three invented few-shot examples) plus GPT-OSS as the decider, run on the
  baseline and v7 assertions. The baseline decider leans toward B (98 A answers vs 116 correct A).
- **Verification loop** (proposal §3.2), motivated by finding 5.
- **Final test:** run the chosen method and the baseline once on all of test391.

All runs: `results/sampled100/`, `results/test391/`, `experiments/temporal/results/`. Per-question
side-by-sides: `results/sampled100/v3_v7_baseline_disagreements.md`. Score tables:
`python3 scripts/summarize_results.py --write`.
