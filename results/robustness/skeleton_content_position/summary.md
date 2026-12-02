# Position of Event Skeleton and SIP content in the articles

Shares of content tokens are means over the 90 articles of a source. Items are located at threshold 0.6 unless stated. Definitions are in the script docstring.

## skeleton_only

### Content tokens found in the Skeleton / in the SIP only / in neither

| Source | Segment 1 | Segments 2-8 | Peak segment |
|---|---:|---:|---:|
| Human | 0.53 / 0.22 / 0.24 | 0.42 / 0.30 / 0.28 | 0.47 / 0.27 / 0.26 |
| GPT-5.4 | 0.65 / 0.12 / 0.23 | 0.48 / 0.14 / 0.39 | 0.59 / 0.11 / 0.29 |
| Opus 4.7 | 0.60 / 0.10 / 0.31 | 0.45 / 0.13 / 0.42 | 0.53 / 0.11 / 0.36 |
| Sonnet 4.6 | 0.60 / 0.10 / 0.30 | 0.44 / 0.14 / 0.42 | 0.56 / 0.11 / 0.33 |
| Gemini 3.1 Pro | 0.57 / 0.09 / 0.34 | 0.48 / 0.11 / 0.41 | 0.51 / 0.10 / 0.39 |
| DeepSeek-V3.2 | 0.57 / 0.10 / 0.33 | 0.43 / 0.12 / 0.44 | 0.50 / 0.11 / 0.39 |
| Qwen3-Max | 0.56 / 0.11 / 0.33 | 0.37 / 0.13 / 0.49 | 0.47 / 0.12 / 0.41 |

### Skeleton items: share located, and share of located items by segment

| Source | Located | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | Mean segment |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Human | 0.50 | 0.24 | 0.17 | 0.10 | 0.11 | 0.10 | 0.07 | 0.11 | 0.09 | 3.79 |
| GPT-5.4 | 0.83 | 0.31 | 0.22 | 0.18 | 0.12 | 0.08 | 0.05 | 0.03 | 0.02 | 2.79 |
| Opus 4.7 | 0.72 | 0.25 | 0.17 | 0.16 | 0.16 | 0.10 | 0.09 | 0.04 | 0.01 | 3.20 |
| Sonnet 4.6 | 0.75 | 0.28 | 0.19 | 0.17 | 0.14 | 0.10 | 0.08 | 0.03 | 0.01 | 2.99 |
| Gemini 3.1 Pro | 0.78 | 0.22 | 0.14 | 0.12 | 0.13 | 0.12 | 0.10 | 0.09 | 0.06 | 3.78 |
| DeepSeek-V3.2 | 0.65 | 0.23 | 0.18 | 0.18 | 0.16 | 0.13 | 0.08 | 0.04 | 0.01 | 3.21 |
| Qwen3-Max | 0.58 | 0.31 | 0.19 | 0.17 | 0.14 | 0.10 | 0.07 | 0.01 | 0.00 | 2.82 |

Skeleton-Only articles did not receive the SIP. The located share of SIP-specific items below is the rate at which an item is matched by content the writer was not given, and the segment shares rest on few items.

### SIP-specific items: share located, and share of located items by segment

| Source | Located | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | Mean segment |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Human | 0.41 | 0.08 | 0.11 | 0.14 | 0.13 | 0.13 | 0.16 | 0.12 | 0.14 | 4.75 |
| GPT-5.4 | 0.01 | 0.15 | 0.05 | 0.15 | 0.20 | 0.10 | 0.15 | 0.20 | 0.00 | 4.30 |
| Opus 4.7 | 0.02 | 0.14 | 0.14 | 0.18 | 0.05 | 0.18 | 0.18 | 0.14 | 0.00 | 4.09 |
| Sonnet 4.6 | 0.02 | 0.16 | 0.36 | 0.12 | 0.12 | 0.16 | 0.04 | 0.00 | 0.04 | 3.08 |
| Gemini 3.1 Pro | 0.01 | 0.00 | 0.12 | 0.12 | 0.18 | 0.18 | 0.12 | 0.06 | 0.24 | 5.18 |
| DeepSeek-V3.2 | 0.01 | 0.40 | 0.10 | 0.10 | 0.10 | 0.20 | 0.00 | 0.10 | 0.00 | 3.00 |
| Qwen3-Max | 0.01 | 0.14 | 0.24 | 0.19 | 0.14 | 0.10 | 0.14 | 0.05 | 0.00 | 3.43 |

