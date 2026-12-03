# nonliteral: sarcasm and contradiction subset

VIBE questions where the correct answer is a **non-literal** reading of the cue (proposal §4.6): sarcasm
("she is smiling sarcastically"), or a cue that doesn't mean what it usually means ("the smile may be a mask
for her sadness", "the stern expression does not suggest anger", "trying to appear calm despite feeling sad").
**105 questions on 83 clips.**

Chosen from the question text and VIBE's correct answers only, **never from model outputs**, so the subset is
fixed before any model is scored on it. Rules (in `make_nonliteral.py`): a question is kept if its correct
interpretation names sarcasm, masking or a mismatch, or contradicts the cue's usual meaning (a positive-looking
cue such as a smile with a negative feeling, or a negative-looking cue such as a frown with a positive one,
including "does not show ..." answers). All of VIBE was searched; fewer than 100 clips qualify.

| Split | Questions | Clips |
| --- | --- | --- |
| dev (`data/sampled100`, used to tune prompts) | 36 | 25 |
| English held-out | 30 | 24 |
| Chinese | 39 | 34 |

Limits: keyword rules are approximate (a few kept questions are borderline, e.g. a cue that already says
"somber"; read `selection.jsonl` before relying on single questions), and the selection only sees the question
text, so clips that are sarcastic in the audio but whose questions are about another cue are not included.
Report results on all 105 and on the held-out 69 (English held-out + Chinese), since prompts were tuned on dev.

## Running

Run each pipeline once on the whole subset (rather than reusing other runs, which cover only 48 of these
questions plus 27 in `data/chinese100`):

```bash
bash scripts/start.sh --data data/nonliteral
```

then at `describe>`: `prompts/describe_speaker_and_surroundings.txt` (baseline). Results go to
`results/nonliteral/`. Question ids there are numbered within this subset; `selection.jsonl` gives each
question's id on the full dataset (`vibe_qid`), its split and why it was kept.

## Files

- `vibe_task.jsonl`: the 105 questions, same format as `vibe/vibe_task.jsonl`.
- `selection.jsonl`: per question, in the same order: `vibe_qid`, `video`, `split`, `in_test100`,
  `in_chinese100`, `reasons`, `fact`, `correct` (the correct interpretation).
- `video_ids.txt`: the 83 clips, in run order.
- `videos`: a link to `../../vibe/videos`.
- `make_nonliteral.py`: rebuilds the set (`python3 data/nonliteral/make_nonliteral.py`).
