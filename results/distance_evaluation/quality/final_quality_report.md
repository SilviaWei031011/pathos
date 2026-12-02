# Final Quality Report — Full 1,170-Article Run

_Reverse-scored items: ['Q2', 'Q4', 'Q7', 'Q11']._

- **Total articles**: 1170
- **Total API calls**: 10530
- **Successful calls**: 10530
- **Judges**: gpt-5.4, claude-sonnet-4-6, deepseek-v4-pro
- **Runs per article**: 3
- **Evaluation date**: 2026-09-22

## 1. Completion stats (full dataset)

| judge | rows | parse_ok | parse_rate |
|---|---|---|---|
| deepseek_v4_pro | 3510 | 3510 | 1.0000 |
| gpt54 | 3510 | 3510 | 1.0000 |
| sonnet46 | 3510 | 3510 | 1.0000 |

## 2. Per-item score distributions (raw, pre-reversal — full dataset)

### Judge: gpt54

| Item | n | mean | std | min | max | distinct | n=1 | n=2 | n=3 | n=4 | n=5 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Q1 | 3510 | 4.288 | 0.904 | 2 | 5 | 4 | 0 | 236 | 367 | 1056 | 1851 |
| Q2 | 3510 | 2.827 | 1.125 | 1 | 5 | 5 | 146 | 1693 | 741 | 483 | 447 |
| Q3 | 3510 | 3.995 | 1.053 | 1 | 5 | 5 | 7 | 546 | 276 | 1311 | 1370 |
| Q4 | 3510 | 2.386 | 0.590 | 1 | 4 | 4 | 2 | 2345 | 970 | 193 | 0 |
| Q5 | 3510 | 3.956 | 0.673 | 2 | 5 | 4 | 0 | 182 | 330 | 2460 | 538 |
| Q6 | 3510 | 4.437 | 0.802 | 1 | 5 | 5 | 15 | 124 | 235 | 1073 | 2063 |
| Q7 | 3510 | 2.823 | 0.581 | 2 | 4 | 3 | 0 | 958 | 2215 | 337 | 0 |
| Q8 | 3510 | 3.978 | 0.532 | 2 | 5 | 4 | 0 | 87 | 274 | 2777 | 372 |
| Q9 | 3510 | 3.155 | 0.897 | 1 | 5 | 5 | 10 | 1030 | 996 | 1353 | 121 |
| Q10 | 3510 | 4.246 | 0.662 | 1 | 5 | 5 | 3 | 65 | 230 | 1978 | 1234 |
| Q11 | 3510 | 1.988 | 0.722 | 1 | 5 | 5 | 640 | 2561 | 26 | 277 | 6 |
| Q12 | 3510 | 3.569 | 0.879 | 1 | 5 | 5 | 70 | 315 | 1072 | 1654 | 399 |

### Judge: sonnet46

| Item | n | mean | std | min | max | distinct | n=1 | n=2 | n=3 | n=4 | n=5 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Q1 | 3510 | 3.159 | 0.785 | 2 | 5 | 4 | 0 | 770 | 1490 | 1173 | 77 |
| Q2 | 3510 | 3.120 | 0.985 | 1 | 5 | 5 | 101 | 852 | 1443 | 752 | 362 |
| Q3 | 3510 | 2.810 | 0.898 | 1 | 5 | 5 | 71 | 1453 | 1204 | 637 | 145 |
| Q4 | 3510 | 2.794 | 0.599 | 2 | 5 | 4 | 0 | 1059 | 2120 | 325 | 6 |
| Q5 | 3510 | 2.701 | 0.697 | 1 | 5 | 5 | 19 | 1474 | 1559 | 455 | 3 |
| Q6 | 3510 | 3.450 | 0.854 | 1 | 5 | 5 | 34 | 426 | 1291 | 1443 | 316 |
| Q7 | 3510 | 3.064 | 0.559 | 2 | 5 | 4 | 0 | 438 | 2413 | 654 | 5 |
| Q8 | 3510 | 2.616 | 0.711 | 1 | 5 | 5 | 47 | 1656 | 1425 | 361 | 21 |
| Q9 | 3510 | 2.543 | 0.664 | 1 | 5 | 5 | 41 | 1798 | 1415 | 236 | 20 |
| Q10 | 3510 | 3.983 | 0.644 | 1 | 5 | 5 | 3 | 93 | 460 | 2358 | 596 |
| Q11 | 3510 | 1.835 | 0.567 | 1 | 5 | 5 | 817 | 2537 | 78 | 75 | 3 |
| Q12 | 3510 | 3.526 | 0.829 | 1 | 5 | 5 | 19 | 359 | 1239 | 1541 | 352 |

