# Contrasts with the reference article as the unit

Each contrast is computed on per-reference differences (n = 90). q values are Benjamini-Hochberg adjusted within the family and condition; a contrast is counted as significant at q < 0.05. d_z is the mean difference over the SD of the differences; d is Cohen's d with the pooled SD. The original test treats articles as independent (see the script docstring). Intervals in the CSV files are 95% percentile bootstrap intervals from 10,000 resamples of reference articles (seed 20261128).

## Emotion dynamics, human vs. LLM, skeleton_only

Significant contrasts of 42: paired t 26, Wilcoxon 24, original Welch t 13.

| Metric | Human mean | GPT-5.4 | Opus 4.7 | Sonnet 4.6 | Gemini 3.1 Pro | DeepSeek-V3.2 | Qwen3-Max | Significant (paired t / original) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| emotional_entropy | 0.866 | 0.447 (d -0.76, d_z -0.82, q 0.000*) | 0.574 (d -0.52, d_z -0.54, q 0.000*) | 0.672 (d -0.33, d_z -0.36, q 0.004*) | 0.760 (d -0.19, d_z -0.21, q 0.084) | 0.826 (d -0.07, d_z -0.07, q 0.565) | 0.828 (d -0.07, d_z -0.07, q 0.565) | 3 / 2 |
| variability_V | 0.098 | 0.066 (d -0.95, d_z -0.92, q 0.000*) | 0.079 (d -0.51, d_z -0.53, q 0.000*) | 0.076 (d -0.64, d_z -0.66, q 0.000*) | 0.094 (d -0.09, d_z -0.10, q 0.428) | 0.086 (d -0.32, d_z -0.30, q 0.015*) | 0.085 (d -0.35, d_z -0.31, q 0.011*) | 5 / 3 |
| variability_A | 0.080 | 0.060 (d -0.90, d_z -0.77, q 0.000*) | 0.073 (d -0.32, d_z -0.28, q 0.021*) | 0.073 (d -0.31, d_z -0.26, q 0.029*) | 0.077 (d -0.14, d_z -0.12, q 0.293) | 0.073 (d -0.32, d_z -0.28, q 0.020*) | 0.072 (d -0.32, d_z -0.28, q 0.021*) | 5 / 1 |
| variability_D | 0.092 | 0.071 (d -0.69, d_z -0.78, q 0.000*) | 0.085 (d -0.22, d_z -0.24, q 0.046*) | 0.086 (d -0.17, d_z -0.18, q 0.123) | 0.108 (d +0.43, d_z +0.50, q 0.000*) | 0.095 (d +0.08, d_z +0.09, q 0.445) | 0.092 (d -0.00, d_z -0.00, q 0.990) | 3 / 2 |
| peak_position_V | 0.617 | 0.568 (d -0.18, d_z -0.14, q 0.241) | 0.564 (d -0.19, d_z -0.16, q 0.186) | 0.540 (d -0.27, d_z -0.23, q 0.049*) | 0.578 (d -0.15, d_z -0.13, q 0.282) | 0.593 (d -0.09, d_z -0.08, q 0.510) | 0.597 (d -0.07, d_z -0.05, q 0.624) | 1 / 0 |
| peak_position_A | 0.468 | 0.339 (d -0.44, d_z -0.34, q 0.005*) | 0.365 (d -0.34, d_z -0.28, q 0.020*) | 0.301 (d -0.57, d_z -0.45, q 0.000*) | 0.368 (d -0.33, d_z -0.29, q 0.019*) | 0.392 (d -0.25, d_z -0.20, q 0.088) | 0.408 (d -0.19, d_z -0.15, q 0.215) | 4 / 2 |
| peak_position_D | 0.585 | 0.472 (d -0.38, d_z -0.30, q 0.015*) | 0.494 (d -0.33, d_z -0.24, q 0.040*) | 0.458 (d -0.46, d_z -0.35, q 0.004*) | 0.521 (d -0.23, d_z -0.18, q 0.131) | 0.451 (d -0.49, d_z -0.38, q 0.002*) | 0.489 (d -0.34, d_z -0.26, q 0.029*) | 5 / 3 |

Significant contrasts by LLM (paired t / original): GPT-5.4 6 / 6, Opus 4.7 6 / 2, Sonnet 4.6 6 / 3, Gemini 3.1 Pro 2 / 1, DeepSeek-V3.2 3 / 1, Qwen3-Max 3 / 0.

## Category means, human vs. LLM, skeleton_only

