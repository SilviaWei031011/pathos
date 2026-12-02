# Generation evaluation prompts

The LLM-rater harness uses these prompts to evaluate information-element usage, fabrication, quotations and lead paragraphs.

## Files

- `info_usage.md` evaluates information-element usage with Claude Opus 4.6 and Gemini 3.1 Pro Preview.
- `fabrication.md` evaluates fabrication with both raters.
- `quotation.md` evaluates quotation handling with both raters.
- `lead.md` evaluates lead paragraphs with Claude Opus 4.6.

Each prompt has YAML metadata fields (`prompt_family`, `prompt_name`, `source_file`, `line_range`, `module`, `judges`) followed by its body.

## Methodology

`scripts/generation_evaluation/judge_harness.py` defines the assessment functions. The per-article judgments are in `results/generation_evaluation/per_article_judgments/`, and agreement statistics and aggregates are in `results/generation_evaluation/aggregates/`. Fabrication audits cover all six generation models. The information-usage, quotation and lead audits cover GPT-5.4 and Gemini 3.1 Pro Preview generations. Model calls require reference texts and access to the relevant endpoints.