### Judge: deepseek_v4_pro

| Item | n | mean | std | min | max | distinct | n=1 | n=2 | n=3 | n=4 | n=5 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Q1 | 3510 | 3.951 | 0.504 | 2 | 5 | 4 | 0 | 44 | 404 | 2743 | 319 |
| Q2 | 3510 | 2.560 | 0.916 | 1 | 5 | 5 | 182 | 1883 | 895 | 396 | 154 |
| Q3 | 3510 | 3.923 | 0.717 | 1 | 5 | 5 | 3 | 241 | 307 | 2430 | 529 |
| Q4 | 3510 | 3.045 | 0.468 | 2 | 5 | 4 | 0 | 305 | 2744 | 458 | 3 |
| Q5 | 3510 | 3.272 | 0.719 | 1 | 5 | 5 | 2 | 550 | 1450 | 1506 | 2 |
| Q6 | 3510 | 4.174 | 0.775 | 1 | 5 | 5 | 3 | 105 | 468 | 1637 | 1297 |
| Q7 | 3510 | 1.877 | 0.406 | 1 | 4 | 4 | 525 | 2895 | 85 | 5 | 0 |
| Q8 | 3510 | 3.919 | 0.532 | 2 | 5 | 4 | 0 | 24 | 579 | 2565 | 342 |
| Q9 | 3510 | 4.136 | 0.478 | 2 | 5 | 4 | 0 | 20 | 135 | 2704 | 651 |
| Q10 | 3510 | 3.948 | 0.619 | 2 | 5 | 4 | 0 | 55 | 603 | 2322 | 530 |
| Q11 | 3510 | 2.054 | 0.653 | 1 | 4 | 4 | 561 | 2294 | 558 | 97 | 0 |
| Q12 | 3510 | 3.557 | 0.939 | 1 | 5 | 5 | 41 | 534 | 821 | 1658 | 456 |


## 3. Dimension scores (per judge × source — full dataset)

