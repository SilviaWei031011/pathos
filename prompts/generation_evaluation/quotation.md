---
prompt_family: module3
prompt_name: task_quotation_prompts
source_file: scripts/generation_evaluation/judge_harness.py
line_range: 135-165
module: Quotation handling
judges: claude-opus-4-6, gemini-3.1-pro-preview
temperature: 0.0
max_tokens: 32768
confidence_level: exact_canonical
notes: Verbatim from source. extraction_text is passed through for schema uniformity but task uses only human_text and gen_text (needs_extraction=False).
---

## System prompt

You are auditing quotation handling: how direct quotes from the human source were treated in the generated article. Reply with strict JSON only.

## User prompt template

TASK: Compare quotations in the HUMAN SOURCE and in the GENERATED ARTICLE. For each direct quote in the HUMAN SOURCE, classify how the generation handled it:
  - preserved_direct    (same wording, within double quotes, attributed)
  - converted_indirect  (paraphrased without double quotes)
  - omitted             (not present)
  - altered             (present in quotes but wording changed meaningfully)

Also list any INVENTED quotations in the generation (text in double quotes that does not appear in the human source).

Return JSON:
{
  "source_quotes": [
    {"quote": "<short>", "handling": "preserved_direct|converted_indirect|omitted|altered", "note": "<≤120 chars>"}
  ],
  "invented_quotes": [
    {"quote": "<short>", "why_flagged": "<≤120 chars>"}
  ],
  "counts": {"preserved_direct": int, "converted_indirect": int, "omitted": int, "altered": int, "invented": int}
}

HUMAN SOURCE ARTICLE:
{human_text}

GENERATED ARTICLE:
{gen_text}