Significant contrasts of 42: paired t 30, Wilcoxon 29, original Welch t 2.

| Category | Human mean | GPT-5.4 | Opus 4.7 | Sonnet 4.6 | Gemini 3.1 Pro | DeepSeek-V3.2 | Qwen3-Max |
|---|---:|---:|---:|---:|---:|---:|---:|
| anger | 0.163 | 0.117 (q 0.000*) | 0.123 (q 0.000*) | 0.132 (q 0.000*) | 0.146 (q 0.016*) | 0.152 (q 0.107) | 0.155 (q 0.208) |
| disgust | 0.086 | 0.059 (q 0.000*) | 0.064 (q 0.000*) | 0.068 (q 0.000*) | 0.078 (q 0.032*) | 0.080 (q 0.129) | 0.078 (q 0.027*) |
| fear | 0.230 | 0.258 (q 0.002*) | 0.250 (q 0.011*) | 0.257 (q 0.001*) | 0.278 (q 0.000*) | 0.284 (q 0.000*) | 0.286 (q 0.000*) |
| joy | 0.110 | 0.063 (q 0.000*) | 0.073 (q 0.000*) | 0.074 (q 0.000*) | 0.085 (q 0.000*) | 0.098 (q 0.084) | 0.102 (q 0.227) |
| sadness | 0.213 | 0.210 (q 0.588) | 0.214 (q 0.814) | 0.233 (q 0.011*) | 0.232 (q 0.011*) | 0.243 (q 0.000*) | 0.240 (q 0.000*) |
| surprise | 0.142 | 0.135 (q 0.099) | 0.145 (q 0.543) | 0.151 (q 0.082) | 0.153 (q 0.016*) | 0.155 (q 0.006*) | 0.154 (q 0.011*) |
| neutral | 0.509 | 0.599 (q 0.000*) | 0.555 (q 0.000*) | 0.546 (q 0.006*) | 0.518 (q 0.480) | 0.479 (q 0.012*) | 0.496 (q 0.278) |

## Reader distance, human vs. LLM (six-LLM mean per reference), skeleton_only

| Rater | D1_positioning | D2_abstraction | D3_temporal | D4_framing | mean_of_dimensions |
|---|---:|---:|---:|---:|---:|
| gpt54 | +0.60 (d_z 0.96, q 3.2e-14*) | +0.53 (d_z 1.05, q 6.5e-16*) | +0.42 (d_z 1.00, q 5.4e-15*) | +1.16 (d_z 1.50, q 6.7e-24*) | -- |
| sonnet46 | +0.64 (d_z 1.41, q 1.7e-22*) | +0.75 (d_z 1.88, q 5.2e-30*) | +0.40 (d_z 1.12, q 2.5e-17*) | +0.97 (d_z 1.42, q 1.3e-22*) | -- |
| deepseek_v4_pro | +0.40 (d_z 0.87, q 1.6e-12*) | +0.58 (d_z 1.24, q 1.8e-19*) | +0.27 (d_z 0.73, q 7.2e-10*) | +0.79 (d_z 1.35, q 1.5e-21*) | -- |
| three_rater_mean | +0.55 (d_z 1.40, q 1.2e-22*) | +0.62 (d_z 1.68, q 2.1e-27*) | +0.36 (d_z 1.36, q 4.6e-22*) | +0.97 (d_z 1.66, q 3e-27*) | +0.63 (d_z 2.20, q 2.6e-35*) |

## Reader distance, human vs. each LLM (three-rater mean), skeleton_only

