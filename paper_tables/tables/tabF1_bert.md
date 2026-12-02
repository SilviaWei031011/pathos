**tab:bert.** Cross-method check: dominant-emotion entropy from the LLM raters and from BERT classifiers.

| Source (SO) | Entropy, LLM raters | Gap to human | Entropy, BERT | Gap to human  |
|---|---|---|---|---|
| Human | 0.866 | — | 0.644 | — |
| GPT-5.4 | 0.447 | 0.419 | 0.321 | 0.324 |
| Claude Opus 4.7 | 0.574 | 0.292 | 0.248 | 0.396 |
| Claude Sonnet 4.6 | 0.672 | 0.193 | 0.323 | 0.321 |
| DeepSeek-V3.2 | 0.826 | 0.040 | 0.598 | 0.046 |
| Qwen3-Max | 0.828 | 0.037 | 0.531 | 0.113 |
| Gemini 3.1 Pro | 0.760 | 0.106 | 0.579 | 0.065 |

*Note.* Entropy = mean dominant-emotion entropy (bits) over the 90 articles of each source under Skeleton-Only. BERT = mean of two GoEmotions classifiers (roberta-base-go_emotions and deberta-v3-small-goemotions), 28 classes aggregated to Ekman-7 by the mapping of Table C2. Segment-level Spearman ρ between BERT probabilities and rater scores, n = 9,360: anger 0.55, disgust 0.46, fear 0.73, joy 0.49, sadness 0.78, surprise 0.29, neutral 0.41.
