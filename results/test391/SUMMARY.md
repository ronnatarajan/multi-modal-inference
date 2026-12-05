# TEST set (held out): data/test391

391 questions on 175 English clips not in sampled100. The reported test set is the first 232 questions
(100 clips). Run a finished method once; don't tune on it.

All runs below use the original decide prompt (`prompts/decide.txt`, identical to
`prompts/decide/d0_original.txt`), no verification loop (k = 0), and Qwen3-Omni-30B. Only the describe
prompt differs. Each run was made in two parts (questions 1–200, then 201–232); the totals combine them.
No questions were skipped (decompose failed: 0 in every run).

| Run | Describe prompt | Questions | Accuracy |
| --- | --- | --- | --- |
| Baseline | `prompts/describe_speaker_and_surroundings.txt` | 232 | **170/232 = 0.733** |
| V3 | `prompts/mainprompt_v3` | 232 | **173/232 = 0.746** |

Result files: `describe_speaker_and_surroundings.jsonl` + `describe_speaker_and_surroundings_q201-232.jsonl`,
and `mainprompt_v3.jsonl` + `mainprompt_v3_q201-232.jsonl`. `results/test100/` holds the same runs merged
into one 232-question file each.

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
