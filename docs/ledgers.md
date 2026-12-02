# PATHOS call ledgers

The repository contains the saved API call ledgers of both tracks, request-free attempt records, per-item rationales for the distance track, and the generation and scoring compliance record. This document describes those files. Paths below are relative to the repository root. Paths beginning with `archive_early/` or `archive_working/` refer to the authors' working archives outside this repository.

These files document the evidence we kept, not a complete history of every request sent to a provider. Where a stage was logged at more than one level, the table says which level each file records, so that records from different levels are not added together. Counts distinguish JSONL records, CSV data rows, JSON objects, successful results and failed attempts; CSV counts exclude the header, and line breaks inside quoted fields do not add records.

## Contents and observed coverage

All paths below are relative to the repository root.

| File or group | Records | Observed coverage and status |
| --- | ---: | --- |
| `results/emotion_dynamics/llm_judge/judge_ledger/api_call_ledger.jsonl` | 44,278 JSONL objects | 1,170 article IDs; 44,152 `success`, 126 `api_failure`. Stages: `stage1` 400, `stage1_extended` 600, `stage2_K8` 38,286, `stage3_K16` 4,992. Includes earlier and replacement results. |
| `results/emotion_dynamics/llm_judge/judge_ledger/K16_scoring_attempts_2026-09.jsonl` | 256 JSONL objects | 256 successful first physical attempts; 128 each for `gpt54` and `sonnet46`, divided equally between `vad` and `ekman7`. These calls already occur in the main ledger's K16 stage and must not be added a second time. |
| `results/emotion_dynamics/llm_judge/judge_ledger/decisions.md` | Narrative document | Recorded evaluation decisions and changes; no tabular record count. |
| `results/emotion_dynamics/deepseek_v4_judge/ledger/api_call_ledger.jsonl` | 19,247 JSONL objects | 1,170 article IDs, K8, `deepseek_v4_pro`: 18,720 `success`, 525 `api_failure`, 2 `parse_failure`. |
| `results/emotion_dynamics/deepseek_v4_judge/ledger/failed_calls.jsonl` | 1,095 JSONL objects | Individual failure evidence; `attempt` values 0–4. This is a different recording level from the terminal status rows above. |
| `results/distance_evaluation/logs/may_2026/api_call_log.csv` | 7,030 CSV rows | 1,170 article IDs; 7,017 `ok`, 13 `error`; `gpt54` and `sonnet46`. These are historical returned results, not a count of internal physical retries. |
| `results/distance_evaluation/logs/may_2026/error_log.csv` | 13 CSV rows | Historical error records for 11 article IDs. Do not add these to the corresponding call-log total. |
| `results/distance_evaluation/deepseek_v4_judge/logs/api_call_log.csv` | 3,536 CSV rows | 1,170 article IDs; 3,510 `ok`/`parse_ok=True`, 26 `error`/`parse_ok=False`; `deepseek_v4_pro`. |
| `results/distance_evaluation/deepseek_v4_judge/logs/error_log.csv` | 26 CSV rows | Error records for 11 article IDs. Do not add these to the corresponding call-log total. |
| `results/distance_evaluation/logs/distance_scoring_ledger_2026-09.jsonl` | 405 JSONL objects | 405 saved successes; 135 for each of three judges, 135 for each run. This ledger records successes only, so it cannot establish that there were no physical failures. |
| `results/distance_evaluation/distance_rationales.csv` | 126,360 CSV rows | 10,530 retained judgments × 12 items = 1,170 articles × 3 judges × 3 runs × 12 items. Unique key: `(judge, article_uid, run, item)`. |
| `results/generation_evaluation/judge_ledger/api_call_ledger.jsonl` | 1,735 JSONL objects | The records comprise 1,689 `success`, 6 `transient_error` and 40 `parse_failure` statuses. September contributes 258 records and November contributes 1,477. Task counts are `info_usage` 75, `fabrication` 1,551, `quotation` 73 and `lead` 36. |
| `results/generation_evaluation/attempts_archive/` | 46 JSON objects in 46 files | The archive contains 42 fabrication, 3 information-usage and 1 quotation records, with 6 `transient_error` and 40 `parse_failure` statuses. Each object retains call information, input hashes, outcomes and usage without its request body. These records correspond to attempts in the quality ledger and are not additional final judgments. |
| `results/extraction_review/judge_ledger/api_call_ledger.jsonl` | 18 JSONL objects | 18 successful first physical attempts: 9 articles × `claude` and `gemini`. The combined extraction review covers 43 articles; this attempt ledger covers 9 of them. |
| `results/robustness/compliance_record/generation_lengths.csv` | 1,080 CSV rows | 90 article/event IDs × 6 generation models × 2 conditions. |
| `results/robustness/compliance_record/generation_record.csv` | 6 CSV rows | One summary row per generation model. |
| `results/robustness/compliance_record/scoring_record.csv` | 64 CSV rows | Evidence-based scoring groups across tracks, stages, judges and tasks; blanks retain unavailable evidence. |
| `results/robustness/compliance_record/report.md` | Narrative document | Definitions, observed coverage, limitations and checks. |
| `results/robustness/compliance_record/sources.json` | 1 JSON object | Provenance document containing 18,369 input descriptions and 43,988 check objects, plus generation/scoring details. These nested objects are not call counts. |