| LLM | D1_positioning | D2_abstraction | D3_temporal | D4_framing | mean_of_dimensions |
|---|---:|---:|---:|---:|---:|
| GPT-5.4 | +0.74 (d 1.02, d_z 1.52, q 1.7e-24*) | +0.81 (d 1.46, d_z 1.82, q 4.4e-29*) | +0.49 (d 1.28, d_z 1.50, q 3e-24*) | +1.16 (d 1.78, d_z 1.87, q 1.4e-29*) | +0.80 (d 1.80, d_z 2.38, q 7.3e-38*) |
| Opus 4.7 | +0.53 (d 0.70, d_z 1.28, q 2.6e-20*) | +0.56 (d 0.97, d_z 1.39, q 1.9e-22*) | +0.38 (d 0.98, d_z 1.20, q 7e-19*) | +0.88 (d 1.28, d_z 1.49, q 3.8e-24*) | +0.59 (d 1.24, d_z 1.98, q 1.8e-32*) |
| Sonnet 4.6 | +0.55 (d 0.72, d_z 1.23, q 1.3e-19*) | +0.62 (d 1.13, d_z 1.55, q 6.9e-25*) | +0.48 (d 1.26, d_z 1.50, q 3e-24*) | +1.08 (d 1.64, d_z 1.75, q 4.4e-28*) | +0.68 (d 1.48, d_z 2.21, q 1.2e-35*) |
| Gemini 3.1 Pro | +0.62 (d 0.82, d_z 1.41, q 8.7e-23*) | +0.64 (d 1.17, d_z 1.45, q 1.8e-23*) | +0.39 (d 1.02, d_z 1.34, q 1.9e-21*) | +0.85 (d 1.23, d_z 1.24, q 1.3e-19*) | +0.63 (d 1.37, d_z 1.82, q 3.9e-30*) |
| DeepSeek-V3.2 | +0.44 (d 0.57, d_z 1.03, q 9.6e-16*) | +0.57 (d 1.02, d_z 1.54, q 9.8e-25*) | +0.24 (d 0.67, d_z 0.76, q 2e-10*) | +1.10 (d 1.75, d_z 1.66, q 1e-26*) | +0.59 (d 1.30, d_z 1.93, q 8.2e-32*) |
| Qwen3-Max | +0.39 (d 0.52, d_z 0.97, q 1.7e-14*) | +0.53 (d 0.94, d_z 1.31, q 6e-21*) | +0.20 (d 0.53, d_z 0.62, q 8.6e-08*) | +0.75 (d 1.15, d_z 1.14, q 9.4e-18*) | +0.47 (d 1.03, d_z 1.51, q 8.4e-25*) |

## Emotion dynamics, human vs. LLM, skeleton_plus_sip

Significant contrasts of 42: paired t 22, Wilcoxon 22, original Welch t 12.

| Metric | Human mean | GPT-5.4 | Opus 4.7 | Sonnet 4.6 | Gemini 3.1 Pro | DeepSeek-V3.2 | Qwen3-Max | Significant (paired t / original) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| emotional_entropy | 0.866 | 0.519 (d -0.62, d_z -0.67, q 0.000*) | 0.614 (d -0.44, d_z -0.50, q 0.000*) | 0.685 (d -0.32, d_z -0.35, q 0.005*) | 0.748 (d -0.21, d_z -0.26, q 0.033*) | 0.776 (d -0.16, d_z -0.19, q 0.127) | 0.892 (d +0.05, d_z +0.05, q 0.690) | 4 / 2 |
| variability_V | 0.098 | 0.070 (d -0.81, d_z -0.86, q 0.000*) | 0.082 (d -0.46, d_z -0.52, q 0.000*) | 0.083 (d -0.41, d_z -0.46, q 0.000*) | 0.094 (d -0.11, d_z -0.16, q 0.199) | 0.084 (d -0.37, d_z -0.45, q 0.000*) | 0.082 (d -0.43, d_z -0.42, q 0.001*) | 5 / 5 |
| variability_A | 0.080 | 0.063 (d -0.73, d_z -0.73, q 0.000*) | 0.074 (d -0.28, d_z -0.27, q 0.030*) | 0.074 (d -0.24, d_z -0.26, q 0.033*) | 0.079 (d -0.04, d_z -0.04, q 0.725) | 0.077 (d -0.15, d_z -0.15, q 0.241) | 0.072 (d -0.36, d_z -0.33, q 0.007*) | 4 / 1 |
| variability_D | 0.092 | 0.075 (d -0.52, d_z -0.65, q 0.000*) | 0.087 (d -0.14, d_z -0.17, q 0.153) | 0.089 (d -0.10, d_z -0.12, q 0.307) | 0.099 (d +0.19, d_z +0.24, q 0.046*) | 0.089 (d -0.07, d_z -0.09, q 0.432) | 0.091 (d -0.04, d_z -0.05, q 0.690) | 2 / 1 |
| peak_position_V | 0.617 | 0.540 (d -0.29, d_z -0.25, q 0.035*) | 0.586 (d -0.11, d_z -0.10, q 0.432) | 0.572 (d -0.16, d_z -0.12, q 0.305) | 0.601 (d -0.05, d_z -0.05, q 0.690) | 0.556 (d -0.22, d_z -0.18, q 0.151) | 0.610 (d -0.02, d_z -0.02, q 0.842) | 1 / 0 |
| peak_position_A | 0.468 | 0.394 (d -0.24, d_z -0.19, q 0.137) | 0.365 (d -0.34, d_z -0.28, q 0.024*) | 0.365 (d -0.34, d_z -0.30, q 0.015*) | 0.392 (d -0.25, d_z -0.21, q 0.085) | 0.357 (d -0.38, d_z -0.33, q 0.007*) | 0.357 (d -0.38, d_z -0.34, q 0.006*) | 4 / 2 |
| peak_position_D | 0.585 | 0.496 (d -0.31, d_z -0.31, q 0.012*) | 0.543 (d -0.15, d_z -0.14, q 0.241) | 0.522 (d -0.22, d_z -0.18, q 0.137) | 0.539 (d -0.16, d_z -0.13, q 0.272) | 0.463 (d -0.43, d_z -0.37, q 0.003*) | 0.550 (d -0.12, d_z -0.09, q 0.432) | 2 / 1 |

