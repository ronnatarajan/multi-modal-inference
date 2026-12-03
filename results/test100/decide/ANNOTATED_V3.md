# Annotated v3 decision results

Qwen3-Omni answered the same 232 questions across 100 test100 clips in each run. The supported-only inputs omit claims marked contradicted. The labeled inputs retain all claims with their human labels.

| Claims | Decision prompt | Correct | Accuracy | Unparseable |
| --- | --- | ---: | ---: | ---: |
| Supported only | decide.txt | 170/232 | 73.3% | 0 |
| Supported only | d4_both_orders.txt | 177/232 | 76.3% | 0 |
| All claims, labeled | decide.txt | 169/232 | 72.8% | 1 |
| All claims, labeled | d4_both_orders.txt | 174/232 | 75.0% | 0 |

The original test100 baseline scored 170/232 (73.3%). The original v3 run before applying annotations scored 173/232 (74.6%).
