# test100_audio: audio-level test (proposal §4.6)

`data/test100` with the clips' audio at five volumes, to test whether the pipeline's accuracy depends on how
loud the audio is. Built by `make_audio.py` into five dataset folders, each laid out like `data/test100`
(same 232 questions, same question ids):

| Folder | Audio | RMS level (median) | Loudest peak | Clipped clips |
| --- | --- | --- | --- | --- |
| `data/test100_audio_0db` | re-encoded, no gain (**control**) | −37.1 dBFS | −14.8 dBFS | 0 |
| `data/test100_audio_m6db` | −6 dB | −43.1 dBFS | −20.8 dBFS | 0 |
| `data/test100_audio_p6db` | +6 dB | −31.1 dBFS | −8.7 dBFS | 0 |
| `data/test100_audio_m12db` | −12 dB | −49.1 dBFS | −26.8 dBFS | 0 |
| `data/test100_audio_p12db` | +12 dB | −25.1 dBFS | −2.7 dBFS | 0 |

- **Video is copied untouched** (`-c:v copy`): every frame is identical to the original (checked).
- **Audio** is decoded, scaled and re-encoded as MP3 with the source's sample rate, channels and bitrate. All
  levels go through the same re-encode; the **0 dB set is the control**, so compare the other levels with it,
  not with the raw clips. Re-encoding alone lowers the level by about 0.5 dB (0 dB control vs raw files); the
  other sets are within ±0.1 dB of their target gain from the control. Timing is unchanged (no offset; MP3
  adds ~26 ms of padding at the end).
- **No clipping:** every clip peaks at −14.3 dBFS or below in the original, so even +12 dB stays below 0 dBFS (loudest +12 dB peak: −2.7 dBFS).
- `loudness.csv`: peak and RMS level (dBFS) of every clip at every level and in the original.

## Building the clips

The re-encoded clips (~120 MB per level, ~600 MB in all) are not in git. Build them once (about 1.5 minutes, no GPU):

```bash
.venv/bin/python data/test100_audio/make_audio.py
```

The output is deterministic: check that `md5sum` of the generated clips matches `checksums.txt`
(`cd data && md5sum -c test100_audio/checksums.txt`).

## Running

One session per level (the dataset is chosen when the model loads):

```bash
bash scripts/start.sh --data data/test100_audio_0db     # then: prompts/describe_speaker_and_surroundings.txt
bash scripts/start.sh --data data/test100_audio_m6db
bash scripts/start.sh --data data/test100_audio_p6db
bash scripts/start.sh --data data/test100_audio_m12db
bash scripts/start.sh --data data/test100_audio_p12db
```

Results go to `results/test100_audio_<level>/`. Compare each level with the 0 dB control on the same
questions, e.g.

```bash
.venv/bin/python experiments/temporal/compare.py \
    results/test100_audio_0db/describe_speaker_and_surroundings.jsonl \
    results/test100_audio_m6db/describe_speaker_and_surroundings.jsonl \
    results/test100_audio_p6db/describe_speaker_and_surroundings.jsonl \
    results/test100_audio_m12db/describe_speaker_and_surroundings.jsonl \
    results/test100_audio_p12db/describe_speaker_and_surroundings.jsonl
```

Differences of a few questions are within run-to-run variation (see `experiments/temporal/README.md`).
