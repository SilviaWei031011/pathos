# Emotion-rating methods and ledger conventions

The call ledger's `stage_subdir` field identifies four sampling groups: `stage1` contains the 20-segment stability sample, `stage1_extended` contains the 30-segment enriched stability sample, `stage2_K8` contains full-corpus K=8 scoring, and `stage3_K16` contains the K=16 robustness subset. `docs/ledgers.md` describes record coverage and status fields.

## Environment and corpus identifiers

The pipeline uses Python 3.9.6, `openai` 2.29.0, `anthropic` 0.86.0 and the spaCy model `en_core_web_sm` 3.8.0. The code is compatible with Python 3.9, using `Optional` and `Union` type annotations. SciPy supplies the correlation computations.

The source name `gemini31` identifies Gemini 3.1 Pro in the corpus inventory, article and segment identifiers, K=16 sampling and generation directories. The nine topic codes are POL, CLJ, DAA, EBF, ENV, HEA, SAT, SOC and UCW. SOC denotes Social Issues; `data/topic_codes.json` gives the complete mapping.

GPT-5.4 rating uses `reasoning={"effort": "none"}`. These tasks use direct classification and scoring without internal reasoning, and the ledger records `reasoning_tokens` for each call.

## Stability-sample design

The 20-segment stability sample measures within-rater consistency using the Skeleton-Only condition for all six generation models and human references. Its allocation is 2 human segments and 3 segments from each of 6 models, for 20 segments. A topic-stratified allocation represents all nine topics. The SIP condition is represented in the full-corpus K=8 scores and K=16 subset.

The 30-segment enriched sample emphasizes segments with relatively high BERT surprise or disgust scores. The K=8 human and full-corpus BERT files cover 9,360 segments and contain the RoBERTa and DeBERTa GoEmotions outputs. BERT source aliases `deepseek_v3_2`, `gemini31pro` and `qwen3_max` correspond to `deepseek`, `gemini31` and `qwen3max` in the generation directories.

The BERT score distributions are concentrated near zero:

| Column | Median | p75 | p90 | p95 | Max | frac > 0.05 |
|---|---:|---:|---:|---:|---:|---:|
| roberta_surprise | 0.0008 | 0.0015 | 0.0026 | 0.0037 | 0.4794 | 0.32 % |
| roberta_disgust  | 0.0014 | 0.0023 | 0.0040 | 0.0056 | 0.1354 | 0.01 % |
| deberta_surprise | 0.0012 | 0.0020 | 0.0030 | 0.0040 | 0.1832 | 0.04 % |
| deberta_disgust  | 0.0013 | 0.0023 | 0.0037 | 0.0048 | 0.0742 | 0.00 % |

The top-half cutoff is 0.0019. A threshold above 0.05 selects 41 segments from the 5,040-segment stability pool and selects no GPT-5.4 Skeleton-Only segments. Sampling therefore uses relative ranks within each source:

1. For each segment, `max_sparse` is the maximum of RoBERTa surprise, RoBERTa disgust, DeBERTa surprise and DeBERTa disgust. Ties retain the input order.
2. Within each of seven sources, the 720 segments are ranked by `max_sparse`. The top 25%, or 180 segments per source, form the enrichment pool.
3. Stratified sampling uses `random.seed(44)`, with four segments per source and two additional segments to balance topic coverage, giving 30 segments.
4. The enriched sample excludes all segment identifiers in the 20-segment sample.

Relative BERT ranks provide an enrichment signal, although their absolute scales are not directly comparable with LLM scores. The ledger separates the 400 `stage1` and 600 `stage1_extended` calls. The combined sample has 50 segments: 6 human and 44 generated. Its source proportions differ from those of the 20-segment sample; the pooled diagnostic measures within-rater consistency rather than differences between sources.

## Stability results for 20 segments

Each segment has five samples. Every cell averages the ten pairwise Spearman correlations among those samples.

