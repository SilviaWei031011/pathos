# Generation Evaluation — Dual-judge inter-rater agreement (IRR)

Claude Opus 4.6 vs Gemini 3.1 Pro Preview, paired per article × model × condition (n ≤ 90 per cell).

| task | model | condition | metric | n | pearson | spearman | MAE | kappa |
|---|---|---|---|---|---|---|---|---|
| info_usage | gpt54 | skeleton_only | overall_faithfulness | 90 | 0.683 | 0.5278 | 3.444 |  |
| info_usage | gpt54 | skeleton_plus_sip | overall_faithfulness | 90 | 0.1565 | 0.2237 | 3.178 |  |
| info_usage | gemini31 | skeleton_only | overall_faithfulness | 90 | 0.6701 | 0.4033 | 4.033 |  |
| info_usage | gemini31 | skeleton_plus_sip | overall_faithfulness | 90 | 0.5055 | 0.3394 | 2.0 |  |
| fabrication | gpt54 | skeleton_only | severity_0_to_100 | 90 | 0.5198 | 0.1706 | 10.889 |  |
| fabrication | gpt54 | skeleton_only | fabrication_present(binary) | 90 |  |  |  | 0.3981 |
| fabrication | gpt54 | skeleton_plus_sip | severity_0_to_100 | 90 | 0.7015 | 0.3041 | 8.144 |  |
| fabrication | gpt54 | skeleton_plus_sip | fabrication_present(binary) | 90 |  |  |  | 0.3258 |
| fabrication | gemini31 | skeleton_only | severity_0_to_100 | 90 | 0.5556 | 0.4892 | 12.722 |  |
| fabrication | gemini31 | skeleton_only | fabrication_present(binary) | 90 |  |  |  | 0.0541 |
| fabrication | gemini31 | skeleton_plus_sip | severity_0_to_100 | 90 | 0.7049 | 0.4661 | 9.5 |  |
| fabrication | gemini31 | skeleton_plus_sip | fabrication_present(binary) | 90 |  |  |  | 0.2579 |
| fabrication | opus47 | skeleton_only | severity_0_to_100 | 90 | 0.6941 | 0.6721 | 16.9 |  |
| fabrication | opus47 | skeleton_only | fabrication_present(binary) | 90 |  |  |  | 0.4167 |
| fabrication | opus47 | skeleton_plus_sip | severity_0_to_100 | 90 | 0.6001 | 0.5579 | 14.789 |  |
| fabrication | opus47 | skeleton_plus_sip | fabrication_present(binary) | 90 |  |  |  | 0.4304 |
| fabrication | sonnet46 | skeleton_only | severity_0_to_100 | 90 | 0.6625 | 0.6643 | 19.556 |  |
| fabrication | sonnet46 | skeleton_only | fabrication_present(binary) | 90 |  |  |  | 0.3044 |
| fabrication | sonnet46 | skeleton_plus_sip | severity_0_to_100 | 90 | 0.6257 | 0.6418 | 17.189 |  |
| fabrication | sonnet46 | skeleton_plus_sip | fabrication_present(binary) | 90 |  |  |  | 0.2124 |
| fabrication | deepseek | skeleton_only | severity_0_to_100 | 90 | 0.794 | 0.7657 | 20.056 |  |
| fabrication | deepseek | skeleton_only | fabrication_present(binary) | 90 |  |  |  | 0.0 |
| fabrication | deepseek | skeleton_plus_sip | severity_0_to_100 | 90 | 0.4854 | 0.4563 | 24.789 |  |
| fabrication | deepseek | skeleton_plus_sip | fabrication_present(binary) | 90 |  |  |  | 0.2718 |
| fabrication | qwen3max | skeleton_only | severity_0_to_100 | 90 | 0.5466 | 0.5183 | 20.344 |  |
| fabrication | qwen3max | skeleton_only | fabrication_present(binary) | 90 |  |  |  | 1.0 |
| fabrication | qwen3max | skeleton_plus_sip | severity_0_to_100 | 90 | 0.5703 | 0.55 | 26.211 |  |
| fabrication | qwen3max | skeleton_plus_sip | fabrication_present(binary) | 90 |  |  |  | 1.0 |
| quotation | gpt54 | skeleton_only | preservation_rate | 90 | 0.6737 | 0.6216 | 0.0071 |  |
| quotation | gpt54 | skeleton_plus_sip | preservation_rate | 90 | 0.5748 | 0.5059 | 0.0346 |  |
| quotation | gemini31 | skeleton_only | preservation_rate | 89 | 0.5707 | 0.5257 | 0.0091 |  |
| quotation | gemini31 | skeleton_plus_sip | preservation_rate | 90 | 0.8253 | 0.6643 | 0.0358 |  |

**Interpretation.** For continuous metrics (overall_faithfulness, severity, preservation_rate), pearson and spearman measure monotonic agreement; MAE measures average absolute point distance (0–100 scale for severity/faithfulness, 0–1 for preservation_rate). For the binary fabrication_present flag, Cohen's kappa corrects for chance agreement.

Lead evaluation is single-judge (Claude-only) and has no IRR — see `lead.csv`.