**tab:sipdyn.** SIP ablation on the Emotion Dynamics track: paired effect sizes.

| Metric | GPT-5.4 | Opus 4.7 | Sonnet 4.6 | Gemini 3.1 Pro | DeepSeek-V3.2 | Qwen3-Max |
|---|---|---|---|---|---|---|
| Dominant-emotion entropy | +0.23 (0.25) | +0.09 (0.64) | +0.03 (0.75) | -0.03 (0.75) | -0.12 (0.64) | +0.14 (0.48) |
| Variability, valence | +0.16 (0.54) | +0.08 (0.89) | +0.27 (0.25) | -0.01 (0.75) | -0.05 (0.48) | -0.11 (0.48) |
| Variability, arousal | +0.16 (0.45) | +0.05 (0.94) | +0.06 (0.73) | +0.11 (0.64) | +0.16 (0.27) | -0.03 (0.69) |
| Variability, dominance | +0.18 (0.46) | +0.08 (0.64) | +0.09 (0.64) | -0.30 (0.25) | -0.19 (0.25) | -0.05 (0.75) |
| Peak position, valence | -0.09 (0.69) | +0.08 (0.69) | +0.09 (0.64) | +0.08 (0.69) | -0.13 (0.48) | +0.04 (0.69) |
| Peak position, arousal | +0.20 (0.25) | +0.00 (0.94) | +0.23 (0.25) | +0.09 (0.69) | -0.12 (0.69) | -0.17 (0.45) |
| Peak position, dominance | +0.07 (0.64) | +0.19 (0.29) | +0.24 (0.25) | +0.06 (0.75) | +0.04 (0.70) | +0.23 (0.27) |

*Note.* Cells give d_z (SIP minus SO; positive = higher under SIP) with the Benjamini–Hochberg q in parentheses; 90 article pairs per LLM; paired Wilcoxon. No test is significant; the smallest raw p is 0.007.
