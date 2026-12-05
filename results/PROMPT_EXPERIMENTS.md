# Prompt experiments: results summary


**Bottom line.** On the 238 `sampled100` questions, no description prompt (v3, v7, v8) beats the baseline on
the questions they were not designed on (51–238). Changing the **decide** prompt helps more: rating each
interpretation on its own (`d4_both_orders`) takes the baseline from 164 to **175/238**, the best result so
far, and holds when the options are swapped (172). Separately, the decider has a strong position bias: about
a quarter of its answers change when the two options are listed in the other order.

## Setup

Pipeline: Qwen3-Omni-30B describes the clip (36 frames + audio, **describe prompt**) → GPT-OSS-120B splits the
description into assertions (`prompts/decompose.txt`) → Qwen3-Omni, text only, picks interpretation A or B
(**decide prompt**, originally `prompts/decide.txt`).

Data: `data/sampled100`, 238 questions on 100 English clips. Questions 1–50 were used to design v1–v3, so
comparisons use **questions 51–238** where it matters.

| Prompt | What it is |
| --- | --- |
| **Baseline** `prompts/describe_speaker_and_surroundings.txt` | Speech; changes in the speaker's face and body, without adjectives or emotions; rest of the clip. |
| VIBE prompt `prompts/describe_speaker_focused.txt` | VIBE's Appendix D prompts (Figs. 13, 14, 17) plus "Quote what the speaker says". Reference only. |
| v3 `prompts/mainprompt_v3` | Structured slots (speaker, speech, face, tone of voice, gaze, body, other people, contact, sounds, setting); describe, don't interpret; start and end of the clip. |
| v7 `prompts/mainprompt_v7` | **VIBE prompt** + one sentence on the speaker's voice (pitch, loudness, speed, pauses, emphasis). |
| v8 `prompts/mainprompt_v8` | v7 + voice quality (shaky, breathy, tense, flat, strained) and stretched-out words. |

## Description prompts (original decide prompt)

| Prompt | All 238 | Qs 1–50 | **Qs 51–238** |
| --- | --- | --- | --- |
| **Baseline** | 164 (68.9%) | 28 (56.0%) | **136 (72.3%)** |
| v3 | 174 (73.1%) | 38 (76.0%) | 136 (72.3%) |
| v7 | 163 (68.5%) | 31 (62.0%) | 132 (70.2%) |
| v8 | 161 (67.6%) | 27 (54.0%) | 134 (71.3%) |
| VIBE prompt (reference) | 170 (71.4%) | 30 (60.0%) | 140 (74.5%) |

v3's lead on all 238 comes entirely from questions 1–50, which it was designed on; on 51–238 it ties the
baseline.

Paired with the baseline (questions only one of the two got right):

| Prompt | All 238: only baseline / only prompt (p) | Qs 51–238: only baseline / only prompt (p) |
| --- | --- | --- |
| v3 | 23 / 33 (0.23) | 21 / 21 (1.00) |
| v7 | 25 / 24 (1.00) | 18 / 14 (0.60) |
| v8 | 23 / 20 (0.76) | 17 / 15 (0.86) |
| VIBE prompt | 12 / 18 (0.36) | 9 / 13 (0.52) |

None of these differences is statistically significant.

By the cue the question is about (all 238):

| Cue | n | Baseline | v3 | v7 | v8 | Baseline + `d4_both_orders` |
| --- | --- | --- | --- | --- | --- | --- |
| smile/laugh | 39 | 19 | **26** | 14 | 14 | 25 |
| face | 112 | 83 | 87 | **88** | 87 | **88** |
| hands/gesture | 30 | **20** | 19 | 18 | 18 | **20** |
| voice/speech | 21 | 13 | **16** | 14 | **16** | 15 |
| gaze | 19 | **15** | 14 | **15** | 14 | 13 |
| posture/movement | 17 | **14** | 12 | **14** | 12 | **14** |

Smile questions vary most: v3 26, baseline 19, the voice-sentence variants 14.

## Decide prompts (baseline descriptions)

