# Hallucination annotation

Claims for the hallucination-rate evaluation (proposal §3.2): annotators watch each clip and label every
claim `supported` or `contradicted`.

| File | Claims from | Clips | Claims |
| --- | --- | --- | --- |
| `k0_assertions.csv` | `results/sampled100/describe_speaker_and_surroundings_2.jsonl` (baseline describe prompt, original `decompose.txt`, no verification) | 100 (`data/sampled100/video_ids.txt`) | 1291 |

These are the exact assertions behind the baseline's 164/238, extracted rather than regenerated: the
decompose step (GPT-OSS on the RCAC API) is not fully deterministic, so a re-run would give a different set.

Columns: `video`, `assertion_id` (`<video>_<n>`), `assertion`, plus empty `label` and `note` columns that stay
empty: labels are made in the tool below and saved to `labels/`, not typed into the CSV. Clips are in
`data/sampled100/videos/`. Split the work by clip position (`--clips 1:20`, `21:40`, `41:60`, `61:80`, `81:100`,
about 250–270 claims each); positions follow `video_ids.txt` order, not the numbers in the file names.

## Annotating

```bash
python3 results/annotation/annotate.py --name <your name> --clips 1:20
```

Open the printed `https://gateway.scholar.rcac.purdue.edu/rnode/<node>/<port>/<secret>/` link (OnDemand's
proxy to your compute node; `localhost` won't work from an OnDemand VS Code). Clip on the left, its
claims on the right; keys `1` supported, `2` contradicted, arrows to move, `n`/`p` for clips.
Only these two labels: a claim you can't confirm from the clip counts as contradicted.
Standard library only; it doesn't touch the GPU or the model in tmux.

Every click is appended to `labels/k0_assertions__<name>.jsonl` and flushed to disk at once, so a crash or an
expired OnDemand session loses nothing; rerun the same command to continue where you stopped (the last label
per claim wins). Commit your own labels file; each person writes a separate file, so there are no merge conflicts.

Regenerate the claims: `python3 scripts/export_assertions.py results/sampled100/describe_speaker_and_surroundings_2.jsonl results/annotation/k0_assertions.csv`