### Skeleton items located in both articles: mean segment in the generated article by segment in the human article

| Model | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| GPT-5.4 | 1.5 | 2.0 | 2.8 | 2.7 | 2.9 | 3.4 | 4.0 | 4.0 |
| Opus 4.7 | 1.6 | 2.4 | 3.2 | 3.3 | 3.6 | 3.8 | 4.6 | 5.0 |
| Sonnet 4.6 | 1.7 | 2.1 | 3.0 | 3.4 | 3.6 | 3.7 | 4.2 | 4.7 |
| Gemini 3.1 Pro | 1.9 | 2.9 | 3.7 | 4.3 | 4.7 | 4.8 | 5.2 | 6.0 |
| DeepSeek-V3.2 | 1.8 | 2.7 | 3.1 | 3.8 | 3.5 | 4.0 | 4.5 | 4.8 |
| Qwen3-Max | 1.5 | 2.4 | 3.0 | 3.4 | 3.5 | 3.6 | 4.3 | 4.9 |

### Comparison with the human corpus

Cells give the LLM mean; * marks q < 0.05.

| Measure | Human | GPT-5.4 | Opus 4.7 | Sonnet 4.6 | Gemini 3.1 Pro | DeepSeek-V3.2 | Qwen3-Max | Significant |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| opening_in_skeleton | 0.534 | 0.653* | 0.596* | 0.596* | 0.574* | 0.570 | 0.564 | 4 / 6 |
| opening_in_sip_only | 0.224 | 0.115* | 0.098* | 0.103* | 0.087* | 0.102* | 0.110* | 6 / 6 |
| opening_in_neither | 0.242 | 0.231 | 0.306* | 0.301* | 0.338* | 0.329* | 0.326* | 5 / 6 |
| rest_in_skeleton | 0.420 | 0.477* | 0.452* | 0.444* | 0.477* | 0.432 | 0.373* | 5 / 6 |
| rest_in_sip_only | 0.303 | 0.136* | 0.129* | 0.135* | 0.111* | 0.124* | 0.134* | 6 / 6 |
| rest_in_neither | 0.276 | 0.387* | 0.419* | 0.421* | 0.412* | 0.445* | 0.493* | 6 / 6 |
| peak_in_skeleton | 0.468 | 0.591* | 0.529* | 0.564* | 0.507* | 0.497 | 0.467 | 4 / 6 |
| peak_in_sip_only | 0.267 | 0.115* | 0.113* | 0.111* | 0.101* | 0.114* | 0.120* | 6 / 6 |
| peak_in_neither | 0.265 | 0.294 | 0.357* | 0.325* | 0.392* | 0.389* | 0.412* | 5 / 6 |
| skeleton_items_located | 0.493 | 0.833* | 0.718* | 0.744* | 0.782* | 0.646* | 0.572* | 6 / 6 |
| skeleton_items_in_segment_1 | 0.241 | 0.313* | 0.255 | 0.289 | 0.222 | 0.227 | 0.327* | 2 / 6 |
| skeleton_items_in_first_two | 0.406 | 0.534* | 0.425 | 0.484* | 0.374 | 0.406 | 0.523* | 3 / 6 |
| skeleton_items_in_last_two | 0.206 | 0.046* | 0.055* | 0.036* | 0.157* | 0.043* | 0.022* | 6 / 6 |
| skeleton_item_mean_segment | 3.790 | 2.778* | 3.192* | 2.962* | 3.764 | 3.241* | 2.765* | 5 / 6 |
| sip_items_located | 0.399 | 0.016* | 0.017* | 0.019* | 0.012* | 0.007* | 0.018* | 6 / 6 |

### Peak difference against the difference in Skeleton item placement

Per-reference differences, LLM minus human. The intercept is the peak difference expected at equal placement.

