# chinese100: Chinese clips for the English vs Chinese evaluation

100 random Chinese VIBE clips and every question on them (247 questions), for the proposal's English vs
Chinese comparison (§4.6). Sampled the same way as `data/test100`: the 158 Chinese clips (the VIBE clips not
in `data/sampled100/english_videos.json`) are shuffled with a fixed seed (577) and the first 100 are kept, so
everyone gets the same set. The English counterpart is `data/test100` (also a seeded random sample).

The clips come from Chinese TV dramas and have Chinese subtitles burned in; the questions (fact and
interpretations) are in English, as in all of VIBE.

## Running

```bash
bash scripts/start.sh --data data/chinese100
```

then at `describe>`: `prompts/describe_speaker_and_surroundings.txt` (baseline). Results go to
`results/chinese100/`. Compare with the English baseline on `data/test100`
(`results/test100/describe_speaker_and_surroundings.jsonl`), keeping in mind that the two languages' clips
come from different shows.

## Files

- `vibe_task.jsonl`: the 247 questions, same format as `vibe/vibe_task.jsonl`.
- `video_ids.txt`: the 100 clips, in run order.
- `videos`: a link to `../../vibe/videos` (the full dataset).
- `make_chinese100.py`: rebuilds the set (`python3 data/chinese100/make_chinese100.py`).
