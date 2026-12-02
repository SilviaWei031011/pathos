PATHOS: HUMAN VALIDATION MATERIALS AND RESULTS

This folder contains the annotation instruments, task metadata, de-identified participant responses, recomputed statistics, and the script that reproduces those statistics. The seven annotators appear only as P01–P07. The release contains 448 completed participant-task submissions and 1,572 individual judgment records. No participant identities, timestamps, or interface-display logs are included.

Contents

annotation_instruments.txt contains the scientific instructions, dimension descriptions, and response questions in English, with administrative and identifying details omitted. instructions_zh.md contains the participant instructions and judgment criteria in Chinese.

responses_P01-P07.csv contains one participant-task-judgment record per row:
- participant: de-identified annotator code P01–P07.
- experiment: instrument order, 1–4 (RDP, SIP, ARP, and EDG).
- task_id: task identifier joined to allocation.csv and task_mapping.csv.
- judgment: D1–D4, higher_arousal, richer_emotion, or ai_impression.
- displayed_answer: the selected A/B side in that participant's material.
- canonical_answer: the selection converted to the mapping's canonical A/B sides.
- expected_canonical: the directional prediction on canonical sides; blank for AI-impression judgments and machine ties.
- agrees_with_expected: 1 for agreement, 0 for disagreement, and blank when no directional prediction exists.
- ai_use_check: the participant's independent-judgment confirmation category. All released records use independent_confirmed.

expectations.csv has task_id, judgment, and expected_canonical. Its 393 rows define the task-level expectations; a blank expectation supplies no directional prediction.

allocation.csv has participant, task_id, and sides_swapped. Its 448 rows identify assigned tasks; sides_swapped is 1 when displayed A/B reverses canonical A/B and 0 otherwise. Each of the 112 tasks has four assigned participants.

task_mapping.csv identifies the article or segment on canonical side A/B of each task. It contains identifiers and joins, not article text or excerpt text. Each full-article side occupies one row; each displayed segment occupies one row. The inventory has 52 reader-distance tasks, 15 matched SO–SIP tasks, 17 within-article arousal tasks, and 28 dominant-emotion-category-diversity tasks. These yield 370 mapping rows (104, 30, 68, and 168 respectively).

response_template.csv is the header-only form schema. The released answers use the nine-column schema in responses_P01-P07.csv.

Mapping conventions

- experiment_id follows the annotation instrument's order, from 1 to 4.
- canonical_side is the mapping's A/B convention. allocation.csv records the conversion between displayed and canonical sides.
- article_id and manifest_article_id preserve the source identifiers used in the study materials. reference_article_id identifies the human reference article anchoring the comparison.
- source is human or llm. model and condition use this package's dataset keys; human rows use model=human and condition=na.
- generated_text_path points to a generated article relative to the package root. For human rows, human_source_metadata_path points to data/human_articles/sources.csv; reference_article_id joins its final_id column. Human full texts and excerpt text are not embedded here.
- text_kind distinguishes full_article and excerpt_group. display_excerpt_order is the order within a displayed group. segment_id and original_segment_index identify the original segment; the latter is one-based within the K=8 partition. These three segment fields are blank for full-article tasks.
- linked_comparison_ids and paired_task_ids link the arousal tasks used in the same reference-article comparison. Multiple identifiers are separated with |. The mapping preserves 12 arousal comparisons, including reused human-reference tasks.
- pair_type retains human_llm, human_human, llm_llm, so_sip, or same_article_high_low_regions.
- The model key deepseekchat and generated-text directory deepseek refer to the same generation source.

Recomputing the statistics

From this directory, run:

    python3 recompute_validation_stats.py

Use the NumPy, pandas, and SciPy environment specified by the top-level requirements.txt. The script reads only responses_P01-P07.csv, expectations.csv, allocation.csv, and task_mapping.csv. Referenced article paths remain metadata and are not opened. The script validates the schemas, task assignments, side conversions, expectations, and completeness before writing:

- recomputed/summary_by_study_recomputed.csv: 30 rows of directional statistics, indexed by study, judgment, and pair_type. n_tasks and n_judgments report analysis-unit and judgment counts; agree_n and agree_share report agreement; wilson_low and wilson_high give Wilson 95% intervals; binomial_p is the two-sided exact binomial p-value against 0.5; majority_agree_n and majority_tie_n describe four-rater votes; alpha is nominal Krippendorff alpha.
- recomputed/ai_impression_recomputed.csv: 45 rows of source-identification results and AI/main-judgment cross-tabulations. row_type, metric, study, judgment, pair_type, and comparison_rule identify each estimand. The remaining fields record side/source counts, source accuracy, majority votes, reliability, four-cell cross-tabulations, same/different-choice counts, proportions, intervals, and binomial tests. Blank fields do not apply to that row.

Three or four of four votes form a majority. Machine ties are omitted from directional denominators; nominal alpha retains tied units and treats unassigned raters as missing. Pooled D1–D4 reliability uses task-by-dimension units. Source accuracy is defined only for human–LLM pairs. EDG comparisons against the richer-emotion side and the fewer-emotion side are separate estimands. Intervals are Wilson 95%; p-values are two-sided exact binomial tests against 0.5 at the participant-task-judgment level, without dependence correction.
