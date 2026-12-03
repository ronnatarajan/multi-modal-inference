# Hallucination annotation

Claims for the hallucination-rate evaluation (proposal §3.2): annotators watch each clip and label every
claim `supported` or `contradicted`.

Clips: `data/test100` (100 random English clips, none used for prompt tuning; see its README).

| File | Claims from | Clips |
| --- | --- | --- |
| `baseline_assertions.csv` | `results/test100/describe_speaker_and_surroundings.jsonl` (baseline describe prompt) | 100 |
| `v3_assertions.csv` | `results/test100/mainprompt_v3.jsonl` (v3 describe prompt) | 100 |

The claims are the exact assertions behind each run's answers, extracted rather than regenerated: the
decompose step (GPT-OSS on the RCAC API) is not fully deterministic, so a re-run would give a different set.
Build them once both runs exist:

```bash
python3 scripts/export_assertions.py results/test100/describe_speaker_and_surroundings.jsonl results/annotation/baseline_assertions.csv
python3 scripts/export_assertions.py results/test100/mainprompt_v3.jsonl results/annotation/v3_assertions.csv
```

Columns: `video`, `assertion_id` (`<video>_<n>`), `assertion`, plus empty `label` and `note` columns that stay
empty: labels are made in the tool below and saved to `labels/`, not typed into the CSV. Split the work by
clip position (`--clips 1:20`, `21:40`, `41:60`, `61:80`, `81:100`); positions follow
`data/test100/video_ids.txt` order, not the numbers in the file names.

## Annotating

```bash
python3 results/annotation/annotate.py --name <your name> --claims results/annotation/baseline_assertions.csv --clips 1:20
```

(`--claims results/annotation/v3_assertions.csv` for the v3 set.) Open the printed
`https://gateway.scholar.rcac.purdue.edu/rnode/<node>/<port>/<secret>/` link (OnDemand's proxy to your
compute node; `localhost` won't work from an OnDemand VS Code). Clip on the left, its claims on the right;
keys `1` supported, `2` contradicted, arrows to move, `n`/`p` for clips.
Only these two labels: a claim you can't confirm from the clip counts as contradicted.
Standard library only; it doesn't touch the GPU or the model in tmux.

Every click is appended to `labels/<claims file>__<name>.jsonl` (e.g. `labels/baseline_assertions__minwoo.jsonl`)
and flushed to disk at once, so a crash or an expired OnDemand session loses nothing; rerun the same command
to continue where you stopped (the last label per claim wins). Commit your own labels file; each person
writes a separate file, so there are no merge conflicts.

## Reviewing Stage 2 verification results

The flat-claim and timeline results under `results/*-verification-100-sample/`
use sampled100. To review a checkpoint, pick an annotation CSV and its matching
`.research.json` from the same run's `annotation/` directory. Pass both files
to the annotator and point it to the sampled100 videos.

```bash
python3 results/annotation/annotate.py --name <your name> --claims <claims.csv> \
  --research <matching.research.json> --videos data/sampled100/videos
```

Open **Review results** in the annotator to see the selected clip's A/B
predictions and model explanations.