| Judge | Source | Dim | n | mean | std | min | max |
|---|---|---|---|---|---|---|---|
| gpt54 | human | D1_positioning | 90 | 3.422 | 1.126 | 1.333 | 5.000 |
| gpt54 | human | D2_abstraction | 90 | 3.578 | 0.779 | 1.667 | 4.667 |
| gpt54 | human | D3_temporal | 90 | 3.074 | 0.549 | 2.000 | 4.333 |
| gpt54 | human | D4_framing | 90 | 3.030 | 0.966 | 1.000 | 5.000 |
| gpt54 | llm | D1_positioning | 1080 | 3.853 | 0.968 | 1.333 | 5.000 |
| gpt54 | llm | D2_abstraction | 1080 | 4.038 | 0.562 | 1.667 | 4.667 |
| gpt54 | llm | D3_temporal | 1080 | 3.470 | 0.486 | 2.000 | 4.667 |
| gpt54 | llm | D4_framing | 1080 | 4.017 | 0.609 | 1.667 | 5.000 |
| sonnet46 | human | D1_positioning | 90 | 2.530 | 0.761 | 1.333 | 4.000 |
| sonnet46 | human | D2_abstraction | 90 | 2.552 | 0.604 | 1.000 | 4.333 |
| sonnet46 | human | D3_temporal | 90 | 2.370 | 0.431 | 1.333 | 3.333 |
| sonnet46 | human | D4_framing | 90 | 3.137 | 0.809 | 1.000 | 5.000 |
| sonnet46 | llm | D1_positioning | 1080 | 2.985 | 0.834 | 1.333 | 5.000 |
| sonnet46 | llm | D2_abstraction | 1080 | 3.166 | 0.617 | 1.667 | 4.667 |
| sonnet46 | llm | D3_temporal | 1080 | 2.725 | 0.476 | 1.333 | 4.333 |
| sonnet46 | llm | D4_framing | 1080 | 3.955 | 0.553 | 2.000 | 5.000 |
| deepseek_v4_pro | human | D1_positioning | 90 | 3.481 | 0.712 | 1.667 | 5.000 |
| deepseek_v4_pro | human | D2_abstraction | 90 | 2.996 | 0.623 | 1.667 | 4.000 |
| deepseek_v4_pro | human | D3_temporal | 90 | 3.826 | 0.445 | 2.000 | 5.000 |
| deepseek_v4_pro | human | D4_framing | 90 | 3.170 | 0.806 | 1.667 | 5.000 |
| deepseek_v4_pro | llm | D1_positioning | 1080 | 3.803 | 0.648 | 1.333 | 5.000 |
| deepseek_v4_pro | llm | D2_abstraction | 1080 | 3.507 | 0.578 | 2.000 | 4.667 |
| deepseek_v4_pro | llm | D3_temporal | 1080 | 4.069 | 0.372 | 2.667 | 5.000 |
| deepseek_v4_pro | llm | D4_framing | 1080 | 3.867 | 0.662 | 1.667 | 5.000 |

## 4. Intra-judge ICC(2,1) per dimension — full dataset

| Judge | D1_positioning | D2_abstraction | D3_temporal | D4_framing |
|---|---|---|---|---|
| gpt54 | 0.968 | 0.943 | 0.845 | 0.930 |
| sonnet46 | 0.968 | 0.936 | 0.865 | 0.929 |
| deepseek_v4_pro | 0.923 | 0.883 | 0.748 | 0.831 |

## 5. Inter-judge agreement (full dataset, median across runs, post-reverse)

### 5.1 Per-dimension

| Dim | Judge pair | n | Pearson r | Spearman ρ |
|---|---|---:|---:|---:|
| D1_positioning | gpt54 vs sonnet46 | 1170 | 0.832 | 0.876 |
| D1_positioning | gpt54 vs deepseek_v4_pro | 1170 | 0.773 | 0.728 |
| D1_positioning | sonnet46 vs deepseek_v4_pro | 1170 | 0.680 | 0.680 |
| D2_abstraction | gpt54 vs sonnet46 | 1170 | 0.752 | 0.786 |
| D2_abstraction | gpt54 vs deepseek_v4_pro | 1170 | 0.781 | 0.734 |
| D2_abstraction | sonnet46 vs deepseek_v4_pro | 1170 | 0.751 | 0.755 |
| D3_temporal | gpt54 vs sonnet46 | 1170 | 0.703 | 0.679 |
| D3_temporal | gpt54 vs deepseek_v4_pro | 1170 | 0.545 | 0.479 |
| D3_temporal | sonnet46 vs deepseek_v4_pro | 1170 | 0.525 | 0.451 |
| D4_framing | gpt54 vs sonnet46 | 1170 | 0.832 | 0.789 |
| D4_framing | gpt54 vs deepseek_v4_pro | 1170 | 0.717 | 0.690 |
| D4_framing | sonnet46 vs deepseek_v4_pro | 1170 | 0.700 | 0.672 |

### 5.2 Per-item