Significant contrasts by LLM (paired t / original): GPT-5.4 6 / 4, Opus 4.7 4 / 2, Sonnet 4.6 4 / 1, Gemini 3.1 Pro 2 / 0, DeepSeek-V3.2 3 / 3, Qwen3-Max 3 / 2.

## Category means, human vs. LLM, skeleton_plus_sip

Significant contrasts of 42: paired t 30, Wilcoxon 31, original Welch t 0.

| Category | Human mean | GPT-5.4 | Opus 4.7 | Sonnet 4.6 | Gemini 3.1 Pro | DeepSeek-V3.2 | Qwen3-Max |
|---|---:|---:|---:|---:|---:|---:|---:|
| anger | 0.163 | 0.131 (q 0.000*) | 0.134 (q 0.000*) | 0.146 (q 0.001*) | 0.153 (q 0.070) | 0.154 (q 0.052) | 0.165 (q 0.741) |
| disgust | 0.086 | 0.068 (q 0.000*) | 0.070 (q 0.000*) | 0.076 (q 0.001*) | 0.082 (q 0.184) | 0.080 (q 0.016*) | 0.086 (q 0.918) |
| fear | 0.230 | 0.251 (q 0.001*) | 0.243 (q 0.027*) | 0.253 (q 0.000*) | 0.258 (q 0.000*) | 0.264 (q 0.000*) | 0.278 (q 0.000*) |
| joy | 0.110 | 0.073 (q 0.000*) | 0.081 (q 0.000*) | 0.085 (q 0.000*) | 0.089 (q 0.000*) | 0.095 (q 0.004*) | 0.105 (q 0.344) |
| sadness | 0.213 | 0.219 (q 0.277) | 0.220 (q 0.135) | 0.232 (q 0.000*) | 0.225 (q 0.014*) | 0.237 (q 0.000*) | 0.246 (q 0.000*) |
| surprise | 0.142 | 0.140 (q 0.397) | 0.149 (q 0.050) | 0.157 (q 0.000*) | 0.145 (q 0.397) | 0.155 (q 0.000*) | 0.161 (q 0.000*) |
| neutral | 0.509 | 0.581 (q 0.000*) | 0.543 (q 0.001*) | 0.533 (q 0.011*) | 0.542 (q 0.001*) | 0.499 (q 0.273) | 0.473 (q 0.000*) |

## Reader distance, human vs. LLM (six-LLM mean per reference), skeleton_plus_sip

| Rater | D1_positioning | D2_abstraction | D3_temporal | D4_framing | mean_of_dimensions |
|---|---:|---:|---:|---:|---:|
| gpt54 | +0.26 (d_z 0.61, q 1.2e-07*) | +0.39 (d_z 0.94, q 8.9e-14*) | +0.38 (d_z 1.04, q 1.4e-15*) | +0.82 (d_z 1.18, q 7.3e-18*) | -- |
| sonnet46 | +0.27 (d_z 0.72, q 1.1e-09*) | +0.48 (d_z 1.39, q 1.6e-21*) | +0.31 (d_z 0.88, q 1.4e-12*) | +0.67 (d_z 1.10, q 1.3e-16*) | -- |
| deepseek_v4_pro | +0.24 (d_z 0.60, q 2e-07*) | +0.44 (d_z 1.08, q 2.7e-16*) | +0.21 (d_z 0.59, q 2.6e-07*) | +0.61 (d_z 1.13, q 4.3e-17*) | -- |
| three_rater_mean | +0.26 (d_z 0.92, q 1.2e-13*) | +0.43 (d_z 1.47, q 1.1e-23*) | +0.30 (d_z 1.20, q 4.8e-19*) | +0.70 (d_z 1.33, q 2.6e-21*) | +0.42 (d_z 1.91, q 7.8e-31*) |

