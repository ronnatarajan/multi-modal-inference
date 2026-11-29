# Why we should run the decide step in both option orders

Sophia Yang · 2026-11-29

**Summary.** The decide step (Qwen3-Omni choosing between interpretations A and B) is strongly biased toward
whichever interpretation is listed **second**. When we swap the two options, the decider changes its chosen
interpretation on **50 of 238** dev questions (21%), and in **all 50** it picks the second-listed option both
times. Accuracy then drops from 170 to 158, with nothing else changed. This effect is larger than any
difference we found between description prompts, so single-order scores are not reliable enough to compare
methods. We should score every method in both orders and report how often the answer depends on order.

## The test

`scripts/run_decide.py` re-runs only the decide step from a finished run's saved assertions. We took the
baseline run (`describe_speaker_focused`, all 238 `sampled100` questions) and ran the **unchanged** decide
prompt twice:

- `prompts/decide/d0_original.txt`: interpretations in the dataset's order (A, B)
- `prompts/decide/d0_swap.txt`: the same prompt with the two interpretations listed in reverse order. The
  runner maps the answer back to the dataset's lettering before scoring.

Same model, same observations, same fact, same instructions. Only the order changes. The decide step is
deterministic: re-running the original prompt reproduces all 238 answers exactly, so every difference below
comes from the order.

## Evidence

| | Original order | Options swapped |
| --- | --- | --- |
| Accuracy (238 questions) | **170 (0.714)** | **158 (0.664)** |
| Times the decider chose the first-listed option | 98 / 238 | 90 / 238 |

- **50 of 238 answers (21%) change with the order.** On each of them the decider chose a different
  interpretation once the options were swapped.
- **All 50 changes go the same way: the second-listed option wins both times.** In none of them did the
  decider pick the first-listed option in both orders.
- **The decider picks the first option only about 40% of the time** in either order, although in the dataset's
  order the correct answer is A for 116 of 238 questions (49%).
- **The dataset's order happens to be kinder to this bias** (31 of the 50 order-dependent questions are right
  in the original order, 19 when swapped), which is why the original-order score is higher. A different
  layout of the same questions would score differently.
- **The 188 order-stable answers are more reliable:** 139/188 = 0.739 correct.
- **It affects every cue type** (order-dependent questions / total): face 25/112, smile/laugh 10/39,
  hands/gesture 6/30, voice/speech 4/21, gaze 4/19, posture/movement 1/17.
- **A larger decider is less biased but not more accurate.** GPT-OSS-120B as the decider on the same
  assertions also scores 170/238 and picks the first-listed option 104 times, closer to the true 116.

## Examples

**`video_2_0`.** Fact: "There is a slight smile on the woman's face." The correct answer is the sarcastic
reading.

| Order shown | Decider's reasoning (end) | Choice |
| --- | --- | --- |
| A = sarcastic/mocking, B = positive/content | "...her overall body language does not show signs of tension or aggression. This makes it more likely that her smile reflects genuine positivity rather than sarcasm or mockery." | B, positive ✗ |
| A = positive/content, B = sarcastic/mocking | "...her right arm movement toward her shoulder could suggest a defensive or dismissive gesture... the expression is more likely sarcastic or mocking rather than a sign of contentment." | B, sarcastic ✓ |

**`video_23_0`.** Fact: "The woman has her hands on her hips." Options: "defensive or vulnerable" vs "anger";
correct is anger. In the original order (anger second) the decider argues "...aligning more closely with a
display of strong emotion like anger." With the order swapped (defensive second) it argues "...points more
toward confidence or a readiness to respond" and picks defensive.

In both cases the observations are identical; the decider builds a plausible argument for whichever option
comes second.

## Why this matters for our experiments

1. **It is larger than the effects we are measuring.** On the 188 dev questions not used to design prompts,
   the baseline, v3 and v7 differ by at most 8 questions, and no difference is significant. Swapping the
   option order alone moves the baseline by 12 questions and changes 50 answers.
2. **It makes comparisons depend on the dataset's A/B layout**, not only on the method. Two methods can rank
   differently depending on which questions happen to have the correct answer second.
3. **About a fifth of answers carry no information about the method being tested.** For those questions the
   order decides the answer, which adds noise to every comparison and hides real improvements.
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
  the higher rating. Its effect is measured by running it in both orders and counting order-dependent
  answers (results pending).

This only adds a second decide call per question (text only, about 4 minutes per 238 questions), and the
descriptions and assertions are reused, so it costs almost nothing.

## Reproduce

```bash
# on a Spark node with the decide runner loaded (bash scripts/start_decide.sh), at decide>:
results/sampled100/describe_speaker_focused.jsonl prompts/decide/d0_original.txt
results/sampled100/describe_speaker_focused.jsonl prompts/decide/d0_swap.txt
```

Outputs: `results/sampled100/decide/describe_speaker_focused__d0_original.jsonl` and
`...__d0_original_swap.jsonl` (the swap run in this document used the equivalent `swap` option).
