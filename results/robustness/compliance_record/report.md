# Generation and scoring compliance record

运行时间（UTC）：2026-11-27T18:24:07.203475+00:00。运行基线提交：8ba5d4aac351478d71fe079fa9e94afada365f7e。
脚本：scripts/robustness/compliance_record.py；SHA-256：fbc011eee4d04657c0baf396e65474100580c1d1710be888aa3414df8105e3e3。
结果来自配置所列的存活原始记录；未调用 API、未重跑实验。所有输入文件的路径、SHA-256、物理行数及记录行数（适用时）见 sources.json。

## 定义与计数范围

- 生成格为 model × condition × article_id。词数按 len(text.split())；800–1,500 含端点。无内容的 API 失败不作为短稿。
- first_pass_calls_logged 是首轮日志的外层 Calling／内容尝试数；preexisting_skipped 是首轮日志之前已存在、但没有首轮调用记录的格数。Sonnet/Qwen 的前置 smoke 已在逐格尝试表中，不再计为缺记录的 skip。
- ever_out_of_range_cells 是任一有记录阶段曾超出上下限的唯一格数；ever_out_of_range_direction 区分 above、below。它与首次不合规数量不同。
- retained_not_first_draft 指可确认已有非空稿后来被重写；失败后的首次正文补齐不计为重写。DeepSeek 的 retained_regenerated_for_length 包括长度重跑批次中的成对重写。
- articles_without_attempt_log 按作者确认口径指最终留存正文缺精确成功调用日志，包含日志前既存稿、失败后补齐而未保存成功日志、最终改写／长度重试成功日志缺失。已有失败或初稿记录并不意味着最终成功日志存在。
- 评分 success、terminal_failures 为各自源账本行数，logical_calls 为该行分组内唯一逻辑键；later_completed 是失败行的逻辑键在同一账本有更晚成功记录的条数。
- parse_failures 仅计终态解析失败；逐次解析失败列在 attempt_failure_types。attempt_level_failures 空白表示该来源无逐次尝试记录，不能解释为零失败。最终文件行不推断历史调用成败。
- 历史与现行账本、K16 九月补评与正式账本、失败副本与主表之间有重叠，不跨账本求总调用数。没有展开未单独保存的 SDK 内部 HTTP 重试。

## 生成记录

模型键：gpt54 = GPT-5.4；gemini31 = Gemini 3.1 Pro；deepseek = DeepSeek-V3.2；opus47 = Claude Opus 4.7；sonnet46 = Claude Sonnet 4.6；qwen3max = Qwen3-Max。

| model | first_pass_calls_logged | preexisting_skipped | first_pass_api_failures | first_pass_failure_types | first_drafts_below_800 | first_drafts_above_1500 | ever_out_of_range_cells | ever_out_of_range_direction | retained_not_first_draft | retained_regenerated_for_length | final_out_of_range | articles_without_attempt_log |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gpt54 | 172 | 8 | 1 | HTTP 400 | 0 | 1 | 1 | above | 2 | 1 | 0 | 11 |
| gemini31 | 172 | 8 | 44 | 42 rate limit (HTTP 429), 2 empty response | 2 | 0 | 2 | below | 2 | 2 | 0 | 11 |
| deepseek | 172 | 8 | 1 | connection | 22 | 0 | 25 | below | 43 | 43 | 0 | 8 |
| opus47 | 180 | 0 | 0 |  | 0 | 0 | 0 |  | 0 | 0 | 0 | 0 |
| sonnet46 | 180 | 0 | 0 |  | 0 | 0 | 0 |  | 0 | 0 | 0 | 0 |
| qwen3max | 180 | 0 | 0 |  | 0 | 0 | 0 |  | 0 | 0 | 0 | 0 |

现行正文共 1080 篇，最小 801 词、最大 1458 词；范围外 0 篇。逐篇路径与词数见 generation_lengths.csv。

### 30 格最终成功日志缺口

