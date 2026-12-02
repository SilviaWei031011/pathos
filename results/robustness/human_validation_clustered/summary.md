# Human validation with tasks and annotators as the units

Agreement is the share of directional judgments that choose the side the machine scores indicate. The task-level tests use one agreement share per task, and the Wilcoxon signed-rank test is exact; the interval is a 95% percentile interval from a two-way cluster bootstrap over tasks and annotators (10,000 resamples, seed 20261128).

| Study | Pair type | Judgment | Judgments agreeing | Tasks above / below / at one half | Sign test p | Wilcoxon p | Annotator range | Bootstrap 95% interval |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Study 1 (reader distance) | all | all | 667 / 816 (81.7%) | 48 / 3 / 1 | 2e-11 | 7.4e-14 | 0.58--0.95 | [0.682, 0.904] |
| Study 1 (reader distance) | all | D1 | 168 / 196 (85.7%) | 44 / 1 / 4 | 2.6e-12 | 1.1e-12 | 0.55--0.98 | [0.686, 0.948] |
| Study 1 (reader distance) | all | D2 | 166 / 208 (79.8%) | 43 / 4 / 5 | 2.8e-09 | 2.2e-09 | 0.45--1.00 | [0.619, 0.914] |
| Study 1 (reader distance) | all | D3 | 164 / 204 (80.4%) | 42 / 7 / 2 | 3.6e-07 | 1.1e-07 | 0.60--0.86 | [0.676, 0.901] |
| Study 1 (reader distance) | all | D4 | 169 / 208 (81.2%) | 42 / 3 / 7 | 8.7e-10 | 6.6e-11 | 0.50--1.00 | [0.646, 0.917] |
| Study 1 (reader distance) | human_human | all | 84 / 128 (65.6%) | 6 / 2 / 0 | 0.29 | 0.047 | 0.38--1.00 | [0.466, 0.848] |
| Study 1 (reader distance) | human_human | D1 | 24 / 32 (75.0%) | 6 / 1 / 1 | 0.12 | 0.078 | 0.00--1.00 | [0.385, 1.000] |
| Study 1 (reader distance) | human_human | D2 | 22 / 32 (68.8%) | 6 / 2 / 0 | 0.29 | 0.17 | 0.33--1.00 | [0.382, 0.955] |
| Study 1 (reader distance) | human_human | D3 | 17 / 32 (53.1%) | 4 / 3 / 1 | 1 | 1 | 0.00--1.00 | [0.200, 0.846] |
| Study 1 (reader distance) | human_human | D4 | 21 / 32 (65.6%) | 5 / 2 / 1 | 0.45 | 0.25 | 0.25--1.00 | [0.364, 0.917] |
| Study 1 (reader distance) | human_llm | all | 502 / 560 (89.6%) | 35 / 1 / 0 | 1.1e-09 | 8.7e-11 | 0.64--0.98 | [0.763, 0.970] |
| Study 1 (reader distance) | human_llm | D1 | 118 / 132 (89.4%) | 30 / 0 / 3 | 1.9e-09 | 1.9e-09 | 0.58--1.00 | [0.733, 0.977] |
| Study 1 (reader distance) | human_llm | D2 | 128 / 144 (88.9%) | 34 / 0 / 2 | 1.2e-10 | 1.2e-10 | 0.58--1.00 | [0.720, 0.979] |
| Study 1 (reader distance) | human_llm | D3 | 127 / 140 (90.7%) | 33 / 2 / 0 | 3.7e-08 | 2e-08 | 0.79--0.94 | [0.800, 0.983] |
| Study 1 (reader distance) | human_llm | D4 | 129 / 144 (89.6%) | 33 / 0 / 3 | 2.3e-10 | 2.3e-10 | 0.50--1.00 | [0.721, 0.982] |
| Study 1 (reader distance) | llm_llm | all | 81 / 128 (63.3%) | 7 / 0 / 1 | 0.016 | 0.016 | 0.25--0.88 | [0.425, 0.794] |
| Study 1 (reader distance) | llm_llm | D1 | 26 / 32 (81.2%) | 8 / 0 / 0 | 0.0078 | 0.0078 | 0.00--1.00 | [0.500, 1.000] |
| Study 1 (reader distance) | llm_llm | D2 | 16 / 32 (50.0%) | 3 / 2 / 3 | 1 | 1 | 0.00--1.00 | [0.174, 0.784] |
| Study 1 (reader distance) | llm_llm | D3 | 20 / 32 (62.5%) | 5 / 2 / 1 | 0.45 | 0.36 | 0.25--1.00 | [0.333, 0.872] |
| Study 1 (reader distance) | llm_llm | D4 | 19 / 32 (59.4%) | 4 / 1 / 3 | 0.38 | 0.38 | 0.00--1.00 | [0.296, 0.837] |
| Study 2 (SIP ablation) | all | all | 177 / 240 (73.8%) | 13 / 1 / 1 | 0.0018 | 0.00073 | 0.42--0.87 | [0.547, 0.868] |
| Study 2 (SIP ablation) | all | D1 | 45 / 60 (75.0%) | 13 / 1 / 1 | 0.0018 | 0.0015 | 0.17--0.87 | [0.500, 0.909] |
| Study 2 (SIP ablation) | all | D2 | 44 / 60 (73.3%) | 12 / 1 / 2 | 0.0034 | 0.0027 | 0.33--0.87 | [0.509, 0.886] |
| Study 2 (SIP ablation) | all | D3 | 43 / 60 (71.7%) | 9 / 1 / 5 | 0.021 | 0.012 | 0.50--0.87 | [0.512, 0.881] |
| Study 2 (SIP ablation) | all | D4 | 45 / 60 (75.0%) | 10 / 1 / 4 | 0.012 | 0.0059 | 0.50--0.93 | [0.509, 0.912] |
| Study 3 (arousal region) | all | all | 58 / 68 (85.3%) | 16 / 0 / 1 | 3.1e-05 | 3.1e-05 | 0.29--1.00 | [0.593, 0.989] |
| Study 4 (dominant-emotion variety) | all | all | 91 / 112 (81.2%) | 24 / 1 / 3 | 1.5e-06 | 8.3e-07 | 0.58--0.93 | [0.670, 0.925] |
| Study 4 (dominant-emotion variety) | human_human | all | 26 / 32 (81.2%) | 7 / 0 / 1 | 0.016 | 0.016 | 0.50--1.00 | [0.538, 1.000] |
| Study 4 (dominant-emotion variety) | human_llm | all | 42 / 48 (87.5%) | 12 / 0 / 0 | 0.00049 | 0.00049 | 0.60--1.00 | [0.667, 1.000] |
| Study 4 (dominant-emotion variety) | llm_llm | all | 23 / 32 (71.9%) | 5 / 1 / 2 | 0.22 | 0.12 | 0.50--1.00 | [0.444, 1.000] |
