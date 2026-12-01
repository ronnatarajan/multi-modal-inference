# Temporal change prompting

Proposal Section 3.1. Does describing a clip piece by piece, in order, help the model notice how the speaker
changes over time, compared with describing the whole clip at once?

Only stage 1 (describe) differs from the baseline. Decompose and decide are the baseline's (`pipeline.py`,
`prompts/decompose.txt`, `prompts/decide.txt`), and all model settings come from the shared `qwen_omni.py`.

## Method

- **Segments.** Each clip is cut into *m* equal time segments, *m* = 2 or 3. (*m* = 1 is the baseline; use the
  `run_baseline.py` results for it.)
- **Frames.** The baseline's 36 frames are split evenly: 18 per segment for *m* = 2, 12 for *m* = 3, evenly
  spaced within each segment.
- **Audio.** Each segment gets only the audio for its own time window.
- **Short clips.** Every segment must be at least 1 s long, so a clip gets *m*_eff = min(*m*, ⌊length in s⌋)
  segments. A clip under 2 s is never split: it gets exactly the baseline's request and description. In
  sampled100 (100 clips):

  | | 1 segment (= baseline) | 2 segments | 3 segments |
  |---|---|---|---|
  | *m* = 2 | 33 | 67 | – |
  | *m* = 3 | 33 | 39 | 28 |