| model | article_id | condition | missing_type | last_logged_words | retained_words | source |
| --- | --- | --- | --- | --- | --- | --- |
| gpt54 | EBF_001 | skeleton_only | 日志前已存在（SKIP）；无精确最终成功日志 |  | 1129 | archive_early/run_logs/final90_gpt54_generation_20260321_004146.log；首轮行 311 |
| gpt54 | EBF_001 | skeleton_plus_sip | 日志前已存在（SKIP）；无精确最终成功日志 |  | 1196 | archive_early/run_logs/final90_gpt54_generation_20260321_004146.log；首轮行 312 |
| gpt54 | HEA_001 | skeleton_only | 日志前已存在（SKIP）；无精确最终成功日志 |  | 1226 | archive_early/run_logs/final90_gpt54_generation_20260321_004146.log；首轮行 16 |
| gpt54 | HEA_001 | skeleton_plus_sip | 日志前已存在（SKIP）；无精确最终成功日志 |  | 1189 | archive_early/run_logs/final90_gpt54_generation_20260321_004146.log；首轮行 17 |
| gpt54 | POL_001 | skeleton_only | 日志前已存在（SKIP）；无精确最终成功日志 |  | 1240 | archive_early/run_logs/final90_gpt54_generation_20260321_004146.log；首轮行 114 |
| gpt54 | POL_001 | skeleton_plus_sip | 日志前已存在（SKIP）；无精确最终成功日志 |  | 1204 | archive_early/run_logs/final90_gpt54_generation_20260321_004146.log；首轮行 115 |
| gpt54 | POL_005 | skeleton_only | API 失败后正文补齐；缺最终成功日志 |  | 1107 | archive_early/run_logs/final90_gpt54_generation_20260321_004146.log；首轮行 152 |
| gpt54 | UCW_001 | skeleton_only | 日志前已存在（SKIP）；无精确最终成功日志 |  | 1230 | archive_early/run_logs/final90_gpt54_generation_20260321_004146.log；首轮行 809 |
| gpt54 | UCW_001 | skeleton_plus_sip | 日志前已存在（SKIP）；无精确最终成功日志 |  | 1419 | archive_early/run_logs/final90_gpt54_generation_20260321_004146.log；首轮行 810 |
| gpt54 | UCW_004 | skeleton_only | 合格初稿被改写；缺改写成功日志 | 1301 | 1255 | archive_early/run_logs/final90_gpt54_generation_20260321_004146.log; archive_early/run_logs/generation_word_counts.csv; archive_early/run_logs/gpt54_rerun_out_of_range_articles.txt; data/generations/skeleton_only/gpt54/UCW_004.txt；首轮行 837 |
| gpt54 | UCW_004 | skeleton_plus_sip | 长度重试终稿；缺重试成功日志 | 1520 | 1349 | archive_early/run_logs/final90_gpt54_generation_20260321_004146.log; archive_early/run_logs/generation_word_counts.csv; archive_early/run_logs/gpt54_rerun_out_of_range_articles.txt; data/generations/skeleton_plus_sip/gpt54/UCW_004.txt；首轮行 839 |
| gemini31 | EBF_001 | skeleton_only | 日志前已存在（SKIP）；无精确最终成功日志 |  | 943 | archive_early/run_logs/final90_gemini31_generation_20260321_170237.log; archive_early/run_logs/gemini31_rerun_missing_20260326_192550.log；首轮行 344 |
| gemini31 | EBF_001 | skeleton_plus_sip | 日志前已存在（SKIP）；无精确最终成功日志 |  | 1191 | archive_early/run_logs/final90_gemini31_generation_20260321_170237.log; archive_early/run_logs/gemini31_rerun_missing_20260326_192550.log；首轮行 345 |
| gemini31 | EBF_003 | skeleton_plus_sip | 长度重试终稿；缺重试成功日志 | 351 | 1037 | archive_early/run_logs/final90_gemini31_generation_20260321_170237.log; archive_early/run_logs/gemini31_rerun_missing_20260326_192550.log; archive_early/run_logs/generation_word_counts.csv; archive_early/run_logs/gemini31_rerun_out_of_range_articles.txt; data/generations/skeleton_plus_sip/gemini31/EBF_003.txt；首轮行 364 |
| gemini31 | HEA_001 | skeleton_only | 日志前已存在（SKIP）；无精确最终成功日志 |  | 840 | archive_early/run_logs/final90_gemini31_generation_20260321_170237.log; archive_early/run_logs/gemini31_rerun_missing_20260326_192550.log；首轮行 17 |
| gemini31 | HEA_001 | skeleton_plus_sip | 日志前已存在（SKIP）；无精确最终成功日志 |  | 1000 | archive_early/run_logs/final90_gemini31_generation_20260321_170237.log; archive_early/run_logs/gemini31_rerun_missing_20260326_192550.log；首轮行 18 |
| gemini31 | POL_001 | skeleton_only | 日志前已存在（SKIP）；无精确最终成功日志 |  | 956 | archive_early/run_logs/final90_gemini31_generation_20260321_170237.log; archive_early/run_logs/gemini31_rerun_missing_20260326_192550.log；首轮行 147 |
| gemini31 | POL_001 | skeleton_plus_sip | 日志前已存在（SKIP）；无精确最终成功日志 |  | 1061 | archive_early/run_logs/final90_gemini31_generation_20260321_170237.log; archive_early/run_logs/gemini31_rerun_missing_20260326_192550.log；首轮行 148 |
| gemini31 | SAT_001 | skeleton_plus_sip | API 失败后正文补齐；缺最终成功日志 |  | 1147 | archive_early/run_logs/final90_gemini31_generation_20260321_170237.log; archive_early/run_logs/gemini31_rerun_missing_20260326_192550.log；首轮行 661 |
| gemini31 | UCW_001 | skeleton_only | 日志前已存在（SKIP）；无精确最终成功日志 |  | 1006 | archive_early/run_logs/final90_gemini31_generation_20260321_170237.log; archive_early/run_logs/gemini31_rerun_missing_20260326_192550.log；首轮行 886 |
| gemini31 | UCW_001 | skeleton_plus_sip | 日志前已存在（SKIP）；无精确最终成功日志 |  | 1004 | archive_early/run_logs/final90_gemini31_generation_20260321_170237.log; archive_early/run_logs/gemini31_rerun_missing_20260326_192550.log；首轮行 887 |
| gemini31 | UCW_002 | skeleton_only | 长度重试终稿；缺重试成功日志 | 791 | 892 | archive_early/run_logs/final90_gemini31_generation_20260321_170237.log; archive_early/run_logs/gemini31_rerun_missing_20260326_192550.log; archive_early/run_logs/generation_word_counts.csv; archive_early/run_logs/gemini31_rerun_out_of_range_articles.txt; data/generations/skeleton_only/gemini31/UCW_002.txt；首轮行 894 |
| deepseek | EBF_001 | skeleton_only | 日志前已存在（SKIP）；无精确最终成功日志 |  | 948 | archive_early/run_logs/final90_deepseekchat_generation_20260416_014142.log；首轮行 313 |
| deepseek | EBF_001 | skeleton_plus_sip | 日志前已存在（SKIP）；无精确最终成功日志 |  | 950 | archive_early/run_logs/final90_deepseekchat_generation_20260416_014142.log；首轮行 314 |
| deepseek | HEA_001 | skeleton_only | 日志前已存在（SKIP）；无精确最终成功日志 |  | 807 | archive_early/run_logs/final90_deepseekchat_generation_20260416_014142.log；首轮行 17 |
| deepseek | HEA_001 | skeleton_plus_sip | 日志前已存在（SKIP）；无精确最终成功日志 |  | 1077 | archive_early/run_logs/final90_deepseekchat_generation_20260416_014142.log；首轮行 18 |
| deepseek | POL_001 | skeleton_only | 日志前已存在（SKIP）；无精确最终成功日志 |  | 882 | archive_early/run_logs/final90_deepseekchat_generation_20260416_014142.log；首轮行 115 |
| deepseek | POL_001 | skeleton_plus_sip | 日志前已存在（SKIP）；无精确最终成功日志 |  | 907 | archive_early/run_logs/final90_deepseekchat_generation_20260416_014142.log；首轮行 116 |
| deepseek | UCW_001 | skeleton_only | 日志前已存在（SKIP）；无精确最终成功日志 |  | 870 | archive_early/run_logs/final90_deepseekchat_generation_20260416_014142.log；首轮行 810 |
| deepseek | UCW_001 | skeleton_plus_sip | 日志前已存在（SKIP）；无精确最终成功日志 |  | 819 | archive_early/run_logs/final90_deepseekchat_generation_20260416_014142.log；首轮行 811 |

上述集合由原始 SKIP／成功／失败事件与当前正文词数重建。日志词数相符仅表示可见记录的词数相符，不等于保存了原始响应的完整字节证据。

### 生成表逐列来源