| item | Judge pair | n | Pearson r |
|---|---|---:|---:|
| Q1 | gpt54 vs sonnet46 | 1170 | 0.751 |
| Q1 | gpt54 vs deepseek_v4_pro | 1170 | 0.600 |
| Q1 | sonnet46 vs deepseek_v4_pro | 1170 | 0.538 |
| Q2 | gpt54 vs sonnet46 | 1170 | 0.828 |
| Q2 | gpt54 vs deepseek_v4_pro | 1170 | 0.788 |
| Q2 | sonnet46 vs deepseek_v4_pro | 1170 | 0.706 |
| Q3 | gpt54 vs sonnet46 | 1170 | 0.706 |
| Q3 | gpt54 vs deepseek_v4_pro | 1170 | 0.693 |
| Q3 | sonnet46 vs deepseek_v4_pro | 1170 | 0.536 |
| Q4 | gpt54 vs sonnet46 | 1170 | 0.638 |
| Q4 | gpt54 vs deepseek_v4_pro | 1170 | 0.581 |
| Q4 | sonnet46 vs deepseek_v4_pro | 1170 | 0.613 |
| Q5 | gpt54 vs sonnet46 | 1170 | 0.607 |
| Q5 | gpt54 vs deepseek_v4_pro | 1170 | 0.653 |
| Q5 | sonnet46 vs deepseek_v4_pro | 1170 | 0.653 |
| Q6 | gpt54 vs sonnet46 | 1170 | 0.719 |
| Q6 | gpt54 vs deepseek_v4_pro | 1170 | 0.711 |
| Q6 | sonnet46 vs deepseek_v4_pro | 1170 | 0.699 |
| Q7 | gpt54 vs sonnet46 | 1170 | 0.571 |
| Q7 | gpt54 vs deepseek_v4_pro | 1170 | 0.353 |
| Q7 | sonnet46 vs deepseek_v4_pro | 1170 | 0.385 |
| Q8 | gpt54 vs sonnet46 | 1170 | 0.558 |
| Q8 | gpt54 vs deepseek_v4_pro | 1170 | 0.601 |
| Q8 | sonnet46 vs deepseek_v4_pro | 1170 | 0.535 |
| Q9 | gpt54 vs sonnet46 | 1170 | 0.623 |
| Q9 | gpt54 vs deepseek_v4_pro | 1170 | 0.423 |
| Q9 | sonnet46 vs deepseek_v4_pro | 1170 | 0.399 |
| Q10 | gpt54 vs sonnet46 | 1170 | 0.728 |
| Q10 | gpt54 vs deepseek_v4_pro | 1170 | 0.649 |
| Q10 | sonnet46 vs deepseek_v4_pro | 1170 | 0.678 |
| Q11 | gpt54 vs sonnet46 | 1170 | 0.692 |
| Q11 | gpt54 vs deepseek_v4_pro | 1170 | 0.657 |
| Q11 | sonnet46 vs deepseek_v4_pro | 1170 | 0.592 |
| Q12 | gpt54 vs sonnet46 | 1170 | 0.784 |
| Q12 | gpt54 vs deepseek_v4_pro | 1170 | 0.675 |
| Q12 | sonnet46 vs deepseek_v4_pro | 1170 | 0.647 |

## 6. Full dimension correlation matrix (full 1170 cohort)

### Judge: gpt54

| | D1_positioning | D2_abstraction | D3_temporal | D4_framing |
|---|---|---|---|---|
| D1_positioning | 1.000 | 0.693 | 0.162 | 0.313 |
| D2_abstraction | 0.693 | 1.000 | 0.429 | 0.515 |
| D3_temporal | 0.162 | 0.429 | 1.000 | 0.347 |
| D4_framing | 0.313 | 0.515 | 0.347 | 1.000 |

### Judge: sonnet46

| | D1_positioning | D2_abstraction | D3_temporal | D4_framing |
|---|---|---|---|---|
| D1_positioning | 1.000 | 0.690 | 0.208 | 0.308 |
| D2_abstraction | 0.690 | 1.000 | 0.474 | 0.572 |
| D3_temporal | 0.208 | 0.474 | 1.000 | 0.423 |
| D4_framing | 0.308 | 0.572 | 0.423 | 1.000 |

### Judge: deepseek_v4_pro

