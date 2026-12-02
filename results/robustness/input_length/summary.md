# Input length and generated length

Input words are whitespace-token counts of the rendered input as it entered the prompt (field labels included, fixed instruction text excluded): the Event Skeleton under Skeleton-Only, the Skeleton plus the SIP under Skeleton-Plus-SIP. Expansion is generated words divided by input words. Gaps are generated minus paired human scores. Correlations are Spearman over the 90 reference articles (scipy.stats.spearmanr, two-sided p), with 95% percentile bootstrap intervals from 10,000 resamples of reference articles (seed 20261127). Rows for all_models use the six-model mean of each reference article in the correlation and tercile tables, and all 540 generated articles of a condition in the length table.

## Length

| Model | Condition | Input words: median (min--max) | Generated words: median (min--max) | Expansion: median (min--max) | Input longer than article | Article longer than input |
|---|---|---:|---:|---:|---:|---:|
| deepseekchat | skeleton_only | 483.0 (309--664) | 892.5 (801--1099) | 1.93 (1.37--2.95) | 0 / 90 | 90 / 90 |
| gemini31 | skeleton_only | 483.0 (309--664) | 979.0 (816--1169) | 2.05 (1.36--3.28) | 0 / 90 | 90 / 90 |
| gpt54 | skeleton_only | 483.0 (309--664) | 1203.0 (981--1396) | 2.49 (1.89--3.81) | 0 / 90 | 90 / 90 |
| opus47 | skeleton_only | 483.0 (309--664) | 1033.5 (938--1147) | 2.15 (1.51--3.20) | 0 / 90 | 90 / 90 |
| qwen3max | skeleton_only | 483.0 (309--664) | 986.0 (802--1195) | 2.07 (1.39--3.48) | 0 / 90 | 90 / 90 |
| sonnet46 | skeleton_only | 483.0 (309--664) | 1213.5 (959--1404) | 2.52 (1.82--3.90) | 0 / 90 | 90 / 90 |
| all_models | skeleton_only | 483.0 (309--664) | 1033.0 (801--1404) | 2.20 (1.36--3.90) | 0 / 540 | 540 / 540 |
| deepseekchat | skeleton_plus_sip | 2352.5 (1087--3749) | 966.0 (803--1228) | 0.41 (0.26--0.81) | 90 / 90 | 0 / 90 |
| gemini31 | skeleton_plus_sip | 2352.5 (1087--3749) | 1034.0 (849--1229) | 0.45 (0.30--0.90) | 90 / 90 | 0 / 90 |
| gpt54 | skeleton_plus_sip | 2352.5 (1087--3749) | 1284.0 (992--1443) | 0.54 (0.35--0.96) | 90 / 90 | 0 / 90 |
| opus47 | skeleton_plus_sip | 2352.5 (1087--3749) | 1057.0 (926--1171) | 0.44 (0.29--0.93) | 90 / 90 | 0 / 90 |
| qwen3max | skeleton_plus_sip | 2352.5 (1087--3749) | 956.0 (821--1102) | 0.41 (0.23--0.90) | 90 / 90 | 0 / 90 |
| sonnet46 | skeleton_plus_sip | 2352.5 (1087--3749) | 1209.5 (944--1458) | 0.51 (0.34--1.13) | 89 / 90 | 1 / 90 |
| all_models | skeleton_plus_sip | 2352.5 (1087--3749) | 1054.0 (803--1458) | 0.46 (0.23--1.13) | 539 / 540 | 1 / 540 |

The rendered Skeleton-Plus-SIP input is longer than the human reference article for 90 of 90 reference articles, and the rendered Skeleton for 0 of 90.

## Distance scores against input words (six-model mean per reference article)

| Condition | Outcome | D1 positioning | D2 abstraction | D3 temporal | D4 framing |
|---|---|---:|---:|---:|---:|
| skeleton_only | human_score | -0.035 [-0.249, +0.185], p = 0.7466 | -0.000 [-0.223, +0.225], p = 0.9965 | -0.206 [-0.410, +0.008], p = 0.0518 | -0.110 [-0.324, +0.114], p = 0.3019 |
| skeleton_only | llm_score | -0.006 [-0.221, +0.211], p = 0.9562 | -0.159 [-0.358, +0.052], p = 0.1332 | -0.390 [-0.567, -0.192], p = 0.0001 | -0.323 [-0.511, -0.107], p = 0.0019 |
| skeleton_only | gap | -0.012 [-0.217, +0.200], p = 0.9112 | -0.224 [-0.436, +0.002], p = 0.0342 | -0.155 [-0.366, +0.075], p = 0.1442 | -0.067 [-0.281, +0.148], p = 0.5314 |
| skeleton_plus_sip | human_score | +0.056 [-0.162, +0.271], p = 0.6024 | +0.190 [-0.020, +0.389], p = 0.0731 | -0.064 [-0.271, +0.148], p = 0.5464 | -0.057 [-0.258, +0.160], p = 0.5945 |
| skeleton_plus_sip | llm_score | +0.029 [-0.187, +0.250], p = 0.7877 | +0.011 [-0.199, +0.218], p = 0.9154 | -0.231 [-0.426, -0.018], p = 0.0282 | -0.149 [-0.354, +0.066], p = 0.1597 |
| skeleton_plus_sip | gap | -0.126 [-0.327, +0.084], p = 0.2367 | -0.340 [-0.518, -0.142], p = 0.0010 | -0.189 [-0.393, +0.026], p = 0.0742 | -0.080 [-0.284, +0.120], p = 0.4542 |

## Distance scores against expansion (six-model mean per reference article)