All runs reuse the baseline run's saved assertions (`scripts/run_decide.py`); only the decide prompt changes.
Re-running the original decide prompt reproduces the baseline's 238 answers exactly. Prompts are in
`prompts/decide/`.

| Decide prompt | What it does | All 238 | Qs 51–238 | vs original: only original / only this (p) |
| --- | --- | --- | --- | --- |
| `d0_original` | `prompts/decide.txt` unchanged | 164 (68.9%) | 136 (72.3%) | — |
| `d0_swap` | check: `d0_original` with the options listed in reverse order (see Position bias) | 160 (67.2%) | 132 (70.2%) | 30 / 26 (0.69) |
| `d1_evidence` | list support and contradictions for each option, then decide | 163 (68.5%) | 134 (71.3%) | 26 / 25 (1.00) |
| `d2_negation` | handle "does / does not" pairs and non-literal readings explicitly | 171 (71.8%) | 137 (72.9%) | 13 / 20 (0.30) |
| `d3_fewshot` | three invented worked examples (none from VIBE) | 165 (69.3%) | 135 (71.8%) | 17 / 18 (1.00) |
| **`d4_both_orders`** | order is random; rate each option 1–5 on its own; re-check in reverse order; pick the higher | **175 (73.5%)** | **141 (75.0%)** | **9 / 20 (0.06)** |
| `d4_both_orders_swap` | check: `d4_both_orders` with the options listed in reverse order (see Position bias) | 172 (72.3%) | 142 (75.5%) | |

d4_both_orders_swap is to verify that d4_both_orders actually worked and that reswitching orders does not affect anything anymore
Where the changes land:

| Decide prompt | "Does / does not" pairs (118) | Other questions (120) | Chooses the first-listed option (correct: 116) |
| --- | --- | --- | --- |
| `d0_original` | 80 | 84 | 92 |
| `d1_evidence` | 77 | 86 | 123 |
| `d2_negation` | **87** | 84 | 109 |
| `d3_fewshot` | 83 | 82 | 101 |
| `d4_both_orders` | 85 | **90** | 97 |

- `d4_both_orders` improves every group and is the best result so far (p = 0.06, just short of significant).
- `d2_negation` gains only on the "does / does not" pairs it targets (80 → 87).
- `d1_evidence` overshoots the position bias (it now favors the first option).

## v3 with the top decide prompts

The three best decide prompts on the baseline, run on v3's saved assertions (`mainprompt_v3_2.jsonl`):

| Decide prompt | v3: all 238 | v3: Qs 51–238 | Baseline: all 238 | Baseline: Qs 51–238 |
| --- | --- | --- | --- | --- |
| original (`prompts/decide.txt`) | 174 (73.1%) | 136 (72.3%) | 164 (68.9%) | 136 (72.3%) |
| `d4_both_orders` | 173 (72.7%) | 135 (71.8%) | **175 (73.5%)** | **141 (75.0%)** |
| `d2_negation` | 170 (71.4%) | 132 (70.2%) | 171 (71.8%) | 137 (72.9%) |
| `d3_fewshot` | **180 (75.6%)** | **139 (73.9%)** | 165 (69.3%) | 135 (71.8%) |

- **The best decide prompt depends on the description.** `d4_both_orders` helps the baseline (+11 questions,
  68.9% → 73.5%) but not v3 (73.1% → 72.7%); `d3_fewshot` helps v3 (73.1% → 75.6%) but barely the baseline
  (68.9% → 69.3%); `d2_negation` lowers v3 (73.1% → 71.4%).
- **v3 + `d3_fewshot` is the highest score on all 238 (180, 75.6%)**, but much of it is on questions 1–50,
  which v3 was designed on. On 51–238 it is 73.9%, behind the baseline + `d4_both_orders` (75.0%).
- **Nothing here is significant on 51–238.** v3 + `d3_fewshot` vs v3 original: 8 / 11 questions only one gets
  right (p = 0.65); vs baseline + `d4_both_orders`: 14 / 16.

## Position bias in the decide step

