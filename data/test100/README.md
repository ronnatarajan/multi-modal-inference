# test100: annotation set

100 random English VIBE clips and every question on them (232 questions), used for the hallucination
annotation. None of them are in `data/sampled100`, which was used to tune the prompts.

They are the first 100 clips of `data/test391` (the 175 English clips not in sampled100), whose order
was shuffled with a fixed seed (577), so this is a seeded random sample and everyone gets the same 100.
95 are *Friends* and 5 *The Big Bang Theory*.

## Running

```bash
bash scripts/start.sh --data data/test100
```

then at `describe>`: `prompts/describe_speaker_and_surroundings.txt` (baseline) and `prompts/mainprompt_v3`.
Results go to `results/test100/`.

## Files

- `vibe_task.jsonl`: the 232 questions, same format as `vibe/vibe_task.jsonl`.
- `video_ids.txt`: the 100 clips, in run order.
- `videos`: a link to `../../vibe/videos` (the full dataset), so the clips are not copied into git.
- `make_test100.py`: rebuilds the set (`python3 data/test100/make_test100.py`).
