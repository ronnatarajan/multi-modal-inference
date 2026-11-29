# How the decide step goes wrong: examples behind each decide prompt

Examples are from the baseline run (`prompts/describe_speaker_and_surroundings.txt`, all 238 `sampled100`
questions) with the original decide prompt (`prompts/decide.txt`), unless marked otherwise.
"Baseline reasoning" is the decider's own text before its answer.

## 1. Position bias → `d0_swap.txt` (measure it), `d4_both_orders.txt` (try to reduce it)

The decider favors whichever option is listed second (`results/ORDER_BIAS.md`).

**How we found it.** `d0_swap.txt` is the original decide prompt with the two interpretations listed in
reverse order; nothing else changes. Running both on the baseline's assertions:

| Original decide prompt | Accuracy | Chooses the first-listed option |
| --- | --- | --- |
| Dataset order (`d0_original.txt`) | 164/238 (0.689) | 92 times (the correct answer is first 116 times) |
| Options swapped (`d0_swap.txt`) | 160/238 (0.672) | 94 times |

56 of 238 answers change with the order, 54 of them toward the second-listed option. On those questions the
order decides the answer, not the evidence.

**Why `d4_both_orders.txt`.** The original prompt asks for one comparison ("which interpretation is
better"), so the second option is read last and argued for. `d4_both_orders` instead tells the decider the
order is random, has it rate each interpretation 1-5 on its own, re-check the ratings reading B first, and
pick the higher rating. The aim was to make the answer independent of the order.

**What happened.** To test that aim, `d4_both_orders` was also run with the options swapped (the runner's
`swap` option, the same as listing B first):

| Decide prompt | Dataset order | Options swapped | Order-dependent answers |
| --- | --- | --- | --- |
| Original (`d0_original` / `d0_swap`) | 164 | 160 | 56 (54 toward the second option) |
| `d4_both_orders` | **175** | **172** | 55 (50 toward the second option) |

`d4_both_orders` is more accurate in both orders (+11 and +12) but did **not** reduce the order dependence.
Its gain comes from rating each option separately, which seems to give better judgments, not from removing
the bias. In normal use it is a single prompt and a single run; the swapped run was only to test whether it
removed the bias.

Examples of the bias with the original decide prompt:

**`video_2_3`.** Fact: "There is a smile on the speaker's face." Correct: sarcastic or mocking.
- Sarcastic listed first → chose joy: "...seem to emphasize a point rather than convey negativity, suggesting
  she is engaged and possibly amused or pleased."
- Sarcastic listed second → chose sarcastic: "...especially when paired with a smile that doesn't reach her
  eyes... more likely to be sarcastic or mocking."

**`video_48_1`.** Fact: "His facial expression is tense." Correct: anger (vs "overwhelmed by sadness").
- Anger first → chose sadness: "The open hands and forward lean suggest a plea for help or confusion."
- Anger second → chose anger: "...open hands and active gestures indicate a readiness to confront."

**`video_23_0`.** Fact: "The woman has her hands on her hips." Correct: anger (vs "defensive or vulnerable").
- Original order (anger second) → anger. Swapped (defensive second) → "a moment of sudden insight, making
  defensiveness or vulnerability more likely than anger."

## 2. "Does / does not" pairs → `d2_negation.txt`

Half the questions (118/238) pair "X indicates Y" with "X does not indicate Y". The decider argues that the
cue *could* mean Y but is "equally consistent" with something else, and then picks the wrong side of the
negation. `d2_negation` fixed 7 net on these pairs (80 → 87) and changed nothing elsewhere (84 → 84).

**`video_87_0`.** Fact: "The man is making strong gestures with his hands."
Correct: "His gestures suggest that he is upset or frustrated." Chose: "...do **not** suggest..."
> "...suggest heightened emotional arousal. While these cues could indicate frustration, they are equally
> consistent with passionate or emphatic communication..."

**`video_150_1`.** Fact: "There is a slight smile on the speaker's face."
Correct: "The slight smile does **not** indicate a relaxed and content expression." Chose: "...indicates a
relaxed and content expression."
> "...the tension in the facial muscles may indicate something other than simple relaxation or contentment.
> Given the context of the statement, the smile might be more strategic..."

The reasoning argues for the correct answer, then the answer picks the opposite option.

**`video_157_4`.** Fact: "She is smiling and maintaining a relaxed posture."
Correct: "...do **not** indicate that she is experiencing joy." Chose: "...indicates that she is experiencing
joy."
> "...While the slight furrow in her forehead could indicate mild concern, the overall body language...
> aligns more closely with comfort..."

## 3. Smiles taken at face value → `d2_negation.txt` (second rule), `d3_fewshot.txt` (example 1)

The decider treats a smile as happiness and explains away the other cues. In 8 baseline errors it chose a
positive reading of a smile when the correct answer was negative.

**`video_2_0`.** Fact: "There is a slight smile on the woman's face." Correct: sarcastic or mocking.
Chose: "positive and content."
> "...suggests a mix of amusement and emphasis rather than anger or disgust... she is explaining or clarifying
> something in a lighthearted way, not expressing sarcasm or mockery."

**`video_6_0`.** Fact: "The woman appears to be smiling." Correct: "The smile may be a mask for her sadness."
Chose: "relaxed and happy."
> "...the overall context of a private, calm setting and the absence of tension in her facial muscles make it
> more likely that the [smile is genuine]..."

**`video_157_1`.** Fact: "There is a slight smile on the woman's face." Correct: "...do not suggest she is
feeling joy." Chose: joy.
> "...While the furrowed brow might indicate some thoughtfulness or concern, the smile and relaxed posture
> overall point toward a positive emotional state..."

## 4. Arguing from one cue or from textbook expectations → `d1_evidence.txt`

The decider picks a reading from one or two cues, or rules an emotion out because cues it expects from a
stereotype ("clenched fists", "furrowed brows") are not mentioned, although the description never said they
were absent.

**`video_48_4`.** Fact: "He appears to be speaking with intensity." Correct: anger. Chose: sadness.
> "...the open hand gestures and lack of aggressive cues (like clenched fists or tense jaw) make anger less
> likely."

**`video_48_2`.** Fact: "His facial expression is tense." Correct: frustration or irritation. Chose: anxious
or sad.
> "...classic signs of anxiety or being overwhelmed, rather than frustration, which often includes furrowed
> brows and a tighter jaw."

**`video_26_1`.** Fact: "The speaker frequently uses hand gestures." Correct: "The hand gestures emphasize
their points." Chose: "...reflect the speaker's enthusiasm and engagement."
> "...dynamic movements like extending and raising the arm, suggest active engagement rather than just
> emphasizing points."

`d1_evidence` got these three right by listing the supporting observations for each side first, but it
changed 51 answers overall (26 lost, 25 gained) and shifted the position bias toward the first option.

## 5. Is it the decider's reasoning ability? → GPT-OSS-120B as decider

On the VIBE prompt's assertions, GPT-OSS-120B as decider scored 170/238, the same as Qwen3-Omni, disagreeing
on 38 questions (19 each way). A stronger reasoner changes which questions are right, not how many, so the
limit is mostly the information in the assertions, not reasoning capacity. (Not yet run on the baseline's
assertions.)

## Patterns to target in new decide prompts

- **Arguing correctly, then picking the wrong letter** (`video_150_1`). Have the decider state its conclusion
  in words ("the smile does not show contentment") before naming a letter, and check the letter matches.
- **"Lack of X" reasoning** (`video_48_4`, `video_48_2`). The decider treats cues that are not mentioned as
  absent ("no clenched fists, so not anger"). A rule such as "Do not rule out an interpretation because a cue
  is not mentioned in the observations" targets this directly.
- **"Equally consistent with..." hedging** (`video_87_0`, `video_157_4`). The decider calls both readings
  possible and then falls back to the literal or positive one.

## Results by decide prompt (baseline assertions, all 238)

| Decide prompt | Accuracy | vs original: only original right / only this right |
| --- | --- | --- |
| `d0_original` | 164 (0.689) | — |
| `d0_swap` | 160 (0.672) | 56 answers change with the order |
| `d1_evidence` | 163 (0.685) | 26 / 25 |
| `d2_negation` | **171 (0.718)** | 13 / 20 |
| `d3_fewshot` | 165 (0.693) | 17 / 18 |
| `d4_both_orders` | **175 (0.735)** | 9 / 20 (p = 0.06) |
| `d4_both_orders`, options swapped | 172 (0.723) | |

Where each prompt's changes land (baseline assertions):

| Decide prompt | "Does / does not" pairs (118) | Other questions (120) | Smile facts (40) | Chooses first-listed option (correct: 116) |
| --- | --- | --- | --- | --- |
| `d0_original` | 80 | 84 | 20 | 92 |
| `d1_evidence` | 77 | **86** | 19 | 123 |
| `d2_negation` | **87** | 84 | 20 | 109 |
| `d3_fewshot` | 83 | 82 | 22 | 101 |
| `d4_both_orders` | 85 | **90** | **26** | 97 |

`d2_negation` gains only where it was aimed (negation pairs, +7) and changes nothing elsewhere. `d3_fewshot`
gains a little on negation pairs (+3) and smiles (+2), which its examples cover, and loses 2 elsewhere.
`d1_evidence` overshoots the position bias (chooses the first option 123 times). `d4_both_orders` gains in
every group (+5 negation pairs, +6 other, +6 smiles) and is the best decide prompt (175, p = 0.06 vs the
original). It scores 172 with the options swapped, so the gain holds in both orders, but it does **not** reduce
the order dependence: 55 answers still change with the order (56 for the original), 50 toward the second
option. Its gain comes from better judgments, not from removing the position bias.