| Outcome | Model | Mean peak difference | Pearson r | Slope p | Slope q | Intercept | Intercept p |
|---|---|---:|---:|---:|---:|---:|---:|
| peak_position | GPT-5.4 | -0.129 | 0.04 | 0.73 | 0.91 | -0.118 | 0.026 |
| peak_position | Opus 4.7 | -0.103 | -0.01 | 0.93 | 0.93 | -0.105 | 0.019 |
| peak_position | Sonnet 4.6 | -0.167 | 0.03 | 0.76 | 0.91 | -0.158 | 0.0014 |
| peak_position | Gemini 3.1 Pro | -0.100 | 0.06 | 0.59 | 0.91 | -0.100 | 0.008 |
| peak_position | DeepSeek-V3.2 | -0.076 | 0.11 | 0.31 | 0.91 | -0.058 | 0.19 |
| peak_position | Qwen3-Max | -0.060 | -0.07 | 0.49 | 0.91 | -0.085 | 0.13 |
| peak_in_last_two_segments | GPT-5.4 | -0.211 | 0.03 | 0.81 | 0.81 | -0.201 | 0.0038 |
| peak_in_last_two_segments | Opus 4.7 | -0.156 | 0.06 | 0.6 | 0.81 | -0.139 | 0.035 |
| peak_in_last_two_segments | Sonnet 4.6 | -0.178 | 0.04 | 0.7 | 0.81 | -0.164 | 0.01 |
| peak_in_last_two_segments | Gemini 3.1 Pro | -0.156 | 0.03 | 0.78 | 0.81 | -0.155 | 0.0008 |
| peak_in_last_two_segments | DeepSeek-V3.2 | -0.144 | 0.15 | 0.16 | 0.6 | -0.112 | 0.049 |
| peak_in_last_two_segments | Qwen3-Max | -0.122 | 0.14 | 0.2 | 0.6 | -0.059 | 0.43 |

### Peak segment and mean segment of the Skeleton items within a source

| Source | Spearman rho | p |
|---|---:|---:|
| Human | 0.08 | 0.46 |
| GPT-5.4 | 0.27 | 0.0094 |
| Opus 4.7 | 0.06 | 0.6 |
| Sonnet 4.6 | -0.06 | 0.57 |
| Gemini 3.1 Pro | -0.03 | 0.8 |
| DeepSeek-V3.2 | 0.05 | 0.64 |
| Qwen3-Max | -0.08 | 0.43 |

## skeleton_plus_sip

### Content tokens found in the Skeleton / in the SIP only / in neither

| Source | Segment 1 | Segments 2-8 | Peak segment |
|---|---:|---:|---:|
| Human | 0.53 / 0.22 / 0.24 | 0.42 / 0.30 / 0.28 | 0.47 / 0.27 / 0.26 |
| GPT-5.4 | 0.62 / 0.19 / 0.19 | 0.43 / 0.30 / 0.27 | 0.53 / 0.27 / 0.20 |
| Opus 4.7 | 0.57 / 0.17 / 0.26 | 0.42 / 0.31 / 0.27 | 0.49 / 0.25 / 0.26 |
| Sonnet 4.6 | 0.57 / 0.18 / 0.25 | 0.42 / 0.29 / 0.29 | 0.51 / 0.23 / 0.26 |
| Gemini 3.1 Pro | 0.59 / 0.19 / 0.22 | 0.44 / 0.33 / 0.23 | 0.50 / 0.27 / 0.23 |
| DeepSeek-V3.2 | 0.56 / 0.16 / 0.27 | 0.42 / 0.30 / 0.28 | 0.50 / 0.24 / 0.26 |
| Qwen3-Max | 0.58 / 0.15 / 0.28 | 0.38 / 0.25 / 0.37 | 0.49 / 0.21 / 0.31 |

### Skeleton items: share located, and share of located items by segment

| Source | Located | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | Mean segment |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Human | 0.50 | 0.24 | 0.17 | 0.10 | 0.11 | 0.10 | 0.07 | 0.11 | 0.09 | 3.79 |
| GPT-5.4 | 0.77 | 0.33 | 0.19 | 0.13 | 0.10 | 0.09 | 0.08 | 0.05 | 0.03 | 3.00 |
| Opus 4.7 | 0.60 | 0.28 | 0.18 | 0.14 | 0.12 | 0.10 | 0.08 | 0.07 | 0.03 | 3.23 |
| Sonnet 4.6 | 0.67 | 0.28 | 0.17 | 0.12 | 0.13 | 0.11 | 0.09 | 0.07 | 0.03 | 3.31 |
| Gemini 3.1 Pro | 0.74 | 0.30 | 0.17 | 0.12 | 0.11 | 0.09 | 0.08 | 0.06 | 0.08 | 3.41 |
| DeepSeek-V3.2 | 0.62 | 0.25 | 0.17 | 0.14 | 0.13 | 0.11 | 0.10 | 0.08 | 0.02 | 3.38 |
| Qwen3-Max | 0.58 | 0.30 | 0.18 | 0.14 | 0.12 | 0.11 | 0.09 | 0.04 | 0.01 | 3.04 |