The attempt records are grouped by task, judge and article/model/condition identity. The filename identifies the physical attempt. The 46 records occupy 23 directories under `fabrication/`, three files under `info_usage/` and one file under `quotation/`.

## Common field conventions

| Fields | Meaning |
| --- | --- |
| `article_uid` | Composite article identity, including human or generation model/condition prefixes. Preserve the original identifier. |
| `article_id`, `original_article_id` | Context-dependent article/event identity. Distance records use the composite article ID; generation-quality and extraction records use the event ID together with separate model/condition fields. |
| `source`, `model`, `condition`, `topic` | Corpus source, generation model, generation condition, and topic. `model` in the distance CSV is the generation model, not the judge. |
| `judge`, `judge_id`, `judge_model_string`, `actual_model_returned`, `response_model` | Logical judge alias, requested model string, and model reported in the saved response. The aliases and model strings are retained as recorded. |
| `task`, `task_id`, `track`, `stage_subdir`, `segmentation_K` | Evaluation task, processing stage, and number of segments. Separate K8/K16 and calibration/reassessment stages when joining. |
| `segment_idx`, `segment_uid`, `sample_idx`, `run` | Segment identity and repetition identity. Emotion `sample_idx` is not the distance `run` field. |
| `call` | Nested logical-key object; exact keys are listed by ledger below. |
| `status`, `parse_ok`, `parse_failure_stage`, `error`, `error_msg`, `error_type`, `error_class`, `server_error`, `http_status`, `finish_reason` | Retained outcome, parse result, and failure/response diagnostics. An earlier failure does not imply a missing final result. |
| `retry_count`, `physical_attempt`, `attempt` | Source-specific retry or attempt indices. Their starting values and recording levels differ; do not sum them as a universal physical-request count. |
| `timestamp`, `timestamp_utc`, `started_utc`, `ended_utc`, `latency_ms`, `elapsed_seconds` | Recorded times and durations. Only fields explicitly labelled UTC assert that timezone. |
| `input_tokens`, `output_tokens`, `reasoning_tokens`, `usage` | Saved token/accounting metadata. Nested `usage` contents vary by provider and may be empty. |
| `endpoint`, `route`, `temperature`, `reasoning_effort`, `scale_version` | Saved routing, sampling, reasoning and instrument-version settings. |
| `input_sha256`, `prompt_sha256`, `prompt_source_sha256`, `source_article_sha256`, `request_sha256`, `raw_response_sha256`, `parsed_response_sha256`, `sha256` | Content identifiers for the named inputs or saved artifacts. `input_sha256` may be a path-to-hash map. |
| `raw_response_path`, `parsed_response_path`, `path`, `adjudication_note` | Saved artifact references or adjudication reference. Paths alone do not guarantee that an artifact is included in this repository. |
| `corpus_revision`, `raw_contains_redaction_marker` | Recorded corpus revision and whether the saved response contained a redaction marker. |
| `parsed_values`, `parsed`, `response_text`, `response` | These fields contain parsed scores or saved responses. Attempt archives retain response diagnostics and omit the `request` field. |

## Emotion ledgers and score joins

The main emotion JSONL uses the following fields across its records: `actual_model_returned`, `article_uid`, `condition`, `corpus_revision`, `endpoint`, `error`, `input_sha256`, `input_tokens`, `judge_id`, `judge_model_string`, `latency_ms`, `original_article_id`, `output_tokens`, `parsed_values`, `prompt_sha256`, `raw_contains_redaction_marker`, `raw_response_path`, `reasoning_effort`, `reasoning_tokens`, `request_sha256`, `retry_count`, `sample_idx`, `segment_idx`, `segment_uid`, `segmentation_K`, `source`, `source_article_sha256`, `stage_subdir`, `status`, `task_id`, `temperature`, `timestamp_utc`. Fields introduced for later calls can be absent in older records.

