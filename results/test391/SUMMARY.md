# TEST set (held out): data/test391

391 questions on 175 English clips not in sampled100. The reported test set is the first 232 questions
(100 clips). Run a finished method once; don't tune on it.

All runs below use the original decide prompt (`prompts/decide.txt`, identical to
`prompts/decide/d0_original.txt`), no verification loop (k = 0), and Qwen3-Omni-30B. Only the describe
prompt differs. Each run was made in two parts (questions 1–200, then 201–232); the totals combine them.
No questions were skipped (decompose failed: 0 in every run). No decide-only reruns (d1–d4, swap) have been
run on the test set; those exist only for the dev set (`results/sampled100/decide/`).

| Run | Describe prompt | Questions | Accuracy |
| --- | --- | --- | --- |
| Baseline | `prompts/describe_speaker_and_surroundings.txt` | 232 | **170/232 = 0.733** |
| V3 | `prompts/mainprompt_v3` | 232 | **173/232 = 0.746** |

## Where the runs are and who ran them

| Run | Questions | File (in `results/`) | Run by | When |
| --- | --- | --- | --- | --- |
| Baseline | 1–200 | `test391/describe_speaker_and_surroundings.jsonl` | Sophia | Nov 26 (commit `8742722`) |
| V3 | 1–200 | `test391/mainprompt_v3.jsonl` | Sophia | Nov 26 (commit `8742722`) |
| Baseline | 201–232 | `test391/describe_speaker_and_surroundings_q201-232.jsonl` | Minwoo | by Nov 30 (commit `f39e9ee`) |
| V3 | 201–232 | `test391/mainprompt_v3_q201-232.jsonl` | Minwoo | by Nov 30 (commit `f39e9ee`) |
| Both, merged | 1–232 | `test100/describe_speaker_and_surroundings.jsonl`, `test100/mainprompt_v3.jsonl` | Minwoo | by Nov 30 (commit `f39e9ee`) |
| Temporal, m = 2 and m = 3 | 1–232 | `../experiments/temporal/results/test100/` | Neha | by Dec 1 (commit `2e1ac32`) |

Each run in `test391/` also has a `.prompt.txt` (the exact describe prompt used) and a `.descriptions.json`.
"By" dates are commit times; the actual run time of those runs is not recorded.

## By part

| Questions | Baseline | V3 |
| --- | --- | --- |
| 1–200 | 147/200 = 0.735 | 146/200 = 0.730 |
| 201–232 | 23/32 = 0.719 | 27/32 = 0.844 |
| All 232 | 170/232 = 0.733 | 173/232 = 0.746 |

## V3 paired with the baseline

| Questions | Only baseline right | Only V3 right | p (sign test) |
| --- | --- | --- | --- |
| 1–200 | 18 | 17 | 1.000 |
| 201–232 | 2 | 6 | 0.289 |
| All 232 | 20 | 23 | 0.761 |

V3's 3-question lead comes entirely from questions 201–232; on questions 1–200 it is 1 behind. The
difference is not significant (p = 0.76).
