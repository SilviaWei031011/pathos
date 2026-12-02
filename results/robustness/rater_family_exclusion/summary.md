# Human-LLM comparisons with raters outside the model's family

Cells give the mean per-reference difference, LLM minus human, with the rank among the six LLMs in parentheses (1 = largest difference); * marks q < 0.05. The human article is scored by the same raters as the LLM article. Gemini 3.1 Pro and Qwen3-Max have no family rater, so their two rows are identical. Definitions are in the script docstring.

## skeleton_only

### Reader distance

| Measure | Raters | GPT-5.4 | Opus 4.7 | Sonnet 4.6 | Gemini 3.1 Pro | DeepSeek-V3.2 | Qwen3-Max | Significant |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| D1_positioning | all_raters | +0.743* (1) | +0.532* (4) | +0.554* (3) | +0.616* (2) | +0.440* (5) | +0.393* (6) | 6 / 6 |
| D1_positioning | outside_family | +0.713* (1) | +0.476* (5) | +0.519* (3) | +0.616* (2) | +0.504* (4) | +0.393* (6) | 6 / 6 |
| D2_abstraction | all_raters | +0.810* (1) | +0.557* (5) | +0.625* (3) | +0.644* (2) | +0.573* (4) | +0.531* (6) | 6 / 6 |
| D2_abstraction | outside_family | +0.902* (1) | +0.507* (6) | +0.557* (4) | +0.644* (2) | +0.574* (3) | +0.531* (5) | 6 / 6 |
| D3_temporal | all_raters | +0.494* (1) | +0.379* (4) | +0.478* (2) | +0.391* (3) | +0.244* (5) | +0.199* (6) | 6 / 6 |
| D3_temporal | outside_family | +0.481* (1) | +0.389* (4) | +0.456* (2) | +0.391* (3) | +0.269* (5) | +0.199* (6) | 6 / 6 |
| D4_framing | all_raters | +1.159* (1) | +0.877* (4) | +1.078* (3) | +0.849* (5) | +1.101* (2) | +0.754* (6) | 6 / 6 |
| D4_framing | outside_family | +1.072* (2) | +0.867* (4) | +1.041* (3) | +0.849* (5) | +1.196* (1) | +0.754* (6) | 6 / 6 |
| mean_of_four | all_raters | +0.802* (1) | +0.586* (5) | +0.684* (2) | +0.625* (3) | +0.590* (4) | +0.469* (6) | 6 / 6 |
| mean_of_four | outside_family | +0.792* (1) | +0.560* (5) | +0.643* (2) | +0.625* (4) | +0.636* (3) | +0.469* (6) | 6 / 6 |

### Emotion dynamics

| Measure | Raters | GPT-5.4 | Opus 4.7 | Sonnet 4.6 | Gemini 3.1 Pro | DeepSeek-V3.2 | Qwen3-Max | Significant |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| entropy | all_raters | -0.419* (6) | -0.292* (5) | -0.193* (4) | -0.106 (3) | -0.040 (2) | -0.037 (1) | 3 / 6 |
| entropy | outside_family | -0.383* (6) | -0.266* (5) | -0.234* (4) | -0.106 (3) | -0.046 (2) | -0.037 (1) | 3 / 6 |
| peak_position | all_raters | -0.129* (5) | -0.103* (4) | -0.167* (6) | -0.100* (3) | -0.076 (2) | -0.060 (1) | 4 / 6 |
| peak_position | outside_family | -0.122* (6) | -0.075 (2) | -0.101* (4) | -0.100* (3) | -0.103* (5) | -0.060 (1) | 4 / 6 |
| peak_in_last_two_segments | all_raters | -0.211* (6) | -0.156* (3) | -0.178* (5) | -0.156* (4) | -0.144* (2) | -0.122* (1) | 6 / 6 |
| peak_in_last_two_segments | outside_family | -0.178* (5) | -0.122* (2) | -0.100 (1) | -0.156* (4) | -0.178* (6) | -0.122* (3) | 5 / 6 |

### Family rater alone against the other two raters

Difference from human under the family rater minus the difference under the other two raters, with its 95% interval.

| Measure | GPT-5.4 | Opus 4.7 | Sonnet 4.6 | DeepSeek-V3.2 |
|---|---:|---:|---:|---:|
| D1_positioning | +0.091 [-0.039, +0.222] | +0.169 [+0.050, +0.287] | +0.107 [+0.006, +0.213] | -0.193 [-0.306, -0.072] |
| D2_abstraction | -0.276 [-0.383, -0.169] | +0.148 [+0.057, +0.237] | +0.202 [+0.106, +0.300] | -0.004 [-0.098, +0.093] |
| D3_temporal | +0.037 [-0.065, +0.139] | -0.030 [-0.126, +0.067] | +0.067 [-0.033, +0.165] | -0.072 [-0.163, +0.024] |
| D4_framing | +0.261 [+0.133, +0.389] | +0.030 [-0.076, +0.133] | +0.111 [+0.006, +0.217] | -0.285 [-0.430, -0.143] |
| mean_of_four | +0.028 [-0.047, +0.104] | +0.079 [+0.014, +0.143] | +0.122 [+0.055, +0.189] | -0.138 [-0.202, -0.073] |
| entropy | -0.045 [-0.133, +0.039] | +0.142 [+0.028, +0.254] | +0.145 [+0.040, +0.247] | +0.054 [-0.069, +0.181] |
| peak_position | +0.042 [-0.036, +0.118] | -0.061 [-0.142, +0.017] | -0.096 [-0.175, -0.021] | +0.043 [-0.037, +0.125] |
| peak_in_last_two_segments | +0.056 [-0.044, +0.156] | -0.044 [-0.156, +0.067] | -0.089 [-0.200, +0.022] | +0.067 [-0.044, +0.178] |