The DeepSeek emotion call ledger uses the same core fields, without `corpus_revision`, `endpoint`, `input_sha256`, `raw_contains_redaction_marker`, `request_sha256`, and `source_article_sha256`. Its separate `failed_calls.jsonl` fields are `attempt`, `error`, `error_class`, `judge_id`, `sample_idx`, `segment_uid`, `task_id`, `timestamp_utc`.

The K16 attempt ledger fields are `actual_model_returned`, `call`, `corpus_revision`, `elapsed_seconds`, `endpoint`, `http_status`, `input_sha256`, `judge_model_string`, `parse_failure_stage`, `physical_attempt`, `raw_contains_redaction_marker`, `raw_response_path`, `raw_response_sha256`, `request_sha256`, `started_utc`, `status`, `timestamp_utc`, `usage`. Its `call` object contains `judge`, `track`, `article_id`, `article_uid`, `task`, `segment_idx`, `run`, `sample_idx`.

Join emotion evidence by `(article_uid, segment_idx, judge_id, task_id, sample_idx)` while preserving the stage/K selection and applicable revision. Successful `parsed_values` are the judge-level inputs to downstream tables, not additional article samples. For the released K8 consensus files, `results/emotion_dynamics/llm_judge/consensus_ekman7_K8.csv` and `consensus_vad_K8.csv`, the shared article/segment identifiers connect a consensus row to its contributing judge/task records. `by_source_headline_K8.csv` is an aggregate, not a one-to-one ledger join. Use `segment_uid` to connect DeepSeek failure records to their call records. Repeated logical keys across historical and replacement calls must not be treated as independent final segment scores.

## Distance ledgers, rationales, and score joins

The May CSV pair contains `timestamp`, `article_id`, `source`, `model`, `condition`, `topic`, `judge`, `run`, `scale_version`, `status`, `latency_ms`, `input_tokens`, `output_tokens`, `error_msg`. The DeepSeek CSV pair uses `timestamp_utc` instead of `timestamp` and additionally records `judge_model_string`, `actual_model_returned`, `parse_ok`.

The September JSONL fields are `call`, `path`, `raw_contains_redaction_marker`, `request_sha256`, `response_model`, `sha256`, `status`, `timestamp_utc`, `usage`. Its `call` keys are `judge`, `track`, `article_id`, `article_uid`, `task`, `segment_idx`, `run`; distance `segment_idx` is null.

`distance_rationales.csv` contains:

| Column | Meaning |
| --- | --- |
| `judge` | `gpt54`, `sonnet46`, or `deepseek_v4_pro`. |
| `article_uid` | The retained raw judgment's `article_id`, matching the released score tables' composite `article_id`. |
| `run` | 1, 2, or 3. |
| `item` | Q1 through Q12. |
| `score` | Original integer rating, 1–5, **before reverse scoring**. |
| `rationale` | Original nonempty item rationale from the retained raw judgment. |

The export comes from the 10,530 files in `results/distance_evaluation/raw_judgments/`. The exporter validates file/JSON identity, complete and unique article/judge/run/item coverage, successful parsing, score range, and nonempty rationales before writing. All 126,360 item ratings were checked against the released `results/distance_evaluation/scores/{judge}_all_items.csv` tables. Join on `(judge, article_uid = article_id, run)` and select the column named by `item`. Ledger records join on the same article/judge/run key but may include older or unsuccessful calls.

To reconstruct raw dimension scores, take the median across the three runs for each item and judge, reverse Q2, Q4, Q7 and Q11 using `6 - score`, then average Q1–Q3 for D1, Q4–Q6 for D2, Q7–Q9 for D3, and Q10–Q12 for D4. The final score table contains the resulting judge-specific dimensions and cross-judge aggregates; standardized columns additionally require the analysis standardization step. The exported rationale scores remain unchanged.

## Generation-quality and extraction-review evidence

The generation-quality JSONL fields are `actual_model_returned`, `call`, `corpus_revision`, `elapsed_seconds`, `endpoint`, `error_type`, `finish_reason`, `generation_model`, `http_status`, `input_sha256`, `judge_model_string`, `parsed_response_path`, `parsed_response_sha256`, `physical_attempt`, `prompt_source_sha256`, `raw_contains_redaction_marker`, `raw_response_path`, `raw_response_sha256`, `request_sha256`, `server_error`, `started_utc`, `status`, `timestamp_utc`, `usage`. The nested `call` keys are `article_id`, `model`, `condition`, `task`, `judge`.

Each attempt-archive object contains `call`, `route`, `request_sha256`, `input_sha256`, `physical_attempt`, `started_utc`, `response_model`, `usage`, `finish_reason`, `response_text`, `response`, `parsed`, `status`, `error_type`, `http_status`, `server_error`, `ended_utc`, `elapsed_seconds`, `raw_contains_redaction_marker`. The nested `call` has the same logical key as the quality ledger. The request body is not distributed. The retained `request_sha256` and `input_sha256` identify the request and its inputs. Empty response or parsed fields are not final quality scores.