| | D1_positioning | D2_abstraction | D3_temporal | D4_framing |
|---|---|---|---|---|
| D1_positioning | 1.000 | 0.760 | 0.480 | 0.351 |
| D2_abstraction | 0.760 | 1.000 | 0.616 | 0.549 |
| D3_temporal | 0.480 | 0.616 | 1.000 | 0.419 |
| D4_framing | 0.351 | 0.549 | 0.419 | 1.000 |

### Averaged across judges (per-article mean of 3 judges' dims)

| | D1_positioning | D2_abstraction | D3_temporal | D4_framing |
|---|---|---|---|---|
| D1_positioning | 1.000 | 0.766 | 0.288 | 0.380 |
| D2_abstraction | 0.766 | 1.000 | 0.552 | 0.624 |
| D3_temporal | 0.288 | 0.552 | 1.000 | 0.466 |
| D4_framing | 0.380 | 0.624 | 0.466 | 1.000 |

## 7. D1-D2 partial correlation controlling for topic

Topic encoded as one-hot dummies (8 dummies; 9 topics). Partial r is
the residual correlation after removing topic effects from both D1 and D2.

| Judge | D1-D2 raw r | D1-D2 partial r (control: topic) |
|---|---|---|
| gpt54 | 0.693 | 0.689 |
| sonnet46 | 0.690 | 0.658 |
| deepseek_v4_pro | 0.760 | 0.727 |
| averaged | 0.766 | 0.750 |

## 8. D3 robustness: full vs Q9-dropped

Compares D3 computed from all 3 items (Q7-rev, Q8, Q9) vs D3 computed from
only Q7-rev and Q8. Q9 has the weakest per-item inter-judge agreement of the three items.

### 8.1 Pairwise inter-judge agreement

| Judge pair | D3_full r | D3_noQ9 r | Δ |
|---|---:|---:|---:|
| gpt54 vs sonnet46 | 0.707 | 0.625 | -0.082 |
| gpt54 vs deepseek_v4_pro | 0.549 | 0.571 | 0.022 |
| sonnet46 vs deepseek_v4_pro | 0.524 | 0.546 | 0.022 |

### 8.2 Q9 item-level — distribution and inter-judge

| Judge | n | mean Q9 | std Q9 | distinct | min | max |
|---|---|---|---|---|---|---|
| gpt54 | 3510 | 3.155 | 0.897 | 5 | 1 | 5 |
| sonnet46 | 3510 | 2.543 | 0.664 | 5 | 1 | 5 |
| deepseek_v4_pro | 3510 | 4.136 | 0.478 | 4 | 2 | 5 |

Q9 inter-judge Pearson r (gpt54 vs sonnet46, median across runs): **0.623** (n=1170)
Q9 inter-judge Pearson r (gpt54 vs deepseek_v4_pro, median across runs): **0.423** (n=1170)
Q9 inter-judge Pearson r (sonnet46 vs deepseek_v4_pro, median across runs): **0.399** (n=1170)

## 9. Combined grounding axis (mean of D1 and D2)

Construct a 'narrative grounding' axis as the mean of D1 (positioning)
and D2 (abstraction). Compares human vs LLM on this combined axis.

| Source | n | mean | std |
|---|---|---|---|
| human | 90 | 3.093 | 0.658 |
| LLM | 1080 | 3.558 | 0.606 |
| Δ (LLM − human) | — | 0.465 | t=6.48, p=0.0000, d=0.763 |

## 10. Full self-bias analysis (same-family judges)

Each judge's mean dimension score on its own model's articles vs other models'.
Higher mean self vs other = self-preference (judge rates own model as more distant).

### Judge: gpt54 on target model: gpt54

| Dim | n_self | mean_self | n_other | mean_other | Δ | t | p | Cohen's d |
|---|---|---|---|---|---|---|---|---|
| D1_positioning | 180 | 4.054 | 900 | 3.813 | 0.241 | 3.23 | 0.0014 | 0.250 |
| D2_abstraction | 180 | 4.124 | 900 | 4.020 | 0.104 | 2.27 | 0.0239 | 0.185 |
| D3_temporal | 180 | 3.561 | 900 | 3.451 | 0.110 | 2.80 | 0.0054 | 0.226 |
| D4_framing | 180 | 4.206 | 900 | 3.979 | 0.227 | 5.71 | 0.0000 | 0.376 |

