**tab:audit.** Generation quality audit. Top: fabrication for all six models, by condition; each cell gives the value under the Claude Opus 4.6 judge and, after the slash, under the Gemini 3.1 Pro judge. Bottom: the three further tasks for GPT-5.4 and Gemini 3.1 Pro, by condition and judge; column heads give generated model / judge (Opus = Claude Opus 4.6, Gemini = Gemini 3.1 Pro). n = 90 articles per cell. Reference quotes are the direct quotations in the human source article (89–90 articles per cell carry at least one), which the judge compares with the generated article; the SO model never sees the source text, so SO rows are a baseline, and the SIP model sees the quotations only as the paraphrased or, in 15 entries, quoted material described in Appendix~\refapp:A.3. The lead measure counts how many of the six 5W1H elements (who, what, when, where, why, how) the lead states, a measure of the lead's factual completeness; it was scored by a single judge.

| Fabrication | Cond. | GPT-5.4 | Opus 4.7 | Sonnet 4.6 | Gemini 3.1 Pro | DeepSeek-V3.2 | Qwen3-Max |
|---|---|---|---|---|---|---|---|
| Severity (0–100, lower better) | SO | 10.9 / 9.6 | 26.0 / 39.5 | 26.6 / 43.1 | 18.9 / 18.3 | 53.7 / 72.9 | 65.8 / 86.1 |
|  | SIP | 9.2 / 7.4 | 15.3 / 25.7 | 19.2 / 31.3 | 12.5 / 11.7 | 32.4 / 55.1 | 46.9 / 72.2 |
| Present (share of articles) | SO | 0.18 / 0.21 | 0.89 / 0.80 | 0.91 / 0.86 | 0.88 / 0.40 | 1.00 / 0.99 | 1.00 / 1.00 |
|  | SIP | 0.18 / 0.13 | 0.61 / 0.56 | 0.76 / 0.68 | 0.49 / 0.23 | 0.99 / 0.93 | 1.00 / 1.00 |

| Measure | Cond. | GPT-5.4 / Opus | GPT-5.4 / Gemini | Gemini 3.1 Pro / Opus | Gemini 3.1 Pro / Gemini |
|---|---|---|---|---|---|
| Input elements used faithfully (0–100) | SO | 92.6 | 92.7 | 94.3 | 96.7 |
|  | SIP | 95.5 | 94.8 | 96.9 | 97.6 |
| Source quotes preserved verbatim (share) | SO | 0.01 | 0.01 | 0.01 | 0.01 |
|  | SIP | 0.04 | 0.04 | 0.08 | 0.06 |
| Source quotes as indirect speech (share) | SO | 0.24 | 0.40 | 0.24 | 0.38 |
|  | SIP | 0.72 | 0.77 | 0.72 | 0.79 |
| 5W1H elements in lead (of 6; Opus judge only) | SO | 4.53 | — | 4.51 | — |
|  | SIP | 4.50 | — | 4.67 | — |