Join quality evidence to `results/generation_evaluation/per_article_judgments/` by `(article_id, model, condition, task, judge)` and the referenced parsed result. The `aggregates/` tables summarize the retained per-article judgments; the attempt ledger is not their denominator. This ledger covers 258 September records and 1,477 November fabrication records. It does not cover every call associated with the final quality judgments. The November records contain 1,437 successes and 40 parse-failure records. Their recorded token total is 11,794,250, comprising 11,613,806 tokens in successful records and 180,444 in parse-failure records.

The extraction-review JSONL fields are `actual_model_returned`, `adjudication_note`, `article_id`, `elapsed_seconds`, `endpoint`, `finish_reason`, `input_sha256`, `judge_id`, `judge_model_string`, `parsed_response_path`, `parsed_response_sha256`, `physical_attempt`, `raw_contains_redaction_marker`, `raw_response_path`, `raw_response_sha256`, `request_sha256`, `started_utc`, `status`, `timestamp_utc`, `usage`. Join by `(article_id, judge_id)` to the referenced review result and by `article_id` to Data's `results/extraction_review/extraction_quality_review_combined.csv` and adjudication notes. Eighteen call records document reassessments for nine articles; they do not represent the full 43-article combined review.

## Compliance record

`generation_lengths.csv` records `model`, `condition`, `article_id`, `path`, `word_count`, `in_range`. Its key is `(model, condition, article_id)`; it describes the retained generation texts. `in_range` checks the 800–1,500-word target.

`generation_record.csv` has one row per `model`. `first_pass_calls_logged`, `preexisting_skipped`, `first_pass_api_failures`, and `first_pass_failure_types` summarize available first-pass records. `first_drafts_below_800` and `first_drafts_above_1500` count first-draft length departures. `ever_out_of_range_cells` and `ever_out_of_range_direction` summarize model/condition/article cells with any logged nonempty out-of-range content. `retained_not_first_draft` counts observed replacements of nonempty drafts; `retained_regenerated_for_length` concerns length-regeneration batches. `final_out_of_range` describes retained text lengths. `articles_without_attempt_log` means an exact successful-call log for the retained text is unavailable; it is not an inferred failed-call count.

`scoring_record.csv` identifies groups by `track`, `ledger_path`, `judge`, `task`. `logical_calls` counts distinct logical keys within the specified ledger/group; `success` counts its recorded successes. `terminal_failures` and `failure_types` describe failed outer executions, including ones later completed. `attempt_level_failures` and `attempt_failure_types` describe retained unsuccessful physical-attempt evidence. `parse_failures` counts terminal parse failures. `later_completed` counts failed records whose logical key has a later success in the same ledger. `final_records` counts retained successful logical records, with blanks where separate final-file evidence is needed. `missing_fields` reports observed required-field gaps, not an inferred event count. A blank value means that no evidence was retained for that cell; it is not a zero.

`sources.json` contains `generated_at_utc`, `repository_commit_at_run`, `script_path`, `script_sha256`, `input_count`, `inputs`, `checks`, `generation_details`, `scoring_details`. Each input description records `path`, `bytes`, `sha256` and applicable `line_count`, `nonempty_line_count`, `record_count`; each check records `check`, `expected`, `actual`, `passed`. The detail sections retain field definitions, row-level evidence and coverage limitations. The commit/hash fields describe the recorded audit run. The accompanying `report.md` explains those results.

## Archived K=8 status snapshot

A retained 2026-05-11 status snapshot has the following counts. These are snapshot counts, not totals for the released call ledger, and must not be added to the ledger totals above.

| Line | Successful | Failed | Remaining |
|---|---:|---:|---:|
| gpt54/vad | 8,530 | 0 | 830 |
| gpt54/ekman7 | 7,286 | 0 | 2,074 |
| sonnet46/vad | 7,806 | 63 | 1,554 |
| sonnet46/ekman7 | 6,998 | 71 | 2,362 |
| **Total** | **30,620 / 37,440** | **134** | **6,820** |

The `Successful`, `Failed` and `Remaining` columns preserve the snapshot's recorded categories. The call ledger provides the record-level evidence for status and model-route distinctions.

## Integrity

The rows of `CHECKSUMS.csv` whose `package` is `ledgers` cover the files described here; `python3 verify_files.py`, run at the root of the tree, checks them together with the rest of the repository. Keep the directory structure so that score tables, scripts and ledgers share the same relative paths.
