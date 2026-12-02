# Generation Evaluation Aggregates

This directory contains the final aggregated results of the generation evaluation, which assesses LLM-generated articles along four dimensions using LLM-as-judge methodology.

Fabrication audits cover all six generation models. The info_usage, quotation, and lead audits cover GPT-5.4 and Gemini 3.1 Pro Preview generations. `fabrication_per_article.csv` contains the 2,160 article-level fabrication records across six models, two conditions, and two judges.

## Task descriptions

| Task | Judges | Description |
|---|---|---|
| fabrication | Claude Opus 4.6 + Gemini 3.1 Pro Preview | Measures whether generated articles contain information not supported by the input skeleton/SIP. Classifies each suspect span as fabrication, reasonable inference, or embellishment. |
| info_usage | Claude Opus 4.6 + Gemini 3.1 Pro Preview | Measures what share of elements from the input extraction are used faithfully, used with modifications, or omitted. |
| quotation | Claude Opus 4.6 + Gemini 3.1 Pro Preview | Measures how the generated article handles direct quotes from the SIP — preserved verbatim, rendered as indirect speech, omitted, altered, or invented. |
| lead | Claude Opus 4.6 (single-judge) | Measures lead-paragraph quality, 5W1H coverage, hard-news lead share, and whether the lead subject matches the human article's lead. |
| paragraph_structure | Algorithmic (no LLM judge) | Counts paragraphs, sentences, words, and computes distributions. |
| spearman | Deterministic extraction-element matcher | Computes rank correlations between element ordering in extraction vs. human article, extraction vs. generated article, and human vs. generated article. Produced by `scripts/generation_evaluation/module3b_build_element_lists.py`; its outputs are not included in this release. |
| IRR | Computed from fabrication/info_usage/quotation judges | Inter-rater reliability between Claude Opus 4.6 and Gemini 3.1 Pro Preview on paired evaluations. |

## Column conventions

- `model` / `model_key`: the generation model being evaluated (e.g., `gpt54`, `gemini31`). See the Data README for the 6-model set.
- `condition`: `skeleton_only` (Condition A) or `skeleton_plus_sip` (Condition B).
- `judge`: the LLM judge that produced the evaluation (`claude` = Claude Opus 4.6; `gemini` = Gemini 3.1 Pro Preview).
- `n`: number of articles underlying the cell (90 unless otherwise noted).
- `recovered_from_raw`: in `fabrication_per_article.csv`, 1 for summary fields taken from a raw response with an unparseable issue list, and 0 otherwise.

See `../per_article_judgments/` for the structured per-article JSON outputs used to compute these aggregates.