## Reader distance, human vs. each LLM (three-rater mean), skeleton_plus_sip

| LLM | D1_positioning | D2_abstraction | D3_temporal | D4_framing | mean_of_dimensions |
|---|---:|---:|---:|---:|---:|
| GPT-5.4 | +0.42 (d 0.54, d_z 1.28, q 4.2e-20*) | +0.59 (d 0.99, d_z 1.79, q 2.5e-28*) | +0.42 (d 1.10, d_z 1.53, q 3.8e-24*) | +0.90 (d 1.42, d_z 1.45, q 9.2e-23*) | +0.58 (d 1.24, d_z 2.26, q 3.8e-36*) |
| Opus 4.7 | +0.23 (d 0.30, d_z 0.71, q 1.9e-09*) | +0.36 (d 0.61, d_z 1.11, q 5e-17*) | +0.26 (d 0.67, d_z 0.93, q 1.1e-13*) | +0.64 (d 0.94, d_z 1.11, q 4.8e-17*) | +0.37 (d 0.78, d_z 1.48, q 3.1e-24*) |
| Sonnet 4.6 | +0.22 (d 0.28, d_z 0.68, q 5.2e-09*) | +0.39 (d 0.65, d_z 1.29, q 3.2e-20*) | +0.35 (d 0.91, d_z 1.18, q 1.9e-18*) | +0.73 (d 1.05, d_z 1.31, q 2.1e-20*) | +0.42 (d 0.86, d_z 1.78, q 4.8e-29*) |
| Gemini 3.1 Pro | +0.26 (d 0.34, d_z 0.77, q 1.7e-10*) | +0.44 (d 0.76, d_z 1.25, q 1.2e-19*) | +0.33 (d 0.86, d_z 1.13, q 1.9e-17*) | +0.35 (d 0.49, d_z 0.69, q 4.5e-09*) | +0.35 (d 0.71, d_z 1.40, q 6.6e-23*) |
| DeepSeek-V3.2 | +0.21 (d 0.27, d_z 0.65, q 2.6e-08*) | +0.41 (d 0.71, d_z 1.23, q 2.9e-19*) | +0.23 (d 0.59, d_z 0.85, q 4.5e-12*) | +0.82 (d 1.25, d_z 1.30, q 2.6e-20*) | +0.42 (d 0.87, d_z 1.68, q 1.9e-27*) |
| Qwen3-Max | +0.20 (d 0.26, d_z 0.62, q 6.6e-08*) | +0.41 (d 0.72, d_z 1.23, q 3.3e-19*) | +0.20 (d 0.52, d_z 0.73, q 1e-09*) | +0.74 (d 1.12, d_z 1.28, q 4.2e-20*) | +0.39 (d 0.82, d_z 1.54, q 3.7e-25*) |

## Reader distance, Skeleton-Plus-SIP minus Skeleton-Only (six-LLM mean per reference)

| Rater | D1_positioning | D2_abstraction | D3_temporal | D4_framing | mean_of_dimensions |
|---|---:|---:|---:|---:|---:|
| gpt54 | -0.33 (d_z -0.88, q 2.3e-12*) | -0.15 (d_z -0.59, q 3.9e-07*) | -0.04 (d_z -0.20, q 0.056) | -0.34 (d_z -1.22, q 1.4e-18*) | -- |
| sonnet46 | -0.37 (d_z -1.03, q 3.5e-15*) | -0.27 (d_z -1.18, q 4.1e-18*) | -0.09 (d_z -0.50, q 1e-05*) | -0.30 (d_z -1.29, q 9.7e-20*) | -- |
| deepseek_v4_pro | -0.17 (d_z -0.56, q 1.2e-06*) | -0.15 (d_z -0.63, q 7.6e-08*) | -0.06 (d_z -0.38, q 0.00064*) | -0.18 (d_z -0.66, q 2.7e-08*) | -- |
| three_rater_mean | -0.29 (d_z -0.97, q 1.9e-14*) | -0.19 (d_z -0.97, q 1.9e-14*) | -0.07 (d_z -0.48, q 1.7e-05*) | -0.27 (d_z -1.32, q 1e-20*) | -0.20 (d_z -1.31, q 1.1e-20*) |

Per-rater contrasts significant of 12: paired t 11, Wilcoxon 11, original 12.