### Judge: sonnet46 on target model: sonnet46

| Dim | n_self | mean_self | n_other | mean_other | Δ | t | p | Cohen's d |
|---|---|---|---|---|---|---|---|---|
| D1_positioning | 180 | 2.974 | 900 | 2.987 | -0.013 | -0.19 | 0.8506 | -0.015 |
| D2_abstraction | 180 | 3.137 | 900 | 3.171 | -0.034 | -0.70 | 0.4862 | -0.056 |
| D3_temporal | 180 | 2.794 | 900 | 2.711 | 0.083 | 2.25 | 0.0251 | 0.176 |
| D4_framing | 180 | 4.078 | 900 | 3.930 | 0.147 | 3.14 | 0.0019 | 0.268 |

### Judge: deepseek_v4_pro on target model: deepseekchat

| Dim | n_self | mean_self | n_other | mean_other | Δ | t | p | Cohen's d |
|---|---|---|---|---|---|---|---|---|
| D1_positioning | 180 | 3.730 | 900 | 3.818 | -0.088 | -1.69 | 0.0928 | -0.136 |
| D2_abstraction | 180 | 3.502 | 900 | 3.508 | -0.006 | -0.13 | 0.8951 | -0.011 |
| D3_temporal | 180 | 4.006 | 900 | 4.082 | -0.076 | -2.65 | 0.0085 | -0.205 |
| D4_framing | 180 | 3.976 | 900 | 3.845 | 0.131 | 2.64 | 0.0087 | 0.198 |

## 11. Cross-model comparison — averaged across judges

Per-dimension means by source (human + 6 LLM models). Sorted by D4_framing.

| Source | n | D1 | D2 | D3 | D4 | grounding (D1+D2)/2 |
|---|---|---|---|---|---|---|
| gpt54 | 180 | 3.727 | 3.740 | 3.546 | 4.144 | 3.733 |
| deepseekchat | 180 | 3.470 | 3.536 | 3.325 | 4.073 | 3.503 |
| sonnet46 | 180 | 3.530 | 3.547 | 3.504 | 4.016 | 3.539 |
| opus47 | 180 | 3.527 | 3.499 | 3.412 | 3.873 | 3.513 |
| qwen3max | 180 | 3.443 | 3.515 | 3.288 | 3.858 | 3.479 |
| gemini31 | 180 | 3.583 | 3.585 | 3.453 | 3.713 | 3.584 |
| human | 90 | 3.144 | 3.042 | 3.090 | 3.112 | 3.093 |

## 12. Condition effect across the full LLM dataset

| Dim | judge | n_pairs | mean Δ (skel_plus_sip − skel_only) | Wilcoxon z | p |
|---|---|---|---|---|---|
| D1_positioning | gpt54 | 540 | -0.333 | -13.06 | 0.0000 |
| D1_positioning | sonnet46 | 540 | -0.365 | -13.34 | 0.0000 |
| D1_positioning | deepseek_v4_pro | 540 | -0.165 | -7.51 | 0.0000 |
| D2_abstraction | gpt54 | 540 | -0.148 | -8.99 | 0.0000 |
| D2_abstraction | sonnet46 | 540 | -0.275 | -12.82 | 0.0000 |
| D2_abstraction | deepseek_v4_pro | 540 | -0.148 | -7.31 | 0.0000 |
| D3_temporal | gpt54 | 540 | -0.041 | -1.94 | 0.0521 |
| D3_temporal | sonnet46 | 540 | -0.094 | -5.44 | 0.0000 |
| D3_temporal | deepseek_v4_pro | 540 | -0.063 | -3.91 | 0.0001 |
| D4_framing | gpt54 | 540 | -0.338 | -12.98 | 0.0000 |
| D4_framing | sonnet46 | 540 | -0.299 | -12.58 | 0.0000 |
| D4_framing | deepseek_v4_pro | 540 | -0.178 | -7.13 | 0.0000 |
