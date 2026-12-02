**tab:main-dynamics.** Emotion Dynamics under Skeleton-Only. Each cell gives the mean of the metric over the 90 articles of a source, with Cohen's d of the LLM against the human articles in parentheses. Bold marks a difference that is significant in the paired test on per-reference differences (q < 0.05). Details are in Table~\reftab:track1.

| Metric | Human | GPT-5.4 | Opus 4.7 | Sonnet 4.6 | Gemini 3.1 Pro | DeepSeek-V3.2 | Qwen3-Max |
|---|---|---|---|---|---|---|---|
| Dominant-emotion entropy | 0.866 | 0.447 (-0.76) | 0.574 (-0.52) | 0.672 (-0.33) | 0.760 (-0.19) | 0.826 (-0.07) | 0.828 (-0.07) |
| Variability, valence | 0.098 | 0.066 (-0.95) | 0.079 (-0.51) | 0.076 (-0.64) | 0.094 (-0.09) | 0.086 (-0.32) | 0.085 (-0.35) |
| Variability, arousal | 0.080 | 0.060 (-0.90) | 0.073 (-0.32) | 0.073 (-0.31) | 0.077 (-0.14) | 0.073 (-0.32) | 0.072 (-0.32) |
| Variability, dominance | 0.092 | 0.071 (-0.69) | 0.085 (-0.22) | 0.086 (-0.17) | 0.108 (+0.43) | 0.095 (+0.08) | 0.092 (-0.00) |
| Peak position, valence | 0.617 | 0.568 (-0.18) | 0.564 (-0.19) | 0.540 (-0.27) | 0.578 (-0.15) | 0.593 (-0.09) | 0.597 (-0.07) |
| Peak position, arousal | 0.468 | 0.339 (-0.44) | 0.365 (-0.34) | 0.301 (-0.57) | 0.368 (-0.33) | 0.392 (-0.25) | 0.408 (-0.19) |
| Peak position, dominance | 0.585 | 0.472 (-0.38) | 0.494 (-0.33) | 0.458 (-0.46) | 0.521 (-0.23) | 0.451 (-0.49) | 0.489 (-0.34) |