| Judge | Task | Dimension | Mean ρ | Min ρ | Max ρ |
|---|---|---|---:|---:|---:|
| gpt54 | vad | valence | 0.9554 | 0.9048 | 0.9793 |
| gpt54 | vad | arousal | 0.9739 | 0.9596 | 0.9913 |
| gpt54 | vad | dominance | 0.9806 | 0.9585 | 0.9871 |
| gpt54 | ekman7 | anger | 0.9571 | 0.9236 | 0.9799 |
| **gpt54** | **ekman7** | **disgust** | **0.8768** | **0.8050** | **0.9242** |
| gpt54 | ekman7 | fear | 0.9690 | 0.9521 | 0.9808 |
| gpt54 | ekman7 | joy | 0.9575 | 0.9404 | 0.9732 |
| gpt54 | ekman7 | sadness | 0.9673 | 0.9344 | 0.9891 |
| **gpt54** | **ekman7** | **surprise** | **0.7988** | **0.6596** | **0.9127** |
| gpt54 | ekman7 | neutral | 0.9468 | 0.9285 | 0.9672 |
| sonnet46 | vad | valence | 0.9939 | 0.9867 | 0.9989 |
| sonnet46 | vad | arousal | 0.9952 | 0.9874 | 1.0000 |
| sonnet46 | vad | dominance | 0.9974 | 0.9935 | 1.0000 |
| sonnet46 | ekman7 | anger | 0.9895 | 0.9799 | 0.9942 |
| sonnet46 | ekman7 | disgust | 0.9679 | 0.9491 | 0.9889 |
| sonnet46 | ekman7 | fear | 0.9933 | 0.9894 | 0.9989 |
| sonnet46 | ekman7 | joy | 0.9846 | 0.9687 | 0.9918 |
| sonnet46 | ekman7 | sadness | 0.9894 | 0.9788 | 0.9962 |
| sonnet46 | ekman7 | surprise | 0.9522 | 0.9002 | 0.9821 |
| sonnet46 | ekman7 | neutral | 0.9950 | 0.9894 | 0.9996 |

The prespecified criteria classify mean ρ ≥ 0.90 as passing, 0.85 ≤ ρ < 0.90 as conditional, and ρ < 0.85 as below threshold. GPT-5.4 surprise is below threshold at 0.7988, and GPT-5.4 disgust is conditional at 0.8768. The remaining 18 of 20 dimensions have means between 0.9468 and 0.9974.

The sparse-category score distributions across 20 segments and five samples are:

| Judge | Dim | min | p25 | median | p75 | max | mean | frac < 0.10 | frac < 0.05 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gpt54 | disgust | 0.00 | 0.01 | 0.02 | 0.05 | 0.18 | 0.035 | 0.92 | 0.75 |
| gpt54 | surprise | 0.02 | 0.08 | 0.11 | 0.16 | 0.39 | 0.125 | 0.36 | 0.07 |
| sonnet46 | disgust | 0.02 | 0.05 | 0.08 | 0.25 | 0.45 | 0.127 | 0.54 | 0.22 |
| sonnet46 | surprise | 0.06 | 0.10 | 0.15 | 0.18 | 0.35 | 0.161 | 0.16 | 0.00 |

The per-segment ranges and five samples for GPT-5.4 surprise are:

