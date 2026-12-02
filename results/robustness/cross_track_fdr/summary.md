# Cross-track correlations per source

Spearman correlations between the seven emotion-dynamics metrics and the four distance dimensions over the 90 articles of a source (Skeleton-Only for the LLMs), 28 per source.

| Source | p < 0.05 | q < 0.05 within the source | q < 0.05 over all 196 | Largest abs. rho | Mean abs. rho |
|---|---:|---:|---:|---:|---:|
| Human | 3 | 0 | 0 | 0.29 | 0.11 |
| GPT-5.4 | 8 | 3 | 2 | 0.38 | 0.16 |
| Opus 4.7 | 7 | 3 | 2 | 0.32 | 0.15 |
| Sonnet 4.6 | 7 | 2 | 2 | 0.39 | 0.15 |
| Gemini 3.1 Pro | 4 | 0 | 1 | 0.32 | 0.10 |
| DeepSeek-V3.2 | 4 | 1 | 1 | 0.35 | 0.11 |
| Qwen3-Max | 8 | 6 | 6 | 0.39 | 0.16 |

## Correlations with q < 0.05 within the source

| Source | Emotion-dynamics metric | Distance dimension | rho | p | q within the source | q over all 196 |
|---|---|---|---:|---:|---:|---:|
| GPT-5.4 | peak_position_A | D3_temporal | 0.29 | 0.0053 | 0.05 | 0.063 |
| GPT-5.4 | emotional_entropy | D2_abstraction | -0.37 | 0.0003 | 0.0042 | 0.013 |
| GPT-5.4 | emotional_entropy | D3_temporal | -0.38 | 0.00021 | 0.0042 | 0.013 |
| Opus 4.7 | peak_position_D | D2_abstraction | -0.32 | 0.0019 | 0.041 | 0.034 |
| Opus 4.7 | emotional_entropy | D2_abstraction | -0.30 | 0.0044 | 0.041 | 0.058 |
| Opus 4.7 | emotional_entropy | D3_temporal | -0.31 | 0.0034 | 0.041 | 0.048 |
| Sonnet 4.6 | peak_position_D | D2_abstraction | -0.31 | 0.0035 | 0.048 | 0.048 |
| Sonnet 4.6 | emotional_entropy | D3_temporal | -0.39 | 0.00017 | 0.0049 | 0.013 |
| DeepSeek-V3.2 | peak_position_V | D2_abstraction | -0.35 | 0.00065 | 0.018 | 0.018 |
| Qwen3-Max | peak_position_V | D2_abstraction | -0.32 | 0.0018 | 0.01 | 0.034 |
| Qwen3-Max | peak_position_A | D3_temporal | 0.32 | 0.0024 | 0.011 | 0.038 |
| Qwen3-Max | variability_D | D3_temporal | -0.32 | 0.0018 | 0.01 | 0.034 |
| Qwen3-Max | emotional_entropy | D1_positioning | -0.37 | 0.00032 | 0.0045 | 0.013 |
| Qwen3-Max | emotional_entropy | D2_abstraction | -0.39 | 0.00017 | 0.0045 | 0.013 |
| Qwen3-Max | emotional_entropy | D3_temporal | -0.36 | 0.00049 | 0.0045 | 0.016 |
