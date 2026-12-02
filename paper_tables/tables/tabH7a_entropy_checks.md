**tab:entropychecks.** Checks on dominant-emotion entropy under Skeleton-Only. Cells give the mean over the 90 articles of a source; * marks an LLM that differs from the human articles in the paired t test on per-reference differences (q < 0.05, Benjamini–Hochberg over the six LLMs of a measure). In the three rows with ties, a segment whose two highest category scores differ by less than the threshold takes the most frequent dominant category of the article, so that a label resting on a small margin cannot add a category.

| Measure | Human | GPT-5.4 | Opus 4.7 | Sonnet 4.6 | Gemini 3.1 Pro | DeepSeek-V3.2 | Qwen3-Max |
|---|---|---|---|---|---|---|---|
| Dominant-emotion entropy (bits) | 0.866 | 0.447* | 0.574* | 0.672* | 0.760 | 0.826 | 0.828 |
| Entropy, ties within 0.02 | 0.796 | 0.403* | 0.564* | 0.623* | 0.725 | 0.781 | 0.788 |
| Entropy, ties within 0.05 | 0.723 | 0.346* | 0.512* | 0.548* | 0.610* | 0.643 | 0.694 |
| Entropy, ties within 0.10 | 0.614 | 0.260* | 0.387* | 0.470* | 0.520 | 0.503 | 0.557 |
| Distinct dominant categories | 2.36 | 1.63* | 1.84* | 2.00* | 2.14* | 2.26 | 2.29 |
| Distinct non-neutral categories | 1.40 | 0.68* | 0.89* | 1.03* | 1.21 | 1.33 | 1.34 |
| Neutral-dominant segments (of 8) | 4.98 | 5.77* | 5.49* | 5.36 | 4.83 | 4.57* | 4.59 |
| Entropy, non-neutral segments (bits) | 0.447 | 0.156* | 0.202* | 0.279* | 0.323 | 0.401 | 0.390 |