### SIP-specific items: share located, and share of located items by segment

| Source | Located | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | Mean segment |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Human | 0.41 | 0.08 | 0.11 | 0.14 | 0.13 | 0.13 | 0.16 | 0.12 | 0.14 | 4.75 |
| GPT-5.4 | 0.66 | 0.05 | 0.13 | 0.15 | 0.18 | 0.18 | 0.18 | 0.11 | 0.02 | 4.40 |
| Opus 4.7 | 0.58 | 0.03 | 0.11 | 0.13 | 0.16 | 0.19 | 0.17 | 0.17 | 0.04 | 4.76 |
| Sonnet 4.6 | 0.58 | 0.04 | 0.12 | 0.15 | 0.16 | 0.16 | 0.16 | 0.15 | 0.05 | 4.62 |
| Gemini 3.1 Pro | 0.71 | 0.04 | 0.10 | 0.12 | 0.15 | 0.15 | 0.15 | 0.18 | 0.11 | 4.99 |
| DeepSeek-V3.2 | 0.49 | 0.02 | 0.09 | 0.15 | 0.16 | 0.17 | 0.17 | 0.17 | 0.07 | 4.89 |
| Qwen3-Max | 0.31 | 0.03 | 0.11 | 0.14 | 0.15 | 0.19 | 0.20 | 0.15 | 0.04 | 4.78 |

### Skeleton items located in both articles: mean segment in the generated article by segment in the human article

| Model | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| GPT-5.4 | 1.7 | 2.2 | 3.0 | 3.2 | 3.7 | 3.8 | 4.3 | 4.8 |
| Opus 4.7 | 1.7 | 2.5 | 3.1 | 3.5 | 4.2 | 4.5 | 4.5 | 5.5 |
| Sonnet 4.6 | 1.7 | 2.5 | 3.2 | 3.8 | 3.9 | 4.2 | 4.9 | 5.2 |
| Gemini 3.1 Pro | 1.5 | 2.3 | 3.1 | 3.5 | 4.3 | 4.4 | 5.1 | 5.9 |
| DeepSeek-V3.2 | 1.6 | 2.8 | 3.6 | 3.8 | 4.1 | 4.3 | 4.7 | 5.6 |
| Qwen3-Max | 1.7 | 2.5 | 3.4 | 3.4 | 3.7 | 3.9 | 4.3 | 5.0 |

### Comparison with the human corpus

Cells give the LLM mean; * marks q < 0.05.

