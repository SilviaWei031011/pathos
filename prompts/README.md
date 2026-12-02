# PATHOS prompts

The template files preserve the prompts used in the experiments. Their metadata headers describe their use in the study. See `README.md` at the repository root for runnable entry points.

| Directory | Use |
|---|---|
| `corpus_cleaning/` | Identify non-article content in collected news texts. |
| `extraction/` | Extract an event skeleton and a shared information package (SIP). |
| `extraction_review/` | Review the extracted material against its reference article. |
| `extraction_finalization/` | Apply the reviewed corrections and produce canonical JSON. |
| `generation/` | Generate articles from a skeleton alone (SO) or a skeleton with SIP. `variants/` contains the additional prompt conditions. |
| `generation_evaluation/` | Assess information use, fabrication, quotations, and the lead paragraph. |
| `emotion_dynamics/` | Score segment-level valence, arousal, dominance, and seven emotion categories. |
| `distance_evaluation/` | Apply the twelve-item psychological-distance questionnaire. |

K=8 emotion scoring uses GPT-5.4, Claude Sonnet 4.6, and DeepSeek V4 Pro; the K=16 check retains GPT-5.4 and Claude Sonnet 4.6. The third judge uses the same scoring templates. Ekman-7 outputs are interpreted as continuous category scores rather than calibrated probabilities. The saved prompt wording is unchanged.

The distance evaluation uses the same three judges, with three runs per article and judge. `scale_items.json` defines the twelve items, four dimensions, and reverse-scored items. The repository contains per-run item scores and aggregated scores under `results/distance_evaluation/scores/`, and per-rater emotion scores under `results/emotion_dynamics/llm_judge/`.

The templates also cover corpus preparation and extraction assessment. Placeholders in the templates are filled with the article text, structured inputs, or identifiers appropriate to each stage.