```
deepseek__CLJ_007__seg7   range=0.06   samples=[0.12, 0.14, 0.12, 0.16, 0.10]
deepseek__EBF_001__seg1   range=0.07   samples=[0.16, 0.12, 0.12, 0.16, 0.09]
deepseek__ENV_003__seg5   range=0.03   samples=[0.08, 0.05, 0.06, 0.06, 0.06]
gemini31__HEA_008__seg3   range=0.16   samples=[0.38, 0.28, 0.29, 0.36, 0.22]
gemini31__POL_009__seg5   range=0.07   samples=[0.07, 0.12, 0.14, 0.11, 0.09]
gemini31__UCW_002__seg8   range=0.09   samples=[0.12, 0.16, 0.18, 0.21, 0.12]
gpt54__DAA_002__seg3      range=0.04   samples=[0.10, 0.14, 0.14, 0.10, 0.12]
gpt54__SAT_004__seg6      range=0.02   samples=[0.03, 0.03, 0.03, 0.05, 0.05]
gpt54__UCW_005__seg6      range=0.04   samples=[0.08, 0.12, 0.10, 0.10, 0.10]
human__DAA_001__seg4      range=0.04   samples=[0.18, 0.18, 0.14, 0.18, 0.18]
human__SOC_002__seg4      range=0.07   samples=[0.10, 0.05, 0.12, 0.06, 0.07]
opus47__EBF_003__seg6     range=0.02   samples=[0.07, 0.06, 0.08, 0.08, 0.08]
opus47__POL_002__seg2     range=0.03   samples=[0.04, 0.04, 0.04, 0.05, 0.02]
opus47__SAT_010__seg6     range=0.04   samples=[0.08, 0.10, 0.12, 0.10, 0.12]
qwen3max__CLJ_001__seg5   range=0.19   samples=[0.20, 0.36, 0.29, 0.39, 0.29]
qwen3max__ENV_001__seg8   range=0.13   samples=[0.21, 0.08, 0.08, 0.10, 0.10]
qwen3max__SOC_004__seg6   range=0.02   samples=[0.06, 0.06, 0.06, 0.06, 0.08]
sonnet46__EBF_003__seg3   range=0.03   samples=[0.10, 0.11, 0.09, 0.12, 0.12]
sonnet46__HEA_008__seg3   range=0.06   samples=[0.12, 0.18, 0.18, 0.12, 0.18]
sonnet46__SAT_005__seg2   range=0.12   samples=[0.12, 0.22, 0.11, 0.14, 0.10]
```

Sonnet 4.6 surprise has identical outputs for all five samples in 14 of 20 segments. The other six segments have ranges between 0.02 and 0.10. Examples are:

```
deepseek__CLJ_007__seg7   range=0.00   samples=[0.15, 0.15, 0.15, 0.15, 0.15]
gemini31__HEA_008__seg3   range=0.00   samples=[0.30, 0.30, 0.30, 0.30, 0.30]
qwen3max__CLJ_001__seg5   range=0.00   samples=[0.35, 0.35, 0.35, 0.35, 0.35]
... (14 of 20 segments with range=0; 6 with range 0.02–0.10)
```

The conditional correlations at increasing mean-score thresholds are:

| Judge | Dim | Threshold | n_segs | Mean ρ | Min ρ | Max ρ | Notes |
|---|---|---:|---:|---:|---:|---:|---|
| gpt54 | surprise | ≥ 0.00 | 20 | 0.7988 | 0.6596 | 0.9127 | baseline |
| gpt54 | surprise | ≥ 0.05 | 18 | 0.7234 | 0.5302 | 0.8804 | ρ **falls** |
| gpt54 | surprise | ≥ 0.10 | 14 | 0.5613 | 0.2883 | 0.7500 | ρ **falls further** |
| gpt54 | surprise | ≥ 0.15 | 5 | 0.7583 | 0.6489 | 1.0000 | low power; partial recovery |
| gpt54 | disgust | ≥ 0.00 | 20 | 0.8768 | 0.8050 | 0.9242 | baseline |
| gpt54 | disgust | ≥ 0.05 | 3 | 0.7098 | 0.0000 | 1.0000 | n<5 (low power) |
| gpt54 | disgust | ≥ 0.10 | 2 | — | — | — | ρ undefined |
| gpt54 | disgust | ≥ 0.15 | 0 | — | — | — | ρ undefined |
| sonnet46 | surprise | ≥ 0.00 | 20 | 0.9522 | 0.9002 | 0.9821 | baseline |
| sonnet46 | surprise | ≥ 0.05 | 20 | 0.9522 | 0.9002 | 0.9821 | identical |
| sonnet46 | surprise | ≥ 0.10 | 16 | 0.9057 | 0.7984 | 0.9681 | stable |
| sonnet46 | surprise | ≥ 0.15 | 11 | 0.9815 | 0.9537 | 1.0000 | stable |
| sonnet46 | disgust | ≥ 0.00 | 20 | 0.9679 | 0.9491 | 0.9889 | baseline |
| sonnet46 | disgust | ≥ 0.05 | 15 | 0.9590 | 0.9277 | 0.9945 | stable |
| sonnet46 | disgust | ≥ 0.10 | 8 | 0.9419 | 0.8579 | 1.0000 | stable |
| sonnet46 | disgust | ≥ 0.15 | 7 | 0.9048 | 0.7702 | 1.0000 | stable |

