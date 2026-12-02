# Paired Human-vs-LLM tests with one article of each same-event pair removed

Skeleton-Only. Each row removes the named reference articles and the LLM articles written from them. Significance is q < 0.05 after Benjamini-Hochberg correction within the family; d is Cohen's d.

| Removed | n | Significant emotion-dynamics contrasts (of 42) | Cells crossing q = 0.05 | Sign changes | Max abs. change of d, emotion | Max abs. change of d, distance | Significant distance tests, by model (of 24) | by rater (of 12) | Distance tests changing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| none | 90 | 26 | 0 | 0 | 0.000 | 0.000 | 24 | 12 | 0 |
| DAA_003, HEA_010 | 88 | 23 | 3 | 0 | 0.035 | 0.014 | 24 | 12 | 0 |
| DAA_002, HEA_010 | 88 | 26 | 0 | 0 | 0.045 | 0.049 | 24 | 12 | 0 |
| DAA_003, HEA_009 | 88 | 24 | 2 | 1 | 0.035 | 0.026 | 24 | 12 | 0 |
| DAA_002, HEA_009 | 88 | 25 | 1 | 1 | 0.038 | 0.027 | 24 | 12 | 0 |

## Cells that change
- DAA_003, HEA_010: opus47, variability_D crosses q = 0.05 (q 0.046 in the full corpus, 0.053 here).
- DAA_003, HEA_010: opus47, peak_position_D crosses q = 0.05 (q 0.040 in the full corpus, 0.052 here).
- DAA_003, HEA_010: sonnet46, peak_position_V crosses q = 0.05 (q 0.049 in the full corpus, 0.094 here).
- DAA_003, HEA_009: opus47, variability_D crosses q = 0.05 (q 0.046 in the full corpus, 0.069 here).
- DAA_003, HEA_009: sonnet46, peak_position_V crosses q = 0.05 (q 0.049 in the full corpus, 0.058 here).
- DAA_003, HEA_009: qwen3max, variability_D changes sign (d -0.001 in the full corpus, +0.016 here).
- DAA_002, HEA_009: opus47, variability_D crosses q = 0.05 (q 0.046 in the full corpus, 0.058 here).
- DAA_002, HEA_009: qwen3max, variability_D changes sign (d -0.001 in the full corpus, +0.015 here).