## skeleton_plus_sip

### Reader distance

| Measure | Raters | GPT-5.4 | Opus 4.7 | Sonnet 4.6 | Gemini 3.1 Pro | DeepSeek-V3.2 | Qwen3-Max | Significant |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| D1_positioning | all_raters | +0.422* (1) | +0.233* (3) | +0.217* (4) | +0.262* (2) | +0.211* (5) | +0.205* (6) | 6 / 6 |
| D1_positioning | outside_family | +0.404* (1) | +0.241* (3) | +0.194* (6) | +0.262* (2) | +0.224* (4) | +0.205* (5) | 6 / 6 |
| D2_abstraction | all_raters | +0.585* (1) | +0.358* (6) | +0.385* (5) | +0.441* (2) | +0.415* (3) | +0.415* (4) | 6 / 6 |
| D2_abstraction | outside_family | +0.644* (1) | +0.357* (6) | +0.372* (5) | +0.441* (2) | +0.402* (4) | +0.415* (3) | 6 / 6 |
| D3_temporal | all_raters | +0.419* (1) | +0.264* (4) | +0.349* (2) | +0.335* (3) | +0.226* (5) | +0.196* (6) | 6 / 6 |
| D3_temporal | outside_family | +0.400* (1) | +0.287* (4) | +0.361* (2) | +0.335* (3) | +0.257* (5) | +0.196* (6) | 6 / 6 |
| D4_framing | all_raters | +0.905* (1) | +0.644* (5) | +0.730* (4) | +0.352* (6) | +0.820* (2) | +0.737* (3) | 6 / 6 |
| D4_framing | outside_family | +0.848* (2) | +0.661* (5) | +0.730* (4) | +0.352* (6) | +0.880* (1) | +0.737* (3) | 6 / 6 |
| mean_of_four | all_raters | +0.583* (1) | +0.375* (5) | +0.420* (2) | +0.347* (6) | +0.418* (3) | +0.388* (4) | 6 / 6 |
| mean_of_four | outside_family | +0.574* (1) | +0.387* (5) | +0.414* (3) | +0.347* (6) | +0.441* (2) | +0.388* (4) | 6 / 6 |

### Emotion dynamics

| Measure | Raters | GPT-5.4 | Opus 4.7 | Sonnet 4.6 | Gemini 3.1 Pro | DeepSeek-V3.2 | Qwen3-Max | Significant |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| entropy | all_raters | -0.347* (6) | -0.251* (5) | -0.181* (4) | -0.118* (3) | -0.090 (2) | +0.026 (1) | 4 / 6 |
| entropy | outside_family | -0.327* (6) | -0.259* (5) | -0.174* (4) | -0.118* (3) | -0.089 (2) | +0.026 (1) | 4 / 6 |
| peak_position | all_raters | -0.074 (1) | -0.103* (3) | -0.103* (4) | -0.076 (2) | -0.111* (5) | -0.111* (6) | 4 / 6 |
| peak_position | outside_family | -0.089* (4) | -0.062 (1) | -0.072 (2) | -0.076 (3) | -0.114* (6) | -0.111* (5) | 3 / 6 |
| peak_in_last_two_segments | all_raters | -0.167* (4) | -0.122* (1) | -0.156* (3) | -0.144* (2) | -0.178* (5) | -0.189* (6) | 6 / 6 |
| peak_in_last_two_segments | outside_family | -0.156* (4) | -0.078 (1) | -0.111* (2) | -0.144* (3) | -0.189* (5) | -0.189* (6) | 5 / 6 |

### Family rater alone against the other two raters

Difference from human under the family rater minus the difference under the other two raters, with its 95% interval.

| Measure | GPT-5.4 | Opus 4.7 | Sonnet 4.6 | DeepSeek-V3.2 |
|---|---:|---:|---:|---:|
| D1_positioning | +0.056 [-0.054, +0.172] | -0.022 [-0.120, +0.074] | +0.069 [-0.024, +0.159] | -0.039 [-0.154, +0.074] |
| D2_abstraction | -0.178 [-0.272, -0.078] | +0.002 [-0.085, +0.089] | +0.039 [-0.056, +0.133] | +0.039 [-0.057, +0.137] |
| D3_temporal | +0.056 [-0.037, +0.148] | -0.069 [-0.161, +0.026] | -0.035 [-0.133, +0.063] | -0.094 [-0.183, -0.002] |
| D4_framing | +0.170 [+0.052, +0.291] | -0.050 [-0.156, +0.057] | +0.000 [-0.106, +0.106] | -0.180 [-0.324, -0.035] |
| mean_of_four | +0.026 [-0.042, +0.096] | -0.035 [-0.097, +0.026] | +0.018 [-0.049, +0.086] | -0.069 [-0.139, +0.004] |
| entropy | -0.012 [-0.103, +0.077] | +0.137 [+0.030, +0.240] | +0.147 [+0.014, +0.278] | +0.034 [-0.054, +0.123] |
| peak_position | +0.065 [-0.017, +0.149] | -0.069 [-0.153, +0.011] | -0.068 [-0.146, +0.008] | +0.019 [-0.056, +0.094] |
| peak_in_last_two_segments | +0.067 [-0.044, +0.178] | -0.078 [-0.189, +0.033] | -0.033 [-0.122, +0.056] | +0.089 [-0.011, +0.189] |