| Measure | Human | GPT-5.4 | Opus 4.7 | Sonnet 4.6 | Gemini 3.1 Pro | DeepSeek-V3.2 | Qwen3-Max | Significant |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| opening_in_skeleton | 0.534 | 0.616* | 0.572* | 0.571* | 0.586* | 0.565 | 0.575* | 5 / 6 |
| opening_in_sip_only | 0.224 | 0.190* | 0.170* | 0.178* | 0.189* | 0.163* | 0.147* | 6 / 6 |
| opening_in_neither | 0.242 | 0.194* | 0.258 | 0.251 | 0.225 | 0.272 | 0.277* | 2 / 6 |
| rest_in_skeleton | 0.420 | 0.433* | 0.425 | 0.416 | 0.438* | 0.423 | 0.382* | 3 / 6 |
| rest_in_sip_only | 0.303 | 0.301 | 0.310 | 0.292 | 0.328* | 0.299 | 0.251* | 2 / 6 |
| rest_in_neither | 0.276 | 0.266 | 0.266 | 0.292 | 0.233* | 0.277 | 0.367* | 2 / 6 |
| peak_in_skeleton | 0.468 | 0.526* | 0.493 | 0.507 | 0.500 | 0.502 | 0.485 | 1 / 6 |
| peak_in_sip_only | 0.267 | 0.270 | 0.252 | 0.233* | 0.270 | 0.236 | 0.207* | 2 / 6 |
| peak_in_neither | 0.265 | 0.204* | 0.255 | 0.261 | 0.229* | 0.262 | 0.308* | 3 / 6 |
| skeleton_items_located | 0.493 | 0.772* | 0.599* | 0.663* | 0.739* | 0.612* | 0.575* | 6 / 6 |
| skeleton_items_in_segment_1 | 0.241 | 0.341* | 0.283 | 0.289 | 0.297* | 0.250 | 0.310* | 3 / 6 |
| skeleton_items_in_first_two | 0.406 | 0.527* | 0.465 | 0.462 | 0.465* | 0.421 | 0.486* | 3 / 6 |
| skeleton_items_in_last_two | 0.206 | 0.070* | 0.095* | 0.101* | 0.143* | 0.089* | 0.046* | 6 / 6 |
| skeleton_item_mean_segment | 3.790 | 2.967* | 3.225* | 3.293* | 3.417* | 3.385* | 3.039* | 6 / 6 |
| sip_items_located | 0.399 | 0.643* | 0.570* | 0.566* | 0.700* | 0.475* | 0.295* | 6 / 6 |
| sip_items_in_segment_1 | 0.076 | 0.047 | 0.031* | 0.041* | 0.039* | 0.023* | 0.021* | 5 / 6 |
| sip_items_in_first_two | 0.191 | 0.172 | 0.139 | 0.163 | 0.131* | 0.110* | 0.135 | 2 / 6 |
| sip_items_in_last_two | 0.262 | 0.116* | 0.214 | 0.207 | 0.301 | 0.246 | 0.192 | 1 / 6 |
| sip_item_mean_segment | 4.788 | 4.368* | 4.784 | 4.632 | 5.037 | 4.925 | 4.748 | 1 / 6 |

### Peak difference against the difference in Skeleton item placement

Per-reference differences, LLM minus human. The intercept is the peak difference expected at equal placement.

| Outcome | Model | Mean peak difference | Pearson r | Slope p | Slope q | Intercept | Intercept p |
|---|---|---:|---:|---:|---:|---:|---:|
| peak_position | GPT-5.4 | -0.074 | -0.02 | 0.83 | 0.92 | -0.080 | 0.13 |
| peak_position | Opus 4.7 | -0.103 | 0.11 | 0.32 | 0.64 | -0.084 | 0.056 |
| peak_position | Sonnet 4.6 | -0.103 | -0.18 | 0.088 | 0.27 | -0.128 | 0.0014 |
| peak_position | Gemini 3.1 Pro | -0.076 | 0.18 | 0.085 | 0.27 | -0.054 | 0.17 |
| peak_position | DeepSeek-V3.2 | -0.111 | 0.06 | 0.55 | 0.82 | -0.103 | 0.0072 |
| peak_position | Qwen3-Max | -0.111 | -0.01 | 0.92 | 0.92 | -0.113 | 0.0063 |
| peak_in_last_two_segments | GPT-5.4 | -0.167 | 0.05 | 0.67 | 0.8 | -0.150 | 0.024 |
| peak_in_last_two_segments | Opus 4.7 | -0.122 | 0.10 | 0.34 | 0.68 | -0.098 | 0.094 |
| peak_in_last_two_segments | Sonnet 4.6 | -0.156 | -0.18 | 0.085 | 0.41 | -0.189 | 0.00032 |
| peak_in_last_two_segments | Gemini 3.1 Pro | -0.144 | 0.16 | 0.14 | 0.41 | -0.117 | 0.04 |
| peak_in_last_two_segments | DeepSeek-V3.2 | -0.178 | 0.08 | 0.47 | 0.7 | -0.164 | 0.0035 |
| peak_in_last_two_segments | Qwen3-Max | -0.189 | 0.01 | 0.9 | 0.9 | -0.185 | 0.0048 |

### Peak segment and mean segment of the Skeleton items within a source

| Source | Spearman rho | p |
|---|---:|---:|
| Human | 0.08 | 0.46 |
| GPT-5.4 | 0.08 | 0.43 |
| Opus 4.7 | -0.04 | 0.71 |
| Sonnet 4.6 | 0.05 | 0.64 |
| Gemini 3.1 Pro | 0.07 | 0.5 |
| DeepSeek-V3.2 | -0.05 | 0.65 |
| Qwen3-Max | -0.03 | 0.81 |