| Condition | Outcome | D1 positioning | D2 abstraction | D3 temporal | D4 framing |
|---|---|---:|---:|---:|---:|
| skeleton_only | llm_score | +0.051 [-0.170, +0.266], p = 0.6302 | +0.225 [+0.019, +0.411], p = 0.0329 | +0.422 [+0.225, +0.593], p = 0.0000 | +0.370 [+0.157, +0.553], p = 0.0003 |
| skeleton_only | gap | -0.045 [-0.256, +0.163], p = 0.6771 | +0.218 [-0.011, +0.428], p = 0.0393 | +0.134 [-0.095, +0.345], p = 0.2092 | +0.029 [-0.187, +0.245], p = 0.7886 |
| skeleton_plus_sip | llm_score | +0.020 [-0.199, +0.236], p = 0.8482 | +0.075 [-0.132, +0.275], p = 0.4810 | +0.285 [+0.077, +0.476], p = 0.0064 | +0.243 [+0.038, +0.429], p = 0.0209 |
| skeleton_plus_sip | gap | +0.139 [-0.078, +0.345], p = 0.1926 | +0.340 [+0.148, +0.514], p = 0.0010 | +0.164 [-0.050, +0.368], p = 0.1219 | -0.013 [-0.211, +0.193], p = 0.9008 |

## Gap against input words, by model

| Model | Condition | D1 positioning | D2 abstraction | D3 temporal | D4 framing |
|---|---|---:|---:|---:|---:|
| deepseekchat | skeleton_only | +0.068 (p = 0.5265) | -0.171 (p = 0.1061) | -0.127 (p = 0.2346) | +0.022 (p = 0.8403) |
| gemini31 | skeleton_only | -0.076 (p = 0.4765) | -0.206 (p = 0.0518) | -0.086 (p = 0.4182) | -0.099 (p = 0.3522) |
| gpt54 | skeleton_only | -0.071 (p = 0.5032) | -0.214 (p = 0.0427) | -0.152 (p = 0.1516) | -0.048 (p = 0.6560) |
| opus47 | skeleton_only | +0.064 (p = 0.5486) | -0.227 (p = 0.0316) | -0.162 (p = 0.1263) | -0.093 (p = 0.3856) |
| qwen3max | skeleton_only | +0.034 (p = 0.7534) | -0.250 (p = 0.0177) | -0.044 (p = 0.6798) | -0.051 (p = 0.6303) |
| sonnet46 | skeleton_only | +0.082 (p = 0.4431) | -0.145 (p = 0.1726) | -0.090 (p = 0.4009) | -0.031 (p = 0.7746) |
| deepseekchat | skeleton_plus_sip | -0.029 (p = 0.7868) | -0.236 (p = 0.0254) | -0.115 (p = 0.2796) | -0.115 (p = 0.2801) |
| gemini31 | skeleton_plus_sip | -0.102 (p = 0.3365) | -0.304 (p = 0.0036) | -0.177 (p = 0.0943) | -0.021 (p = 0.8439) |
| gpt54 | skeleton_plus_sip | -0.153 (p = 0.1502) | -0.388 (p = 0.0002) | -0.219 (p = 0.0384) | -0.024 (p = 0.8216) |
| opus47 | skeleton_plus_sip | -0.122 (p = 0.2525) | -0.362 (p = 0.0005) | -0.193 (p = 0.0678) | -0.105 (p = 0.3236) |
| qwen3max | skeleton_plus_sip | -0.019 (p = 0.8598) | -0.324 (p = 0.0018) | -0.174 (p = 0.1014) | -0.073 (p = 0.4931) |
| sonnet46 | skeleton_plus_sip | -0.096 (p = 0.3671) | -0.246 (p = 0.0193) | -0.097 (p = 0.3624) | -0.145 (p = 0.1719) |

## Thirds of the reference articles by input words

| Condition | Third | Input words: mean (min--max) | Expansion | D1 human / LLM / gap | D2 human / LLM / gap | D3 human / LLM / gap | D4 human / LLM / gap |
|---|---|---:|---:|---:|---:|---:|---:|
| skeleton_only | shortest_input | 387 (309--434) | 2.76 | 3.11 / 3.71 / +0.59 | 3.01 / 3.79 / +0.77 | 3.20 / 3.62 / +0.42 | 3.35 / 4.26 / +0.91 |
| skeleton_only | middle_input | 480 (438--520) | 2.20 | 3.26 / 3.76 / +0.50 | 3.07 / 3.66 / +0.59 | 3.05 / 3.39 / +0.35 | 2.87 / 4.02 / +1.15 |
| skeleton_only | longest_input | 571 (524--664) | 1.84 | 3.06 / 3.61 / +0.55 | 3.04 / 3.55 / +0.51 | 3.02 / 3.35 / +0.33 | 3.12 / 3.97 / +0.85 |
| skeleton_plus_sip | shortest_input | 1808 (1087--2130) | 0.60 | 3.06 / 3.38 / +0.32 | 2.96 / 3.51 / +0.55 | 3.12 / 3.46 / +0.34 | 3.13 / 3.92 / +0.79 |
| skeleton_plus_sip | middle_input | 2336 (2134--2548) | 0.46 | 3.05 / 3.30 / +0.25 | 2.95 / 3.40 / +0.45 | 3.09 / 3.41 / +0.32 | 3.11 / 3.81 / +0.70 |
| skeleton_plus_sip | longest_input | 2956 (2550--3749) | 0.38 | 3.32 / 3.53 / +0.21 | 3.21 / 3.51 / +0.29 | 3.06 / 3.30 / +0.24 | 3.09 / 3.70 / +0.61 |

These are observational comparisons across reference articles; they do not identify a causal effect of input length.
