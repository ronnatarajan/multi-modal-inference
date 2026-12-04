# Audio gain results for test100

All scores use the same 232 questions. Strict scores include the targeted
decomposition retries and the four clip/run pairs regenerated with a 1.15
repetition penalty. The manual column additionally credits the adjudication below.

| Audio gain | Description and decision prompts | Original correct | Strict accuracy after recovery | Accuracy with manual adjudication |
| --- | --- | ---: | ---: | ---: |
| −6 dB | Surroundings + decide.txt | 153 | 164/232 (70.7%) | 164/232 (70.7%) |
| +12 dB | Surroundings + decide.txt | 147 | 164/232 (70.7%) | 165/232 (71.1%) |
| −6 dB | v3 + d4_both_orders.txt | 174 | 178/232 (76.7%) | 178/232 (76.7%) |
| +12 dB | v3 + d4_both_orders.txt | 168 | 172/232 (74.1%) | 172/232 (74.1%) |

## Manual adjudication

In the +12 dB surroundings run, the strict parser returned no prediction for
`video_392_1` because the answer began with “Neither A nor B.” The same answer
explicitly chose B when forced, saying “B (disgust) is slightly more plausible.”
The manual prediction is **B**, which matches the dataset answer. This adds one
correct answer to the manually adjudicated score. Original predictions are
preserved. No decomposition failures remain after recovery.

The re-encoded 0 dB control was outside these runs.
