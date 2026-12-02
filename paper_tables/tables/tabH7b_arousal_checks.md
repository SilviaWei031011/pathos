**tab:arousalchecks.** Checks on arousal peak position under Skeleton-Only, with the conventions of Table~\reftab:entropychecks. The three share rows give the share of articles whose highest-arousal segment falls in the stated segments. Peak prominence is the highest segment minus the mean of the other seven, the slope is the least-squares slope of arousal on segment index, and the centre of mass is the arousal-weighted mean position of the segments (k/8).

| Measure | Human | GPT-5.4 | Opus 4.7 | Sonnet 4.6 | Gemini 3.1 Pro | DeepSeek-V3.2 | Qwen3-Max |
|---|---|---|---|---|---|---|---|
| Peak position | 0.468 | 0.339* | 0.365* | 0.301* | 0.368* | 0.392 | 0.408 |
| Peak in the first segment (share) | 0.32 | 0.43 | 0.48 | 0.52* | 0.37 | 0.36 | 0.32 |
| Peak in the first two segments (share) | 0.42 | 0.60* | 0.54 | 0.70* | 0.59* | 0.52 | 0.50 |
| Peak in the last two segments (share) | 0.26 | 0.04* | 0.10* | 0.08* | 0.10* | 0.11* | 0.13* |
| Peak prominence | 0.142 | 0.113* | 0.127* | 0.131 | 0.132 | 0.124* | 0.122* |
| Slope of arousal over the segments | -0.008 | -0.008 | -0.011 | -0.014* | -0.011 | -0.011 | -0.010 |
| Centre of mass, raw arousal | 0.555 | 0.553 | 0.551 | 0.547* | 0.551 | 0.552 | 0.553 |
| Centre of mass, above the minimum | 0.521 | 0.504 | 0.496* | 0.478* | 0.505 | 0.503 | 0.504 |
