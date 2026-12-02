**tab:k16.** Granularity robustness: agreement between article-level metrics computed at K = 8 and K = 16.

| Metric | Spearman ρ (K = 8 vs. 16) |
|---|---|
| Segment mean, valence | 0.993 |
| Segment mean, arousal | 0.989 |
| Segment mean, dominance | 0.977 |
| Variability, valence | 0.747 |
| Variability, arousal | 0.692 |
| Variability, dominance | 0.766 |
| Peak position, valence | 0.626 |
| Peak position, arousal | 0.562 |
| Peak position, dominance | 0.447 |
| Dominant-emotion entropy | 0.905 |

*Note.* n = 78 articles (12 per LLM, split evenly between SO and SIP, plus 6 human articles from six topics), scored at both granularities by GPT-5.4 and Sonnet 4.6. Segment means are not benchmark metrics and are shown as a reference for how stable the underlying scores are.
