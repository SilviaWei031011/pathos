**tab:track1.** Emotion Dynamics: human vs. LLM on the seven article-level metrics. Skeleton-Only condition; each LLM article is paired with the human article it was written from (n = 90 pairs per LLM). d = Cohen's d (LLM minus human, pooled SD); d_z = mean paired difference over the SD of the differences, with its 95% percentile bootstrap interval (10,000 resamples of reference articles); q = Benjamini–Hochberg-adjusted p of the paired t test within the 42-test family; * q < 0.05. Peak position is the argmax segment index divided by K = 8. Negative values mean the LLM scores lower than human: fewer dominant-emotion categories, smaller variability, or an earlier peak.

| Metric | LLM | LLM mean | Human mean | d | d_z | 95% CI of d_z | q | Sig. |
|---|---|---|---|---|---|---|---|---|
| Dominant-emotion entropy | GPT-5.4 | 0.447 | 0.866 | -0.76 | -0.82 | [-1.06, -0.62] | < 0.001 | * |
|  | Opus 4.7 | 0.574 |  | -0.52 | -0.54 | [-0.76, -0.34] | < 0.001 | * |
|  | Sonnet 4.6 | 0.672 |  | -0.33 | -0.36 | [-0.60, -0.15] | 0.004 | * |
|  | Gemini 3.1 Pro | 0.760 |  | -0.19 | -0.21 | [-0.42, -0.00] | 0.084 |  |
|  | DeepSeek-V3.2 | 0.826 |  | -0.07 | -0.07 | [-0.27, +0.14] | 0.565 |  |
|  | Qwen3-Max | 0.828 |  | -0.07 | -0.07 | [-0.27, +0.15] | 0.565 |  |
| Variability, valence | GPT-5.4 | 0.066 | 0.098 | -0.95 | -0.92 | [-1.19, -0.71] | < 0.001 | * |
|  | Opus 4.7 | 0.079 |  | -0.51 | -0.53 | [-0.74, -0.34] | < 0.001 | * |
|  | Sonnet 4.6 | 0.076 |  | -0.64 | -0.66 | [-0.88, -0.47] | < 0.001 | * |
|  | Gemini 3.1 Pro | 0.094 |  | -0.09 | -0.10 | [-0.30, +0.11] | 0.428 |  |
|  | DeepSeek-V3.2 | 0.086 |  | -0.32 | -0.30 | [-0.52, -0.09] | 0.015 | * |
|  | Qwen3-Max | 0.085 |  | -0.35 | -0.31 | [-0.51, -0.12] | 0.011 | * |
| Variability, arousal | GPT-5.4 | 0.060 | 0.080 | -0.90 | -0.77 | [-1.01, -0.57] | < 0.001 | * |
|  | Opus 4.7 | 0.073 |  | -0.32 | -0.28 | [-0.48, -0.07] | 0.021 | * |
|  | Sonnet 4.6 | 0.073 |  | -0.31 | -0.26 | [-0.47, -0.05] | 0.029 | * |
|  | Gemini 3.1 Pro | 0.077 |  | -0.14 | -0.12 | [-0.34, +0.09] | 0.293 |  |
|  | DeepSeek-V3.2 | 0.073 |  | -0.32 | -0.28 | [-0.50, -0.07] | 0.020 | * |
|  | Qwen3-Max | 0.072 |  | -0.32 | -0.28 | [-0.49, -0.07] | 0.021 | * |
| Variability, dominance | GPT-5.4 | 0.071 | 0.092 | -0.69 | -0.78 | [-1.05, -0.55] | < 0.001 | * |
|  | Opus 4.7 | 0.085 |  | -0.22 | -0.24 | [-0.46, -0.03] | 0.046 | * |
|  | Sonnet 4.6 | 0.086 |  | -0.17 | -0.18 | [-0.40, +0.02] | 0.123 |  |
|  | Gemini 3.1 Pro | 0.108 |  | +0.43 | +0.50 | [+0.31, +0.71] | < 0.001 | * |
|  | DeepSeek-V3.2 | 0.095 |  | +0.08 | +0.09 | [-0.11, +0.30] | 0.445 |  |
|  | Qwen3-Max | 0.092 |  | -0.00 | -0.00 | [-0.21, +0.21] | 0.990 |  |
| Peak position, valence | GPT-5.4 | 0.568 | 0.617 | -0.18 | -0.14 | [-0.36, +0.07] | 0.241 |  |
|  | Opus 4.7 | 0.564 |  | -0.19 | -0.16 | [-0.36, +0.05] | 0.186 |  |
|  | Sonnet 4.6 | 0.540 |  | -0.27 | -0.23 | [-0.44, -0.03] | 0.049 | * |
|  | Gemini 3.1 Pro | 0.578 |  | -0.15 | -0.13 | [-0.34, +0.08] | 0.282 |  |
|  | DeepSeek-V3.2 | 0.593 |  | -0.09 | -0.08 | [-0.29, +0.13] | 0.510 |  |
|  | Qwen3-Max | 0.597 |  | -0.07 | -0.05 | [-0.26, +0.15] | 0.624 |  |
| Peak position, arousal | GPT-5.4 | 0.339 | 0.468 | -0.44 | -0.34 | [-0.57, -0.14] | 0.005 | * |
|  | Opus 4.7 | 0.365 |  | -0.34 | -0.28 | [-0.51, -0.08] | 0.020 | * |
|  | Sonnet 4.6 | 0.301 |  | -0.57 | -0.45 | [-0.66, -0.25] | < 0.001 | * |
|  | Gemini 3.1 Pro | 0.368 |  | -0.33 | -0.29 | [-0.49, -0.08] | 0.019 | * |
|  | DeepSeek-V3.2 | 0.392 |  | -0.25 | -0.20 | [-0.42, +0.00] | 0.088 |  |
|  | Qwen3-Max | 0.408 |  | -0.19 | -0.15 | [-0.36, +0.06] | 0.215 |  |
| Peak position, dominance | GPT-5.4 | 0.472 | 0.585 | -0.38 | -0.30 | [-0.52, -0.10] | 0.015 | * |
|  | Opus 4.7 | 0.494 |  | -0.33 | -0.24 | [-0.45, -0.05] | 0.040 | * |
|  | Sonnet 4.6 | 0.458 |  | -0.46 | -0.35 | [-0.58, -0.15] | 0.004 | * |
|  | Gemini 3.1 Pro | 0.521 |  | -0.23 | -0.18 | [-0.38, +0.03] | 0.131 |  |
|  | DeepSeek-V3.2 | 0.451 |  | -0.49 | -0.38 | [-0.59, -0.18] | 0.002 | * |
|  | Qwen3-Max | 0.489 |  | -0.34 | -0.26 | [-0.48, -0.06] | 0.029 | * |