| model | columns | source_files |
| --- | --- | --- |
| gpt54 | first_pass_calls_logged, preexisting_skipped, first_pass_api_failures, first_pass_failure_types, first_drafts_below_800, first_drafts_above_1500 | archive_early/run_logs/final90_gpt54_generation_20260321_004146.log |
| gpt54 | ever_out_of_range_cells, ever_out_of_range_direction | archive_early/run_logs/final90_gpt54_generation_20260321_004146.log; archive_early/run_logs/gpt54_rerun_out_of_range_articles.txt; archive_early/run_logs/generation_out_of_range.csv; archive_early/run_logs/generation_word_counts.csv |
| gpt54 | retained_not_first_draft, retained_regenerated_for_length, articles_without_attempt_log | archive_early/run_logs/final90_gpt54_generation_20260321_004146.log; archive_early/run_logs/gpt54_rerun_out_of_range_articles.txt; archive_early/run_logs/generation_out_of_range.csv; archive_early/run_logs/generation_word_counts.csv; data/generations/skeleton_only/gpt54; data/generations/skeleton_plus_sip/gpt54 |
| gpt54 | final_out_of_range | data/generations/skeleton_only/gpt54; data/generations/skeleton_plus_sip/gpt54 |
| gemini31 | first_pass_calls_logged, preexisting_skipped, first_pass_api_failures, first_pass_failure_types, first_drafts_below_800, first_drafts_above_1500 | archive_early/run_logs/final90_gemini31_generation_20260321_170237.log |
| gemini31 | ever_out_of_range_cells, ever_out_of_range_direction | archive_early/run_logs/final90_gemini31_generation_20260321_170237.log; archive_early/run_logs/gemini31_rerun_missing_20260326_192550.log; archive_early/run_logs/gemini31_rerun_out_of_range_articles.txt; archive_early/run_logs/generation_out_of_range.csv; archive_early/run_logs/generation_word_counts.csv |
| gemini31 | retained_not_first_draft, retained_regenerated_for_length, articles_without_attempt_log | archive_early/run_logs/final90_gemini31_generation_20260321_170237.log; archive_early/run_logs/gemini31_rerun_missing_20260326_192550.log; archive_early/run_logs/gemini31_rerun_out_of_range_articles.txt; archive_early/run_logs/generation_out_of_range.csv; archive_early/run_logs/generation_word_counts.csv; data/generations/skeleton_only/gemini31; data/generations/skeleton_plus_sip/gemini31 |
| gemini31 | final_out_of_range | data/generations/skeleton_only/gemini31; data/generations/skeleton_plus_sip/gemini31 |
| deepseek | first_pass_calls_logged, preexisting_skipped, first_pass_api_failures, first_pass_failure_types, first_drafts_below_800, first_drafts_above_1500 | archive_early/run_logs/final90_deepseekchat_generation_20260416_014142.log |
| deepseek | ever_out_of_range_cells, ever_out_of_range_direction | archive_early/run_logs/final90_deepseekchat_generation_20260416_014142.log; archive_early/run_logs/deepseekchat_rerun_out_of_range_20260416_093053.log; archive_early/run_logs/deepseekchat_rerun_round2_20260416_101148.log; archive_early/run_logs/deepseekchat_retry_tracking.csv |
| deepseek | retained_not_first_draft, retained_regenerated_for_length, articles_without_attempt_log | archive_early/run_logs/final90_deepseekchat_generation_20260416_014142.log; archive_early/run_logs/deepseekchat_rerun_out_of_range_20260416_093053.log; archive_early/run_logs/deepseekchat_rerun_round2_20260416_101148.log; archive_early/run_logs/deepseekchat_retry_tracking.csv; data/generations/skeleton_only/deepseek; data/generations/skeleton_plus_sip/deepseek |
| deepseek | final_out_of_range | data/generations/skeleton_only/deepseek; data/generations/skeleton_plus_sip/deepseek |
| opus47 | first_pass_calls_logged, preexisting_skipped, first_pass_api_failures, first_pass_failure_types, first_drafts_below_800, first_drafts_above_1500, ever_out_of_range_cells, ever_out_of_range_direction, retained_not_first_draft, retained_regenerated_for_length, final_out_of_range, articles_without_attempt_log | archive_early/logs/opus47_run_2026-04-23_02-30-27/per_article/*.jsonl; data/generations/skeleton_only/opus47; data/generations/skeleton_plus_sip/opus47 |
| sonnet46 | first_pass_calls_logged, preexisting_skipped, first_pass_api_failures, first_pass_failure_types, first_drafts_below_800, first_drafts_above_1500, ever_out_of_range_cells, ever_out_of_range_direction, retained_not_first_draft, retained_regenerated_for_length, final_out_of_range, articles_without_attempt_log | archive_early/logs/sonnet46_run_20260423T023132/retry_tracking.csv; archive_early/logs/sonnet46_run_20260423T023132/events.log; data/generations/skeleton_only/sonnet46; data/generations/skeleton_plus_sip/sonnet46 |
| qwen3max | first_pass_calls_logged, preexisting_skipped, first_pass_api_failures, first_pass_failure_types, first_drafts_below_800, first_drafts_above_1500, ever_out_of_range_cells, ever_out_of_range_direction, retained_not_first_draft, retained_regenerated_for_length, final_out_of_range, articles_without_attempt_log | archive_early/logs/qwen3max_run_20260425T020645/per_article/*.jsonl; data/generations/skeleton_only/qwen3max; data/generations/skeleton_plus_sip/qwen3max |

目录或通配符表示的输入文件在 sources.json 中逐文件列出指纹与行数。

## 评分记录

| track | judge | task | logical_calls | success | terminal_failures | failure_types | attempt_level_failures | attempt_failure_types | parse_failures | later_completed | final_records | missing_fields |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| emotion/emotion_current/stage1 | gpt54 | ekman7 | 100 | 100 | 0 | {} |  |  | 0 | 0 | 100 | 0 |
| emotion/emotion_current/stage1 | gpt54 | vad | 100 | 100 | 0 | {} |  |  | 0 | 0 | 100 | 0 |
| emotion/emotion_current/stage1 | sonnet46 | ekman7 | 100 | 100 | 0 | {} |  |  | 0 | 0 | 100 | 0 |
| emotion/emotion_current/stage1 | sonnet46 | vad | 100 | 100 | 0 | {} |  |  | 0 | 0 | 100 | 0 |
| emotion/emotion_current/stage1_extended | gpt54 | ekman7 | 150 | 150 | 0 | {} |  |  | 0 | 0 | 150 | 0 |
| emotion/emotion_current/stage1_extended | gpt54 | vad | 150 | 150 | 0 | {} |  |  | 0 | 0 | 150 | 0 |
| emotion/emotion_current/stage1_extended | sonnet46 | ekman7 | 150 | 150 | 0 | {} |  |  | 0 | 0 | 150 | 0 |
| emotion/emotion_current/stage1_extended | sonnet46 | vad | 150 | 150 | 0 | {} |  |  | 0 | 0 | 150 | 0 |
| emotion/emotion_current/stage2_K8 | deepseek_v4_pro | ekman7 | 360 | 360 | 0 | {} |  |  | 0 | 0 | 360 | 0 |
| emotion/emotion_current/stage2_K8 | deepseek_v4_pro | vad | 360 | 360 | 0 | {} |  |  | 0 | 0 | 360 | 0 |
| emotion/emotion_current/stage2_K8 | gpt54 | ekman7 | 9360 | 9360 | 0 | {} |  |  | 0 | 0 | 9360 | 0 |
| emotion/emotion_current/stage2_K8 | gpt54 | vad | 9360 | 9360 | 0 | {} |  |  | 0 | 0 | 9360 | 0 |
| emotion/emotion_current/stage2_K8 | sonnet46 | ekman7 | 9360 | 9360 | 63 | {"BadRequestError (HTTP 400)": 63} |  |  | 0 | 63 | 9360 | 0 |
| emotion/emotion_current/stage2_K8 | sonnet46 | vad | 9360 | 9360 | 63 | {"BadRequestError (HTTP 400)": 63} |  |  | 0 | 63 | 9360 | 0 |
| emotion/emotion_current/stage3_K16 | gpt54 | ekman7 | 1248 | 1248 | 0 | {} |  |  | 0 | 0 | 1248 | 0 |
| emotion/emotion_current/stage3_K16 | gpt54 | vad | 1248 | 1248 | 0 | {} |  |  | 0 | 0 | 1248 | 0 |
| emotion/emotion_current/stage3_K16 | sonnet46 | ekman7 | 1248 | 1248 | 0 | {} |  |  | 0 | 0 | 1248 | 0 |
| emotion/emotion_current/stage3_K16 | sonnet46 | vad | 1248 | 1248 | 0 | {} |  |  | 0 | 0 | 1248 | 0 |
| emotion/emotion_deepseek_july/all | deepseek_v4_pro | ekman7 | 9360 | 9360 | 66 | {"APIStatusError (HTTP 402)": 64, "ValidationError": 2} | 355 | {"APIConnectionError": 9, "APIStatusError (HTTP 402)": 324, "APITimeoutError": 12, "ValidationError": 10} | 2 | 66 | 9360 | 0 |
| emotion/emotion_deepseek_july/all | deepseek_v4_pro | vad | 9360 | 9360 | 461 | {"APIStatusError (HTTP 402)": 461} | 740 | {"APIConnectionError": 6, "APIStatusError (HTTP 402)": 721, "APITimeoutError": 12, "ValidationError": 1} | 0 | 461 | 9360 | 0 |
| emotion/emotion_may/all | gpt54 | ekman7 | 10858 | 10858 | 0 | {} | 0 | {} | 0 | 0 | 10858 | 0 |
| emotion/emotion_may/all | gpt54 | vad | 10858 | 10858 | 0 | {} | 0 | {} | 0 | 0 | 10858 | 0 |
| emotion/emotion_may/all | sonnet46 | ekman7 | 10858 | 10858 | 71 | {"BadRequestError (HTTP 400)": 71} | 390 | {"BadRequestError (HTTP 400)": 387, "InternalServerError (HTTP 500)": 3} | 0 | 71 | 10858 | 0 |
| emotion/emotion_may/all | sonnet46 | vad | 10858 | 10858 | 63 | {"BadRequestError (HTTP 400)": 63} | 356 | {"BadRequestError (HTTP 400)": 351, "InternalServerError (HTTP 500)": 5} | 0 | 63 | 10858 | 0 |
| emotion/K16_september_attempts | gpt54 | ekman7 | 64 | 64 | 0 | {} | 0 | {} | 0 | 0 | 64 | 0 |
| emotion/K16_september_attempts | gpt54 | vad | 64 | 64 | 0 | {} | 0 | {} | 0 | 0 | 64 | 0 |
| emotion/K16_september_attempts | sonnet46 | ekman7 | 64 | 64 | 0 | {} | 0 | {} | 0 | 0 | 64 | 0 |
| emotion/K16_september_attempts | sonnet46 | vad | 64 | 64 | 0 | {} | 0 | {} | 0 | 0 | 64 | 0 |
| distance/distance_may | gpt54 | run1 | 1170 | 1170 | 2 | {"APIConnectionError": 2} |  |  | 0 | 2 |  | 0 |
| distance/distance_may | gpt54 | run2 | 1170 | 1170 | 0 | {} |  |  | 0 | 0 |  | 0 |
| distance/distance_may | gpt54 | run3 | 1170 | 1170 | 2 | {"APIConnectionError": 2} |  |  | 0 | 2 |  | 0 |
| distance/distance_may | sonnet46 | run1 | 1170 | 1169 | 3 | {"APIConnectionError": 2, "JSONDecodeError": 1} |  |  | 1 | 2 |  | 0 |
| distance/distance_may | sonnet46 | run2 | 1170 | 1169 | 2 | {"APIConnectionError": 1, "JSONDecodeError": 1} |  |  | 1 | 1 |  | 0 |
| distance/distance_may | sonnet46 | run3 | 1170 | 1169 | 4 | {"APIConnectionError": 3, "JSONDecodeError": 1} |  |  | 1 | 3 |  | 0 |
| distance/distance_deepseek_july | deepseek_v4_pro | run1 | 1170 | 1170 | 10 | {"APIConnectionError": 2, "APIStatusError (HTTP 402)": 8} |  |  | 0 | 10 |  | 0 |
| distance/distance_deepseek_july | deepseek_v4_pro | run2 | 1170 | 1170 | 8 | {"APIStatusError (HTTP 402)": 8} |  |  | 0 | 8 |  | 0 |
| distance/distance_deepseek_july | deepseek_v4_pro | run3 | 1170 | 1170 | 8 | {"APIStatusError (HTTP 402)": 8} |  |  | 0 | 8 |  | 0 |
| distance/september_success_ledger | deepseek_v4_pro | run1 | 45 | 45 | 0 | {} |  |  |  | 0 | 45 | 0 |
| distance/september_success_ledger | deepseek_v4_pro | run2 | 45 | 45 | 0 | {} |  |  |  | 0 | 45 | 0 |
| distance/september_success_ledger | deepseek_v4_pro | run3 | 45 | 45 | 0 | {} |  |  |  | 0 | 45 | 0 |
| distance/september_success_ledger | gpt54 | run1 | 45 | 45 | 0 | {} |  |  |  | 0 | 45 | 0 |
| distance/september_success_ledger | gpt54 | run2 | 45 | 45 | 0 | {} |  |  |  | 0 | 45 | 0 |
| distance/september_success_ledger | gpt54 | run3 | 45 | 45 | 0 | {} |  |  |  | 0 | 45 | 0 |
| distance/september_success_ledger | sonnet46 | run1 | 45 | 45 | 0 | {} |  |  |  | 0 | 45 | 0 |
| distance/september_success_ledger | sonnet46 | run2 | 45 | 45 | 0 | {} |  |  |  | 0 | 45 | 0 |
| distance/september_success_ledger | sonnet46 | run3 | 45 | 45 | 0 | {} |  |  |  | 0 | 45 | 0 |
| distance/final_retained_raw | deepseek_v4_pro | run1 | 1170 |  |  |  |  |  |  |  | 1170 | 0 |
| distance/final_retained_raw | deepseek_v4_pro | run2 | 1170 |  |  |  |  |  |  |  | 1170 | 0 |
| distance/final_retained_raw | deepseek_v4_pro | run3 | 1170 |  |  |  |  |  |  |  | 1170 | 0 |
| distance/final_retained_raw | gpt54 | run1 | 1170 |  |  |  |  |  |  |  | 1170 | 0 |
| distance/final_retained_raw | gpt54 | run2 | 1170 |  |  |  |  |  |  |  | 1170 | 0 |
| distance/final_retained_raw | gpt54 | run3 | 1170 |  |  |  |  |  |  |  | 1170 | 0 |
| distance/final_retained_raw | sonnet46 | run1 | 1170 |  |  |  |  |  |  |  | 1170 | 0 |
| distance/final_retained_raw | sonnet46 | run2 | 1170 |  |  |  |  |  |  |  | 1170 | 0 |
| distance/final_retained_raw | sonnet46 | run3 | 1170 |  |  |  |  |  |  |  | 1170 | 0 |
| generation_quality/recorded_attempts | claude | fabrication | 756 | 753 | 31 | {"ValueError": 31} | 31 | {"ValueError": 31} | 31 | 16 | 1080 | 0 |
| generation_quality/september_attempts | claude | info_usage | 36 | 36 | 0 | {} | 0 | {} | 0 | 0 | 360 | 0 |
| generation_quality/september_attempts | claude | lead | 36 | 36 | 0 | {} | 0 | {} | 0 | 0 | 360 | 0 |
| generation_quality/september_attempts | claude | quotation | 36 | 36 | 0 | {} | 0 | {} | 0 | 0 | 360 | 0 |
| generation_quality/recorded_attempts | gemini | fabrication | 756 | 756 | 9 | {"ValueError": 9} | 11 | {"TooManyRequests (HTTP 429)": 2, "ValueError": 9} | 9 | 11 | 1080 | 0 |
| generation_quality/september_attempts | gemini | info_usage | 36 | 36 | 0 | {} | 3 | {"TooManyRequests (HTTP 429)": 3} | 0 | 3 | 360 | 0 |
| generation_quality/september_attempts | gemini | quotation | 36 | 36 | 0 | {} | 1 | {"TooManyRequests (HTTP 429)": 1} | 0 | 1 | 360 | 0 |
| extraction_review/september_attempts | claude | five_dimension_review | 9 | 9 | 0 | {} | 0 | {} | 0 | 0 | 9 | 0 |
| extraction_review/september_attempts | gemini | five_dimension_review | 9 | 9 | 0 | {} | 0 | {} | 0 | 0 | 9 | 0 |

### 评分表逐列来源

| csv_row | judge | task | columns | source_files |
| --- | --- | --- | --- | --- |
| 2 | gpt54 | ekman7 | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/api_call_ledger.jsonl |
| 3 | gpt54 | vad | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/api_call_ledger.jsonl |
| 4 | sonnet46 | ekman7 | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/api_call_ledger.jsonl |
| 5 | sonnet46 | vad | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/api_call_ledger.jsonl |
| 6 | gpt54 | ekman7 | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/api_call_ledger.jsonl |
| 7 | gpt54 | vad | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/api_call_ledger.jsonl |
| 8 | sonnet46 | ekman7 | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/api_call_ledger.jsonl |
| 9 | sonnet46 | vad | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/api_call_ledger.jsonl |
| 10 | deepseek_v4_pro | ekman7 | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/api_call_ledger.jsonl |
| 11 | deepseek_v4_pro | vad | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/api_call_ledger.jsonl |
| 12 | gpt54 | ekman7 | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/api_call_ledger.jsonl |
| 13 | gpt54 | vad | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/api_call_ledger.jsonl |
| 14 | sonnet46 | ekman7 | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/api_call_ledger.jsonl |
| 15 | sonnet46 | vad | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/api_call_ledger.jsonl |
| 16 | gpt54 | ekman7 | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/api_call_ledger.jsonl |
| 17 | gpt54 | vad | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/api_call_ledger.jsonl |
| 18 | sonnet46 | ekman7 | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/api_call_ledger.jsonl |
| 19 | sonnet46 | vad | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/api_call_ledger.jsonl |
| 20 | deepseek_v4_pro | ekman7 | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | archive_working/deepseek_v4_judge_experiment_project/_runtime_deepseek_v4_judge/logs/api_call_ledger.jsonl |
| 20 | deepseek_v4_pro | ekman7 | attempt_level_failures, attempt_failure_types | archive_working/deepseek_v4_judge_experiment_project/_runtime_deepseek_v4_judge/logs/failed_calls.jsonl |
| 21 | deepseek_v4_pro | vad | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | archive_working/deepseek_v4_judge_experiment_project/_runtime_deepseek_v4_judge/logs/api_call_ledger.jsonl |
| 21 | deepseek_v4_pro | vad | attempt_level_failures, attempt_failure_types | archive_working/deepseek_v4_judge_experiment_project/_runtime_deepseek_v4_judge/logs/failed_calls.jsonl |
| 22 | gpt54 | ekman7 | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | archive_early/emotion_dynamics_llm_judge_v2/logs/api_call_ledger.jsonl |
| 22 | gpt54 | ekman7 | attempt_level_failures, attempt_failure_types | archive_early/emotion_dynamics_llm_judge_v2/logs/failed_calls.jsonl |
| 23 | gpt54 | vad | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | archive_early/emotion_dynamics_llm_judge_v2/logs/api_call_ledger.jsonl |
| 23 | gpt54 | vad | attempt_level_failures, attempt_failure_types | archive_early/emotion_dynamics_llm_judge_v2/logs/failed_calls.jsonl |
| 24 | sonnet46 | ekman7 | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | archive_early/emotion_dynamics_llm_judge_v2/logs/api_call_ledger.jsonl |
| 24 | sonnet46 | ekman7 | attempt_level_failures, attempt_failure_types | archive_early/emotion_dynamics_llm_judge_v2/logs/failed_calls.jsonl |
| 25 | sonnet46 | vad | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, final_records, missing_fields | archive_early/emotion_dynamics_llm_judge_v2/logs/api_call_ledger.jsonl |
| 25 | sonnet46 | vad | attempt_level_failures, attempt_failure_types | archive_early/emotion_dynamics_llm_judge_v2/logs/failed_calls.jsonl |
| 26 | gpt54 | ekman7 | logical_calls, success, terminal_failures, failure_types, attempt_level_failures, attempt_failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/K16_scoring_attempts_2026-09.jsonl |
| 27 | gpt54 | vad | logical_calls, success, terminal_failures, failure_types, attempt_level_failures, attempt_failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/K16_scoring_attempts_2026-09.jsonl |
| 28 | sonnet46 | ekman7 | logical_calls, success, terminal_failures, failure_types, attempt_level_failures, attempt_failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/K16_scoring_attempts_2026-09.jsonl |
| 29 | sonnet46 | vad | logical_calls, success, terminal_failures, failure_types, attempt_level_failures, attempt_failure_types, parse_failures, later_completed, final_records, missing_fields | results/emotion_dynamics/llm_judge/judge_ledger/K16_scoring_attempts_2026-09.jsonl |
| 30 | gpt54 | run1 | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, missing_fields | archive_early/distance_evaluation/logs/api_call_log.csv |
| 31 | gpt54 | run2 | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, missing_fields | archive_early/distance_evaluation/logs/api_call_log.csv |
| 32 | gpt54 | run3 | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, missing_fields | archive_early/distance_evaluation/logs/api_call_log.csv |
| 33 | sonnet46 | run1 | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, missing_fields | archive_early/distance_evaluation/logs/api_call_log.csv |
| 34 | sonnet46 | run2 | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, missing_fields | archive_early/distance_evaluation/logs/api_call_log.csv |
| 35 | sonnet46 | run3 | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, missing_fields | archive_early/distance_evaluation/logs/api_call_log.csv |
| 36 | deepseek_v4_pro | run1 | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, missing_fields | results/distance_evaluation/deepseek_v4_judge/logs/api_call_log.csv |
| 37 | deepseek_v4_pro | run2 | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, missing_fields | results/distance_evaluation/deepseek_v4_judge/logs/api_call_log.csv |
| 38 | deepseek_v4_pro | run3 | logical_calls, success, terminal_failures, failure_types, parse_failures, later_completed, missing_fields | results/distance_evaluation/deepseek_v4_judge/logs/api_call_log.csv |
| 39 | deepseek_v4_pro | run1 | logical_calls, success, terminal_failures, failure_types, later_completed, final_records, missing_fields | results/distance_evaluation/logs/distance_scoring_ledger_2026-09.jsonl |
| 40 | deepseek_v4_pro | run2 | logical_calls, success, terminal_failures, failure_types, later_completed, final_records, missing_fields | results/distance_evaluation/logs/distance_scoring_ledger_2026-09.jsonl |
| 41 | deepseek_v4_pro | run3 | logical_calls, success, terminal_failures, failure_types, later_completed, final_records, missing_fields | results/distance_evaluation/logs/distance_scoring_ledger_2026-09.jsonl |
| 42 | gpt54 | run1 | logical_calls, success, terminal_failures, failure_types, later_completed, final_records, missing_fields | results/distance_evaluation/logs/distance_scoring_ledger_2026-09.jsonl |
| 43 | gpt54 | run2 | logical_calls, success, terminal_failures, failure_types, later_completed, final_records, missing_fields | results/distance_evaluation/logs/distance_scoring_ledger_2026-09.jsonl |
| 44 | gpt54 | run3 | logical_calls, success, terminal_failures, failure_types, later_completed, final_records, missing_fields | results/distance_evaluation/logs/distance_scoring_ledger_2026-09.jsonl |
| 45 | sonnet46 | run1 | logical_calls, success, terminal_failures, failure_types, later_completed, final_records, missing_fields | results/distance_evaluation/logs/distance_scoring_ledger_2026-09.jsonl |
| 46 | sonnet46 | run2 | logical_calls, success, terminal_failures, failure_types, later_completed, final_records, missing_fields | results/distance_evaluation/logs/distance_scoring_ledger_2026-09.jsonl |
| 47 | sonnet46 | run3 | logical_calls, success, terminal_failures, failure_types, later_completed, final_records, missing_fields | results/distance_evaluation/logs/distance_scoring_ledger_2026-09.jsonl |
| 48 | deepseek_v4_pro | run1 | logical_calls, final_records, missing_fields | results/distance_evaluation/raw_judgments/deepseek_v4_pro |
| 49 | deepseek_v4_pro | run2 | logical_calls, final_records, missing_fields | results/distance_evaluation/raw_judgments/deepseek_v4_pro |
| 50 | deepseek_v4_pro | run3 | logical_calls, final_records, missing_fields | results/distance_evaluation/raw_judgments/deepseek_v4_pro |
| 51 | gpt54 | run1 | logical_calls, final_records, missing_fields | results/distance_evaluation/raw_judgments/gpt54 |
| 52 | gpt54 | run2 | logical_calls, final_records, missing_fields | results/distance_evaluation/raw_judgments/gpt54 |
| 53 | gpt54 | run3 | logical_calls, final_records, missing_fields | results/distance_evaluation/raw_judgments/gpt54 |
| 54 | sonnet46 | run1 | logical_calls, final_records, missing_fields | results/distance_evaluation/raw_judgments/sonnet46 |
| 55 | sonnet46 | run2 | logical_calls, final_records, missing_fields | results/distance_evaluation/raw_judgments/sonnet46 |
| 56 | sonnet46 | run3 | logical_calls, final_records, missing_fields | results/distance_evaluation/raw_judgments/sonnet46 |
| 57 | claude | fabrication | logical_calls, success, terminal_failures, failure_types, attempt_failure_types, parse_failures, later_completed | results/generation_evaluation/judge_ledger/api_call_ledger.jsonl |
| 57 | claude | fabrication | attempt_level_failures | results/generation_evaluation/judge_ledger/api_call_ledger.jsonl; results/generation_evaluation/attempts_archive |
| 57 | claude | fabrication | final_records | results/generation_evaluation/per_article_judgments/fabrication/judge_claude |
| 57 | claude | fabrication | missing_fields | results/generation_evaluation/judge_ledger/api_call_ledger.jsonl; results/generation_evaluation/per_article_judgments/fabrication/judge_claude |
| 58 | claude | info_usage | logical_calls, success, terminal_failures, failure_types, attempt_failure_types, parse_failures, later_completed | results/generation_evaluation/judge_ledger/api_call_ledger.jsonl |
| 58 | claude | info_usage | attempt_level_failures | results/generation_evaluation/judge_ledger/api_call_ledger.jsonl; results/generation_evaluation/attempts_archive |
| 58 | claude | info_usage | final_records | results/generation_evaluation/per_article_judgments/info_usage/judge_claude |
| 58 | claude | info_usage | missing_fields | results/generation_evaluation/judge_ledger/api_call_ledger.jsonl; results/generation_evaluation/per_article_judgments/info_usage/judge_claude |
| 59 | claude | lead | logical_calls, success, terminal_failures, failure_types, attempt_failure_types, parse_failures, later_completed | results/generation_evaluation/judge_ledger/api_call_ledger.jsonl |
| 59 | claude | lead | attempt_level_failures | results/generation_evaluation/judge_ledger/api_call_ledger.jsonl; results/generation_evaluation/attempts_archive |
| 59 | claude | lead | final_records | results/generation_evaluation/per_article_judgments/lead/judge_claude |
| 59 | claude | lead | missing_fields | results/generation_evaluation/judge_ledger/api_call_ledger.jsonl; results/generation_evaluation/per_article_judgments/lead/judge_claude |
| 60 | claude | quotation | logical_calls, success, terminal_failures, failure_types, attempt_failure_types, parse_failures, later_completed | results/generation_evaluation/judge_ledger/api_call_ledger.jsonl |
| 60 | claude | quotation | attempt_level_failures | results/generation_evaluation/judge_ledger/api_call_ledger.jsonl; results/generation_evaluation/attempts_archive |
| 60 | claude | quotation | final_records | results/generation_evaluation/per_article_judgments/quotation/judge_claude |
| 60 | claude | quotation | missing_fields | results/generation_evaluation/judge_ledger/api_call_ledger.jsonl; results/generation_evaluation/per_article_judgments/quotation/judge_claude |
| 61 | gemini | fabrication | logical_calls, success, terminal_failures, failure_types, attempt_failure_types, parse_failures, later_completed | results/generation_evaluation/judge_ledger/api_call_ledger.jsonl |
| 61 | gemini | fabrication | attempt_level_failures | results/generation_evaluation/judge_ledger/api_call_ledger.jsonl; results/generation_evaluation/attempts_archive |
| 61 | gemini | fabrication | final_records | results/generation_evaluation/per_article_judgments/fabrication/judge_gemini |
| 61 | gemini | fabrication | missing_fields | results/generation_evaluation/judge_ledger/api_call_ledger.jsonl; results/generation_evaluation/per_article_judgments/fabrication/judge_gemini |
| 62 | gemini | info_usage | logical_calls, success, terminal_failures, failure_types, attempt_failure_types, parse_failures, later_completed | results/generation_evaluation/judge_ledger/api_call_ledger.jsonl |
| 62 | gemini | info_usage | attempt_level_failures | results/generation_evaluation/judge_ledger/api_call_ledger.jsonl; results/generation_evaluation/attempts_archive |
| 62 | gemini | info_usage | final_records | results/generation_evaluation/per_article_judgments/info_usage/judge_gemini |
| 62 | gemini | info_usage | missing_fields | results/generation_evaluation/judge_ledger/api_call_ledger.jsonl; results/generation_evaluation/per_article_judgments/info_usage/judge_gemini |
| 63 | gemini | quotation | logical_calls, success, terminal_failures, failure_types, attempt_failure_types, parse_failures, later_completed | results/generation_evaluation/judge_ledger/api_call_ledger.jsonl |
| 63 | gemini | quotation | attempt_level_failures | results/generation_evaluation/judge_ledger/api_call_ledger.jsonl; results/generation_evaluation/attempts_archive |
| 63 | gemini | quotation | final_records | results/generation_evaluation/per_article_judgments/quotation/judge_gemini |
| 63 | gemini | quotation | missing_fields | results/generation_evaluation/judge_ledger/api_call_ledger.jsonl; results/generation_evaluation/per_article_judgments/quotation/judge_gemini |
| 64 | claude | five_dimension_review | logical_calls, success, terminal_failures, failure_types, attempt_level_failures, attempt_failure_types, parse_failures, later_completed, final_records | results/extraction_review/judge_ledger/api_call_ledger.jsonl |
| 64 | claude | five_dimension_review | missing_fields | results/extraction_review/judge_ledger/api_call_ledger.jsonl; results/extraction_review/judge_claude |
| 65 | gemini | five_dimension_review | logical_calls, success, terminal_failures, failure_types, attempt_level_failures, attempt_failure_types, parse_failures, later_completed, final_records | results/extraction_review/judge_ledger/api_call_ledger.jsonl |
| 65 | gemini | five_dimension_review | missing_fields | results/extraction_review/judge_ledger/api_call_ledger.jsonl; results/extraction_review/judge_gemini |

### 记录重叠与留存状态

- 正式情绪账本的 K16 4992 条成功包含九月补评账本的 256 条；后者单列保存尝试元数据，不另加为新增目标。
- DeepSeek 七月情绪账本与九月正式账本的同一逻辑键属于不同轮次评分，分别列出。旧五月情绪账本包含基础诊断、扩展诊断、K8、K16；正式账本按 stage 拆列。
- 五月情绪历史 134 条终态失败与现行 126 条的差额为 8 个键；逐键差集在 sources.json 的 scoring_details 中。
- 五月距离 error_log 与主 api_call_log 的错误行逐字段同序相同。GPT 有 3510 个 ok 键；Sonnet 有 3507 个 ok 键，另 3 个 human__CLJ_009 结果文件注明修复 JSON 后留存，未补 ok 日志。
- 修复文件的原始 response_text 仍无法直接解析，现行 parsed 与五月留存 parsed 相同；本轮未修复或改动它们。
- 最终距离 raw 共有 10530 份，全部 parse_ok 且 Q1–Q12 完整。这里的最终文件数不作为首次尝试成功数。
- 生成质量账本包含 1689 份成功判定、6 次瞬时失败；最终判定文件共 3960 份。抽取审阅账本覆盖九月 18 次评审，合并表 43 篇；未把缺历史尝试记录解释为零失败。

## 与盘点报告及确认预期逐项核对

来源盘点：archive_working/audits/compliance_inventory_20261011/inventory.md。预期常量只用于核验，不用于填充统计结果。
生成表采用后续确认的两点：缺最终成功日志为 GPT 11／Gemini 11／DeepSeek 8；ever_out_of_range_cells 包括超长与偏短。

| check | expected | computed | result |
| --- | --- | --- | --- |
| generation.total_files | 1080 | 1080 | PASS |
| generation.minimum_words | 801 | 801 | PASS |
| generation.maximum_words | 1458 | 1458 | PASS |
| generation.out_of_range | 0 | 0 | PASS |
| missing_final_success.total | 30 | 30 | PASS |
| emotion_current/status | {"api_failure": 126, "success": 44152} | {"api_failure": 126, "success": 44152} | PASS |
| emotion_current/gpt_failures | 0 | 0 | PASS |
| emotion_current/failure_types | {"BadRequestError (HTTP 400)": 126} | {"BadRequestError (HTTP 400)": 126} | PASS |
| emotion_current/later_completed | 126 | 126 | PASS |
| emotion_K16/status | {"success": 4992} | {"success": 4992} | PASS |
| emotion_deepseek_july/status | {"api_failure": 525, "parse_failure": 2, "success": 18720} | {"api_failure": 525, "parse_failure": 2, "success": 18720} | PASS |
| emotion_deepseek_july/attempt_types | {"APIConnectionError": 15, "APIStatusError (HTTP 402)": 1045, "APITimeoutError": 24, "ValidationError": 11} | {"APIConnectionError": 15, "APIStatusError (HTTP 402)": 1045, "APITimeoutError": 24, "ValidationError": 11} | PASS |
| emotion_deepseek_july/attempt_json_errors | 11 | 11 | PASS |
| emotion_deepseek_july/logical_calls | 18720 | 18720 | PASS |
| emotion_deepseek_july/later_completed | 527 | 527 | PASS |
| emotion_may/status | {"api_failure": 134, "success": 43432} | {"api_failure": 134, "success": 43432} | PASS |
| emotion_may/attempt_count | 746 | 746 | PASS |
| emotion_may/attempt_classes | {"BadRequestError": 738, "InternalServerError": 8} | {"BadRequestError": 738, "InternalServerError": 8} | PASS |
| emotion_may/old_only_failure_keys | 8 | 8 | PASS |
| K16_september/status | {"success": 256} | {"success": 256} | PASS |
| K16_september/current_overlap | 256 | 256 | PASS |
| distance_may/status | {"error": 13, "ok": 7017} | {"error": 13, "ok": 7017} | PASS |
| distance_may/error_types | {"APIConnectionError": 10, "JSONDecodeError": 3} | {"APIConnectionError": 10, "JSONDecodeError": 3} | PASS |
| distance_may/later_completed | 10 | 10 | PASS |
| distance_deepseek_july/status | {"error": 26, "ok": 3510} | {"error": 26, "ok": 3510} | PASS |
| distance_deepseek_july/error_types | {"APIConnectionError": 2, "APIStatusError (HTTP 402)": 24} | {"APIConnectionError": 2, "APIStatusError (HTTP 402)": 24} | PASS |
| distance_deepseek_july/later_completed | 26 | 26 | PASS |
| distance_september/status | {"success": 405} | {"success": 405} | PASS |
| distance_final_raw/files | 10530 | 10530 | PASS |
| distance_final_raw/repairs | 3 | 3 | PASS |
| generation_quality/status | {"parse_failure": 40, "success": 1689, "transient_error": 6} | {"parse_failure": 40, "success": 1689, "transient_error": 6} | PASS |
| generation_quality/failed_types | {"TooManyRequests (HTTP 429)": 6, "ValueError": 40} | {"TooManyRequests (HTTP 429)": 6, "ValueError": 40} | PASS |
| generation_quality/final_files | 3960 | 3960 | PASS |
| generation_quality/additional_attempts | 31 | 31 | PASS |
| generation_quality/retried_logical_calls | 22 | 22 | PASS |
| extraction_review/status | {"success": 18} | {"success": 18} | PASS |
| extraction_review/combined_rows | 43 | 43 | PASS |
| generation.gpt54.first_pass_calls_logged | 172 | 172 | PASS |
| generation.gpt54.preexisting_skipped | 8 | 8 | PASS |
| generation.gpt54.first_pass_api_failures | 1 | 1 | PASS |
| generation.gpt54.first_pass_failure_types | HTTP 400 | HTTP 400 | PASS |
| generation.gpt54.first_drafts_below_800 | 0 | 0 | PASS |
| generation.gpt54.first_drafts_above_1500 | 1 | 1 | PASS |
| generation.gpt54.ever_out_of_range_cells | 1 | 1 | PASS |
| generation.gpt54.ever_out_of_range_direction | above | above | PASS |
| generation.gpt54.retained_not_first_draft | 2 | 2 | PASS |
| generation.gpt54.retained_regenerated_for_length | 1 | 1 | PASS |
| generation.gpt54.final_out_of_range | 0 | 0 | PASS |
| generation.gpt54.articles_without_attempt_log | 11 | 11 | PASS |
| generation.gemini31.first_pass_calls_logged | 172 | 172 | PASS |
| generation.gemini31.preexisting_skipped | 8 | 8 | PASS |
| generation.gemini31.first_pass_api_failures | 44 | 44 | PASS |
| generation.gemini31.first_pass_failure_types | 42 rate limit (HTTP 429), 2 empty response | 42 rate limit (HTTP 429), 2 empty response | PASS |
| generation.gemini31.first_drafts_below_800 | 2 | 2 | PASS |
| generation.gemini31.first_drafts_above_1500 | 0 | 0 | PASS |
| generation.gemini31.ever_out_of_range_cells | 2 | 2 | PASS |
| generation.gemini31.ever_out_of_range_direction | below | below | PASS |
| generation.gemini31.retained_not_first_draft | 2 | 2 | PASS |
| generation.gemini31.retained_regenerated_for_length | 2 | 2 | PASS |
| generation.gemini31.final_out_of_range | 0 | 0 | PASS |
| generation.gemini31.articles_without_attempt_log | 11 | 11 | PASS |
| generation.deepseek.first_pass_calls_logged | 172 | 172 | PASS |
| generation.deepseek.preexisting_skipped | 8 | 8 | PASS |
| generation.deepseek.first_pass_api_failures | 1 | 1 | PASS |
| generation.deepseek.first_pass_failure_types | connection | connection | PASS |
| generation.deepseek.first_drafts_below_800 | 22 | 22 | PASS |
| generation.deepseek.first_drafts_above_1500 | 0 | 0 | PASS |
| generation.deepseek.ever_out_of_range_cells | 25 | 25 | PASS |
| generation.deepseek.ever_out_of_range_direction | below | below | PASS |
| generation.deepseek.retained_not_first_draft | 43 | 43 | PASS |
| generation.deepseek.retained_regenerated_for_length | 43 | 43 | PASS |
| generation.deepseek.final_out_of_range | 0 | 0 | PASS |
| generation.deepseek.articles_without_attempt_log | 8 | 8 | PASS |
| generation.opus47.first_pass_calls_logged | 180 | 180 | PASS |
| generation.opus47.preexisting_skipped | 0 | 0 | PASS |
| generation.opus47.first_pass_api_failures | 0 | 0 | PASS |
| generation.opus47.first_pass_failure_types |  |  | PASS |
| generation.opus47.first_drafts_below_800 | 0 | 0 | PASS |
| generation.opus47.first_drafts_above_1500 | 0 | 0 | PASS |
| generation.opus47.ever_out_of_range_cells | 0 | 0 | PASS |
| generation.opus47.ever_out_of_range_direction |  |  | PASS |
| generation.opus47.retained_not_first_draft | 0 | 0 | PASS |
| generation.opus47.retained_regenerated_for_length | 0 | 0 | PASS |
| generation.opus47.final_out_of_range | 0 | 0 | PASS |
| generation.opus47.articles_without_attempt_log | 0 | 0 | PASS |
| generation.sonnet46.first_pass_calls_logged | 180 | 180 | PASS |
| generation.sonnet46.preexisting_skipped | 0 | 0 | PASS |
| generation.sonnet46.first_pass_api_failures | 0 | 0 | PASS |
| generation.sonnet46.first_pass_failure_types |  |  | PASS |
| generation.sonnet46.first_drafts_below_800 | 0 | 0 | PASS |
| generation.sonnet46.first_drafts_above_1500 | 0 | 0 | PASS |
| generation.sonnet46.ever_out_of_range_cells | 0 | 0 | PASS |
| generation.sonnet46.ever_out_of_range_direction |  |  | PASS |
| generation.sonnet46.retained_not_first_draft | 0 | 0 | PASS |
| generation.sonnet46.retained_regenerated_for_length | 0 | 0 | PASS |
| generation.sonnet46.final_out_of_range | 0 | 0 | PASS |
| generation.sonnet46.articles_without_attempt_log | 0 | 0 | PASS |
| generation.qwen3max.first_pass_calls_logged | 180 | 180 | PASS |
| generation.qwen3max.preexisting_skipped | 0 | 0 | PASS |
| generation.qwen3max.first_pass_api_failures | 0 | 0 | PASS |
| generation.qwen3max.first_pass_failure_types |  |  | PASS |
| generation.qwen3max.first_drafts_below_800 | 0 | 0 | PASS |
| generation.qwen3max.first_drafts_above_1500 | 0 | 0 | PASS |
| generation.qwen3max.ever_out_of_range_cells | 0 | 0 | PASS |
| generation.qwen3max.ever_out_of_range_direction |  |  | PASS |
| generation.qwen3max.retained_not_first_draft | 0 | 0 | PASS |
| generation.qwen3max.retained_regenerated_for_length | 0 | 0 | PASS |
| generation.qwen3max.final_out_of_range | 0 | 0 | PASS |
| generation.qwen3max.articles_without_attempt_log | 0 | 0 | PASS |

全部 43988 项检查通过；与确认预期不符的项为 0。逐文件及逐逻辑键检查保留在 sources.json 的 checks 中。

sources.json 的 repository_commit_at_run 是本轮计算所读仓库状态的提交号；本结果的提交由版本历史记录。

Fabrication has 3 summary-recovered final records with issues=null; these are included in final_records and excluded from API success and later_completed. Their source fingerprints and summary fields are listed in sources.json under scoring_details.fabrication_summary_recoveries.