We tested whether the order of the two options changes the decider's answer, tried to fix it, and checked
the fix the same way. Each check runs the same decide prompt on the same assertions, once in the dataset's
order and once with the two options listed in reverse order (`*_swap.txt`, where the answer is mapped back
to the dataset's lettering). If the order did not matter, the two runs would give the same answers.

| Step | Runs | Result |
| --- | --- | --- |
| 1. Does the order matter? (original prompt, no reverse check) | `d0_original` vs `d0_swap` | **Yes.** 164 vs 160, and **56 of 238** answers change with the order, 54 of them toward the option listed second. |
| 2. Fix: `d4_both_orders` | `d4_both_orders` | Tells the decider the order is random, rates each option 1–5 on its own, re-checks reading B first. **175/238**, the best result. |
| 3. Did the fix work? | `d4_both_orders` vs `d4_both_orders_swap` | **No.** 175 vs 172, and **55 of 238** answers still change with the order, 50 toward the option listed second. |

So `d4_both_orders` is more accurate in both orders, but the reverse-order check in the prompt does not stop
the order from deciding the answer. The order effect is not removed by a prompt; making answers independent
of the order needs both orders to be run and combined. Details and examples: `results/ORDER_BIAS.md`.

## Findings

1. **Description changes trade wins for losses.** On 51–238, v3 ties the baseline (21 vs 21 questions only
   one of them gets right), and v7 and v8 are a few questions behind. No description change is significant.
2. **Voice is what v3 adds, but it cuts both ways.** v3's reasoning cites the speaker's voice in 18 of its 21
   wins over the baseline on 51–238. Voice-quality words act like emotion labels for the decider: "strained"
   helped on anger and frustration and hurt on passion and "not anger"; "clear and steady" pushed answers
   toward "calm". v8 (which adds those quality words to v7) is not better than v7.
3. **Extra slots give the decider more to over-read.** On 51–238, in the 16 questions v7 got right and v3
   missed, v3's reasoning cited other people or contact in 3 (e.g. reasoning about Person B on a question
   about the speaker), versus 1 of v3's 20 wins over v7.
4. **Perception is not stable across prompts.** On `video_280` (a man shouting), v3's description says "loud,
   forceful"; v7's says "low". Same audio, same model.
5. **The decide step matters more than the description wording.** `d4_both_orders` (+11) gains more than any
   description change, and the order of the two options alone changes about a quarter of the answers.
6. **The decider's typical errors** (examples in `results/DECIDER_ERRORS.md`): picking the wrong side of
   "does / does not" pairs, taking smiles at face value, ruling out an emotion because a stereotypical cue
   ("clenched fists") is not mentioned, and arguing for one option and then naming the other.

## Noise to keep in mind

- **GPT-OSS decompose is not deterministic across runs.** Qwen's descriptions and decide answers are
  reproducible, but the same description can be split into different assertions in two runs. The baseline's
  full run and an earlier 50-question run give identical descriptions on questions 1–50 but 3 different
  answers; v7 scored 137 and 132 on the same 188 questions in two runs.
- One question is 0.4 points on 238 questions. A difference needs to be about 10+ questions with few
  questions going the other way to be significant.

## Next steps

- Run `d4_both_orders` (and `d2_negation`) on v3, v7 and v8, so every description is compared under the same,
  best decide prompt.
- Score methods in both option orders, or use an order-consistent final answer (`results/ORDER_BIAS.md`).
- Confirm the best combination once on the held-out test set (`data/test391`).

## Files

- Runs: `results/sampled100/describe_speaker_and_surroundings_2.jsonl` (baseline), `mainprompt_v3_2.jsonl`,
  `mainprompt_v7.jsonl`, `mainprompt_v8.jsonl`, `describe_speaker_focused.jsonl` (VIBE prompt).
- Decide reruns: `results/sampled100/decide/describe_speaker_and_surroundings_2__<decide prompt>.jsonl`.
- Check any run's prompts and score: `python3 scripts/check_run.py <file>`.
- Score tables: `python3 scripts/summarize_results.py --write` → `results/sampled100/SUMMARY.md`.
- Earlier batch experiments (v1, v2, v4–v6, temporal) are in `results/sampled100/` and the git history.
