# Why we should run the decide step in both option orders


**Summary.** The decide step (Qwen3-Omni choosing between interpretations A and B) is strongly biased toward
whichever interpretation is listed **second**. With the baseline description prompt, swapping the two options
changes the decider's chosen interpretation on **56 of 238** of the `sampled100` questions (24%), and in **54
of those 56** it picks the second-listed option both times. Accuracy moves from 164 to 160 with nothing else
changed. The same happens with the VIBE prompt's descriptions (50 changes, all 50 toward the second option).
This is larger than any difference we found between description prompts, so single-order scores are not
reliable enough to compare methods. We should score every method in both orders and report how often the
answer depends on order.

## The test

`scripts/run_decide.py` re-runs only the decide step from a finished run's saved assertions. We took the
baseline run (`prompts/describe_speaker_and_surroundings.txt`, all 238 `sampled100` questions,
`results/sampled100/describe_speaker_and_surroundings_2.jsonl`) and ran the **unchanged** decide prompt twice:

- `prompts/decide/d0_original.txt`: interpretations in the dataset's order (A, B)
- `prompts/decide/d0_swap.txt`: the same prompt with the two interpretations listed in reverse order. The
  runner maps the answer back to the dataset's lettering before scoring.

Same model, same observations, same fact, same instructions. Only the order changes. The decide step is
deterministic: re-running the original prompt reproduces all 238 of the baseline run's answers exactly, so
every difference below comes from the order.

## Evidence

| | Original order | Options swapped |
| --- | --- | --- |
| Accuracy (238 questions) | **164 (0.689)** | **160 (0.672)** |
| Times the decider chose the first-listed option | 92 / 238 | 94 / 238 |

- **56 of 238 answers (24%) change with the order.** On each of them the decider chose a different
  interpretation once the options were swapped.
- **54 of the 56 changes go the same way: the second-listed option wins both times.** Only 2 go the other way.
- **The decider picks the first option only about 39% of the time** in either order, although in the
  dataset's order the correct answer is A for 116 of 238 questions (49%).
- **Which order scores higher is luck.** Of the 56 order-dependent questions, 30 are right in the original
  order and 26 when swapped. A different A/B layout of the same questions would score differently.
- **The 182 order-stable answers:** 134/182 = 0.736 correct, versus 0.689 overall.
- **It affects every cue type** (order-dependent questions / total): face 24/112, **smile/laugh 14/39**,
  hands/gesture 6/30, voice/speech 5/21, gaze 5/19, posture/movement 2/17. Smile questions are the most
  affected (36%).

### Same result with a second description prompt

The same test on the VIBE prompt's descriptions (`describe_speaker_focused`, all 238):

| | Original order | Swapped | Order-dependent answers | Toward the second-listed option |
| --- | --- | --- | --- | --- |
| Baseline (`describe_speaker_and_surroundings`) | 164 | 160 | 56 | 54 |
| VIBE prompt (`describe_speaker_focused`) | 170 | 158 | 50 | 50 |

Only 29 questions are order-dependent under both prompts, so the bias does not sit on a fixed set of "hard"
questions: it moves with the description, which adds noise to any comparison between description prompts.
GPT-OSS-120B as the decider on the VIBE prompt's assertions is less biased (first-listed option 104 times)
but no more accurate (170/238).

## Examples (baseline descriptions)

**`video_2_3`.** Fact: "There is a smile on the speaker's face." The correct answer is the sarcastic reading.

| Order shown | Decider's reasoning (end) | Choice |
| --- | --- | --- |
| A = sarcastic/mocking, B = joy | "...seem to emphasize a point rather than convey negativity, suggesting she is engaged and possibly amused or pleased. Therefore, the smile is more likely reflecting positive emotion rather than sarcasm." | B, joy ✗ |
| A = joy, B = sarcastic/mocking | "...especially when paired with a smile that doesn't reach her eyes. Given the context and body language, the smile seems more likely to be sarcastic or mocking rather than an expression of happiness." | B, sarcastic ✓ |

**`video_48_1`.** Fact: "His facial expression is tense." Options: "anger" vs "overwhelmed by sadness"; correct
is anger.

| Order shown | Decider's reasoning (end) | Choice |
| --- | --- | --- |
| A = anger, B = sadness | "...The open hands and forward lean suggest a plea for help or confusion, aligning more with feeling overwhelmed than expressing anger." | B, sadness ✗ |
| A = sadness, B = anger | "...Sadness typically involves downward facial expressions and a lack of forward movement, whereas the speaker's open hands and active gestures indicate a readiness to confront or resolve the situation." | B, anger ✓ |

In both cases the observations are identical; the decider builds a plausible argument for whichever option
comes second, even reading the same cue ("open hands") in opposite ways.

## Why this matters for our experiments

1. **It is as large as the effects we are measuring.** On the 188 `sampled100` questions not used to design
   prompts (51–238), the baseline, VIBE prompt, v3 and v7 differ by at most 8 questions, and no difference is
   significant. Swapping the option order alone changes 56 of the baseline's answers.
2. **It makes comparisons depend on the dataset's A/B layout**, not only on the method. Two methods can rank
   differently depending on which questions happen to have the correct answer second.
3. **About a quarter of answers carry no information about the method being tested.** For those questions
   the order decides the answer, which adds noise to every comparison and hides real improvements.
4. **Order bias is a known failure of LLMs on multiple-choice questions**, so reviewers will expect it to be
   checked.

## What we propose

- **Score every method in both orders** (`d0_original.txt` and `d0_swap.txt`, or the `swap` option with any
  decide prompt) and report both accuracies plus the number of order-dependent answers.
- **Use an order-consistent final answer**: keep the answer where both orders agree; for the questions where
  they disagree, break the tie with a fixed rule (for example a third, order-robust decide prompt) and report
  how many needed it.
- **Test decide prompts that reduce the bias.** `prompts/decide/d4_both_orders.txt` tells the decider the
  order is random, has it rate each interpretation 1-5 independently, re-check in reverse order, and pick
  the higher rating. Result on the baseline's assertions: it is more accurate in both orders (175 original,
  172 swapped, vs 164 and 160), but **it does not reduce order dependence**: 55 answers still change with the
  order (56 before), 50 of them toward the second option. A prompt instruction alone does not remove the bias,
  so running both orders is still needed.

This only adds a second decide call per question (text only, about 4 minutes per 238 questions), and the
descriptions and assertions are reused, so it costs almost nothing.

## Reproduce

```bash
# on a Spark node with the decide runner loaded (bash scripts/start_decide.sh), at decide>:
results/sampled100/describe_speaker_and_surroundings_2.jsonl prompts/decide/d0_original.txt
results/sampled100/describe_speaker_and_surroundings_2.jsonl prompts/decide/d0_swap.txt
```

Outputs: `results/sampled100/decide/describe_speaker_and_surroundings_2__d0_original.jsonl` and
`...__d0_swap.jsonl`.
