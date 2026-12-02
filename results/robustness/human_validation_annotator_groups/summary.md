# Human validation by annotator group

Agreement is the share of directional judgments that choose the side the machine scores indicate. The task-level tests use one agreement share per task over the group's judgments; the interval is a 95% percentile interval from a two-way cluster bootstrap over the group's tasks and annotators (10,000 resamples, seed 20261128).

| Study | Pair type | Annotators | Judgments agreeing | Tasks above / below / at one half | Sign test p | Wilcoxon p | Bootstrap 95% interval |
|---|---|---|---:|---:|---:|---:|---:|
| Study 1 (reader distance) | all | All seven | 667 / 816 (81.7%) | 48 / 3 / 1 | 2e-11 | 7.4e-14 | [0.682, 0.904] |
| Study 1 (reader distance) | all | Five external | 302 / 408 (74.0%) | 38 / 6 / 8 | 9.4e-07 | 2.6e-08 | [0.588, 0.884] |
| Study 1 (reader distance) | all | Two authors | 365 / 408 (89.5%) | 48 / 1 / 3 | 1.8e-13 | 6.4e-14 | [0.837, 0.944] |
| Study 1 (reader distance) | human_human | All seven | 84 / 128 (65.6%) | 6 / 2 / 0 | 0.29 | 0.047 | [0.466, 0.848] |
| Study 1 (reader distance) | human_human | Five external | 38 / 64 (59.4%) | 4 / 1 / 3 | 0.38 | 0.31 | [0.350, 0.932] |
| Study 1 (reader distance) | human_human | Two authors | 46 / 64 (71.9%) | 7 / 1 / 0 | 0.07 | 0.062 | [0.562, 0.875] |
| Study 1 (reader distance) | human_llm | All seven | 502 / 560 (89.6%) | 35 / 1 / 0 | 1.1e-09 | 8.7e-11 | [0.763, 0.970] |
| Study 1 (reader distance) | human_llm | Five external | 231 / 280 (82.5%) | 31 / 4 / 1 | 3.5e-06 | 4.4e-08 | [0.656, 0.953] |
| Study 1 (reader distance) | human_llm | Two authors | 271 / 280 (96.8%) | 35 / 0 / 1 | 5.8e-11 | 5.8e-11 | [0.921, 0.996] |
| Study 1 (reader distance) | llm_llm | All seven | 81 / 128 (63.3%) | 7 / 0 / 1 | 0.016 | 0.016 | [0.425, 0.794] |
| Study 1 (reader distance) | llm_llm | Five external | 33 / 64 (51.6%) | 3 / 1 / 4 | 0.62 | 1 | [0.250, 0.781] |
| Study 1 (reader distance) | llm_llm | Two authors | 48 / 64 (75.0%) | 6 / 0 / 2 | 0.031 | 0.031 | [0.594, 0.906] |
| Study 2 (SIP ablation) | all | All seven | 177 / 240 (73.8%) | 13 / 1 / 1 | 0.0018 | 0.00073 | [0.547, 0.868] |
| Study 2 (SIP ablation) | all | Five external | 76 / 120 (63.3%) | 8 / 1 / 6 | 0.039 | 0.074 | [0.417, 0.831] |
| Study 2 (SIP ablation) | all | Two authors | 101 / 120 (84.2%) | 13 / 0 / 2 | 0.00024 | 0.00024 | [0.700, 0.950] |
| Study 3 (arousal region) | all | All seven | 58 / 68 (85.3%) | 16 / 0 / 1 | 3.1e-05 | 3.1e-05 | [0.593, 0.989] |
| Study 3 (arousal region) | all | Five external | 25 / 34 (73.5%) | 9 / 1 / 7 | 0.021 | 0.021 | [0.395, 1.000] |
| Study 3 (arousal region) | all | Two authors | 33 / 34 (97.1%) | 16 / 0 / 1 | 3.1e-05 | 3.1e-05 | [0.882, 1.000] |
| Study 4 (dominant-emotion variety) | all | All seven | 91 / 112 (81.2%) | 24 / 1 / 3 | 1.5e-06 | 8.3e-07 | [0.670, 0.925] |
| Study 4 (dominant-emotion variety) | all | Five external | 44 / 56 (78.6%) | 16 / 0 / 12 | 3.1e-05 | 3.1e-05 | [0.604, 0.940] |
| Study 4 (dominant-emotion variety) | all | Two authors | 47 / 56 (83.9%) | 20 / 1 / 7 | 2.1e-05 | 2.1e-05 | [0.643, 1.000] |
| Study 4 (dominant-emotion variety) | human_human | All seven | 26 / 32 (81.2%) | 7 / 0 / 1 | 0.016 | 0.016 | [0.538, 1.000] |
| Study 4 (dominant-emotion variety) | human_human | Five external | 13 / 16 (81.2%) | 5 / 0 / 3 | 0.062 | 0.062 | [0.470, 1.000] |
| Study 4 (dominant-emotion variety) | human_human | Two authors | 13 / 16 (81.2%) | 5 / 0 / 3 | 0.062 | 0.062 | [0.375, 1.000] |
| Study 4 (dominant-emotion variety) | human_llm | All seven | 42 / 48 (87.5%) | 12 / 0 / 0 | 0.00049 | 0.00049 | [0.667, 1.000] |
| Study 4 (dominant-emotion variety) | human_llm | Five external | 18 / 24 (75.0%) | 6 / 0 / 6 | 0.031 | 0.031 | [0.500, 1.000] |
| Study 4 (dominant-emotion variety) | human_llm | Two authors | 24 / 24 (100.0%) | 12 / 0 / 0 | 0.00049 | 0.00049 | [1.000, 1.000] |
| Study 4 (dominant-emotion variety) | llm_llm | All seven | 23 / 32 (71.9%) | 5 / 1 / 2 | 0.22 | 0.12 | [0.444, 1.000] |
| Study 4 (dominant-emotion variety) | llm_llm | Five external | 13 / 16 (81.2%) | 5 / 0 / 3 | 0.062 | 0.062 | [0.471, 1.000] |
| Study 4 (dominant-emotion variety) | llm_llm | Two authors | 10 / 16 (62.5%) | 3 / 1 / 4 | 0.62 | 0.62 | [0.250, 1.000] |