- **Prompt.** Every segment gets the baseline describe prompt unchanged
  (`prompts/describe_speaker_and_surroundings.txt`, the team's baseline since Nov 29).
  Segment 1 gets only that. Later segments also get the earlier segments' descriptions, through
  [`prompts/earlier_segments.txt`](prompts/earlier_segments.txt) (placed before the baseline prompt), which
  also tells them to describe only their own part, quote only the words spoken in it, and write
  `Speech: none` if no one speaks in it.
  - Test runs on 8 clips (Nov 29): with no such instructions, later segments copied the earlier descriptions
    and quotes; with them, copying mostly stopped (test 2). Passing the earlier descriptions *without* their
    Speech lines stopped quote copying completely but made later segments invent speech ("I'm so glad you
    called" for "that would be difficult", test 3), so the Speech lines are passed forward, and quotes that
    exactly repeat an earlier segment's are dropped when joining.
- **Order.** Round 1 describes segment 1 of every clip as one batch (plus every unsplit clip), round 2
  segment 2, and so on.
- **Output** ([`join.py`](join.py)). The segment descriptions are combined into one description in the
  baseline's format, sent to decompose in place of the baseline's single description. Decompose writes one
  observation per line and drops headings, so the time goes on every sentence instead of in a heading:

  ```
  Speech: "Fine. We don't need to. … have to have a roommate agreement. … if you don't want to."
  Face and body: At the beginning and at the end, the man's eyebrows are raised. Throughout the clip, his
  forehead is wrinkled. ... In the middle, the man's eyebrows are lowered. ...
  Rest of the clip: Throughout the clip, a man in a blue t-shirt ... stands in a room. ...
  ```

  - Speech: the segments' quotes in order, joined with `…` where the cuts were, without `none` and without a
    quote that exactly repeats an earlier segment's.
  - A sentence several segments say is written once with all their times, or "Throughout the clip" if every
    segment says it.
  - Each segment's own description is kept in the results (`segments`, and `<run>.segments.json`).
- **Known limits.** Each segment hears only about a second of audio, so words cut at a boundary can come out
  wrong ("it won't" as "it was" / "won't") and short phrases can be misheard ("I don't want you thinking of
  me" as "I don't know"); in the first test, about 2 of 8 split clips lost some meaning this way.

**What a result means.** The method changes two things relative to the baseline: the clip is segmented, and
later segments see the earlier descriptions. A difference from the baseline is the effect of the method as a
whole; it does not say which of the two caused it. (Separating them would need one more condition: segments
without the earlier-descriptions block.)

## Running it

Needs a fresh OnDemand session on a GB10 node, like the baseline (one model load per node).

```bash
bash experiments/temporal/start.sh                      # tmux session "vlm", dev set data/sampled100 (238 questions)
bash experiments/temporal/start.sh --data data/test391  # held-out test set (391 questions), final runs only
tmux attach -t vlm                                      # detach with Ctrl-b then d; never press Ctrl-C
```

At `temporal>`, `<describe prompt> m=<2|3>` plus any of `limit=N` (first N questions), `range=A:B` (questions
A+1..B, as in run_baseline.py's `A:B`) and `min=S` (only clips at least S seconds long):

```
prompts/describe_speaker_and_surroundings.txt m=3 min=3 limit=20   # test: first 20 questions on clips >= 3 s
prompts/describe_speaker_and_surroundings.txt m=2                  # full run, all questions
prompts/describe_speaker_and_surroundings.txt m=3
prompts/describe_speaker_and_surroundings.txt m=2 range=50:100     # questions 51-100 (-> ..._m2_q51-100.jsonl)
q                                                                  # quit for the day
```

`prompts/earlier_segments.txt` and the describe, decompose and decide prompts are re-read every run, so they
can be edited between runs without reloading. Python changes need a new session.

Results go to `results/<dataset>/<prompt name>_m<m>[_qA-B].jsonl` in this folder (`_2`, `_3`, ... for
reruns). Rows have the baseline's fields plus `m`, `m_eff`, `duration` and `segments` (label, start, end,
frames and description of each segment); `description` is the joined text that went to decompose. Next to
each run:

- `<same name>.prompt.txt`: the exact describe prompt and earlier-segments block used.
- `<same name>.descriptions.json` and `<same name>.segments.json`: the joined descriptions and every
  segment's description, written as soon as stage 1 finishes, so a later failure doesn't lose them.

Failures are handled as in `run_baseline.py`: if decompose still fails for a clip after the retries in
`llm.py`, that clip is skipped, its questions count as wrong and are marked `decompose_failed`, and the run
goes on.

**What to check in the test run** (then edit `prompts/earlier_segments.txt` if needed):

- Does the time order (beginning/middle/end) survive into `assertions`? If not, decompose needs a change, and
  that change would have to apply to every method, the baseline included.
- Words cut at a segment boundary: garbled, missing or quoted twice.
- Segments with no speech: does the model say so, or invent words?
- Does every segment describe the same main speaker?

## Dev and test sets

- **`data/sampled100` (dev).** Do everything here: the test run, any edits to `prompts/earlier_segments.txt`,
  and the full m = 2 and m = 3 runs. Compare with the baseline's full run on it.
- **`data/test100` (test).** The first 100 clips of `data/test391` (a seeded random sample of the English clips
  not in sampled100; 232 questions), which the team also uses for the hallucination annotation. m = 2 and
  m = 3 were run **once** each on it with the final method; see Results (test set) below. Don't change the
  method after looking at these results.
- **`data/test391`.** All 175 English clips not in sampled100 (391 questions); test100 is its first 100 clips.

The two sets don't have the same mix of questions (sampled100 was picked for variety; test391 is every other
English clip), so compare methods within a set, never a dev number with a test number.

## Comparing with the baseline

```bash
.venv/bin/python experiments/temporal/compare.py \
    results/sampled100/describe_speaker_and_surroundings_2.jsonl \
    experiments/temporal/results/sampled100/describe_speaker_and_surroundings_m2.jsonl \
    experiments/temporal/results/sampled100/describe_speaker_and_surroundings_m3.jsonl
```

The first file is the baseline's full sampled100 run (164/238). For every run: accuracy on all questions and
on the split clips (≥ 2 s), with an exact McNemar test on the paired answers; a `range=` run is compared on
its questions only. Both runs must use the same frame count (36), decompose prompt and decide prompt.

Decompose (GPT-OSS on the RCAC server) does not give the same output on every call, even at temperature 0:
two baseline runs with identical descriptions differed on 25 of 50 clips' assertions and 4 of 50 answers
(questions 51-100). So differences of a few questions between two runs can be noise.

## Results (test set, data/test100)

The final method (as in the dev runs below), run once per m on all 232 questions. Baseline:
`results/test100/describe_speaker_and_surroundings.jsonl` (the team's run).

| Run | File (`results/test100/`) | All 232 | Split clips (188) | vs baseline on 232: only baseline / only this right (p) |
|---|---|---|---|---|
| Baseline | | **170 (0.733)** | 137 | |
| Temporal m = 2 | `describe_speaker_and_surroundings_m2` | 163 (0.703) | 134 | 24 / 17 (0.35) |
| Temporal m = 3 | `describe_speaker_and_surroundings_m3` | 163 (0.703) | 135 | 21 / 14 (0.31) |

| Clips | Questions | Baseline | m = 2 | m = 3 |
|---|---|---|---|---|
| Unsplit (< 2 s) | 44 | 33 | 29 | 28 |
| 2 segments at m = 3 (2-3 s) | 108 | 79 | 73 | 77 |
| 3 segments at m = 3 (>= 3 s) | 80 | 58 | 61 | 58 |

Temporal scores 7 lower overall, but **not significantly**, and over half of the gap is run-to-run noise:

- On the unsplit clips all 44 descriptions are identical to the baseline's, yet temporal scores 4-5 lower:
  decompose and decide alone.
- On the 2-3 s clips m = 2 and m = 3 make the same two segments (identical descriptions for all 108
  questions) and score 73 and 77.
- On the split clips alone the gap is 2-3 questions (p = 0.74 and 0.86).

Together with the dev results (+1 to +6 there, also within noise): **temporal prompting has no measurable
effect on accuracy in either direction.**

## Results (dev set, data/sampled100)

All with `prompts/describe_speaker_and_surroundings.txt` and the original decide prompt. Baseline:
`results/sampled100/describe_speaker_and_surroundings_2.jsonl`. Each m was run twice: once on the 67 clips that
get split (`min=2`, 154 questions) and once on all 100 clips (238 questions; clips under 2 s get the
baseline's exact request).

| Run | File (`results/sampled100/`) | Split clips (154) | Unsplit clips (84) | All 238 | vs baseline: only baseline / only this right (p) |
|---|---|---|---|---|---|
| Baseline | | 107 | 57 | **164 (0.689)** | |
| Temporal m = 2 | `describe_speaker_and_surroundings_m2` | 108 | – | – | 13 / 14 on 154 (1.0) |
| Temporal m = 2 | `describe_speaker_and_surroundings_m2_2` | 110 | 60 | **170 (0.714)** | 12 / 18 on 238 (0.36) |
| Temporal m = 3 | `describe_speaker_and_surroundings_m3_5` | 106 | – | – | 15 / 14 on 154 (1.0) |
| Temporal m = 3 | `describe_speaker_and_surroundings_m3_6` | 109 | 56 | **165 (0.693)** | 15 / 16 on 238 (1.0) |

By clip length (all-clip runs): clips with 3 segments (>= 3 s, 63 questions) get 48 baseline, 47 at m = 2,
47 at m = 3; clips with 2 segments (2-3 s, 91 questions) 59, 63 and 62.

**Repeat runs vary by about 3 questions, more than the methods differ.** `m3_5` and `m3_6` have identical
descriptions for all 154 split-clip questions but score 106 and 109 (9 answers differ), because decompose
(and decide) give different outputs on a rerun. On the unsplit clips, where temporal sends the baseline's
request (82 of 84 descriptions identical), scores range from 56 to 60 against the baseline's 57. Averaged over
the two runs on the 154 split-clip questions: m = 2 **109**, m = 3 **107.5**, baseline 107. So m = 2's 170/238
is within run-to-run variation; report it with the repeat runs, not alone.

**Temporal prompting does not measurably change accuracy** at m = 2 or m = 3. Likely reasons:

- Only 5 of the 154 facts are about change or time ("frequently gestures"); most ask about a single cue.
- Clips are 2-4 s long: in 19 of 67 clips the two halves' face/body descriptions are identical, and 45% of
  face/body sentences are "Throughout the clip".
- Decide errors dominate: 33 questions are wrong with both descriptions. (A better decide prompt,
  `d4_both_orders`, takes the baseline to 113/154.)
- Short segments hear speech worse. At m = 2, 52 of 67 clips keep at least 80% of the baseline's words in the
  combined quote (50 at m = 3); on the other clips temporal and the baseline still tie (30 vs 30 at m = 2).

Run-to-run noise: for the 39 clips of 2-3 s, m = 3 makes the same two segments as m = 2, and their
descriptions are identical in both runs; decompose still gave different assertions for 54 of their 91
questions and 4 answers changed. Differences of 1-2 questions are within that noise.

The baseline and temporal m = 2 get different questions right (either one right: 121 of 154), so temporal adds
information on some questions and loses some on others. Adding temporal's change lines to the baseline's
description (instead of replacing it) might use that, but would then be "baseline + temporal", not temporal
prompting on its own: possible future work.

### Test runs (20 questions on clips >= 3 s, m = 3)

Used to develop the method; each was made with a different version of the code or block, so they are not
comparable runs of one method. Baseline on these 20 questions: 16.

| File | Setup | Correct | What it showed |
|---|---|---|---|
| `_m3` | first block, segments joined under headings | 16 | later segments copied earlier quotes and descriptions |
| `_m3_2` | block: "describe only this part, don't copy" | 16 | copying mostly stopped; decompose dropped the time headings |
| `_m3_3` | + new join (`join.py`), earlier Speech not passed forward | 17 | times reach the assertions; later segments invented speech |
| `_m3_4` | new join, earlier Speech passed forward (final setup) | 15 | speech as in `_m3_2`, times as in `_m3_3`; video_14's misheard speech cost 2 |

## Files

- `temporal.py`: segment planning, the segment frame reader, segment prompts, stage 1 for all clips.
- `join.py`: combining a clip's segment descriptions into the text that goes to decompose (plain text).
- `run_temporal.py`: the interactive runner (same workflow as `run_baseline.py`).
- `start.sh`: starts the runner in tmux.
- `compare.py`: accuracy and McNemar test against a reference run.
- `prompts/earlier_segments.txt`: the block that passes earlier descriptions forward.
- `results/`: this method's results.