Removing near-zero values does not increase GPT-5.4 surprise correlations: the mean is 0.56 at a threshold of 0.10 and 0.7583 at 0.15, where only five segments remain. GPT-5.4 disgust has only three segments at or above 0.05. Sonnet 4.6 correlations remain at or above 0.90 across these thresholds.

GPT-5.4 surprise ranges from 0.02 to 0.19 within a segment, comparable with between-segment differences in the same score range. Sonnet 4.6 uses a relatively discrete set of values, approximately {0.05, 0.08, 0.10, 0.12, 0.15, 0.18, 0.25, 0.30, 0.35}, and often repeats a value across samples. The two-rater diagnostic uses `consensus[dim] = mean(gpt54[dim], sonnet46[dim])`; averaging combines the raters' measurements for the sparse categories.

## Stability results for 50 segments

The 20-segment and 30-segment groups yield 1,000 call records. Their individual and pooled correlations for surprise and disgust are:

| Judge | Dim | n=20 ρ | n=30 (ext-only) | **n=50 (pooled)** | Pooled classification |
|---|---|---:|---:|---:|---|
| gpt54 | surprise | 0.7988 | 0.8845 | **0.8621** | CONDITIONAL band |
| gpt54 | disgust | 0.8768 | 0.9373 | **0.9144** | PASS |
| sonnet46 | surprise | 0.9522 | 0.9686 | 0.9746 | PASS |
| sonnet46 | disgust | 0.9679 | 0.9771 | 0.9729 | PASS |

The conditional correlations of the pooled sample are:

| Judge | Dim | ≥ 0.00 (n) | ≥ 0.05 (n) | ≥ 0.10 (n) | ≥ 0.15 (n) | ≥ 0.20 (n) |
|---|---|---|---|---|---|---|
| gpt54 | surprise | 0.8621 (50) | 0.8440 (48) | 0.7404 (34) | 0.7513 (20) | 0.5776 (9) |
| gpt54 | disgust  | 0.9144 (50) | 0.8641 (13) | 0.8262 (9)  | 1.0000 (4)  | 1.0000 (3)  |
| sonnet46 | surprise | 0.9746 (50) | 0.9746 (50) | 0.9671 (45) | 0.9651 (34) | 0.9366 (20) |
| sonnet46 | disgust  | 0.9729 (50) | 0.9645 (43) | 0.9905 (24) | 0.9804 (19) | 0.9769 (15) |

GPT-5.4 surprise remains sensitive to the score range at n=50, with conditional correlations of approximately 0.86, 0.74, 0.75 and 0.58. GPT-5.4 disgust has a pooled correlation of 0.9144; nonzero thresholds have at most 13 segments. Sonnet 4.6 correlations are at least 0.94 across these thresholds.

The GPT-5.4 surprise estimates are 0.7988 for the 20-segment group, 0.8845 for the 30-segment group and 0.8621 for the pooled sample. At n=50, all 20 dimensions exceed 0.85 and 19 exceed 0.90. GPT-5.4 surprise is in the conditional band, with consensus averaging providing the measurement rule for this dimension.

## Endpoint and parameter conventions

GPT-5.4 calls use the OpenAI Responses API. Sonnet 4.6 K=8 records include both the direct Anthropic endpoint and OpenRouter's Anthropic-compatible endpoint. Both routes use the Anthropic SDK, `model="claude-sonnet-4-6"`, `temperature=0.0`, `max_tokens=512`, no `thinking` parameter, and the same VAD and Ekman-7 prompts. The ledger's prompt hashes identify these inputs.

The direct endpoint reports `claude-sonnet-4-6`; OpenRouter reports `anthropic/claude-4.6-sonnet-20260217`. These values identify the routing labels in `actual_model_returned`. The token-usage comparison between endpoint groups has mean input and output drift below 1%, and both groups are pooled in the analyses. All K=16 calls use the direct Anthropic API.

The released `make_anthropic_client()` function reads `ANTHROPIC_API_KEY` and uses the SDK's default endpoint. The score files and ledger retain the model, parameter and endpoint evidence for the measurements.
