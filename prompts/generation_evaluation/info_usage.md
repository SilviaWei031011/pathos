---
prompt_family: module3
prompt_name: task_info_usage_prompts
source_file: scripts/generation_evaluation/judge_harness.py
line_range: 65-96
module: Information-element usage
judges: claude-opus-4-6, gemini-3.1-pro-preview
temperature: 0.0
max_tokens: 32768
confidence_level: exact_canonical
notes: Verbatim from source. Placeholders {extraction_text}, {human_text}, {gen_text} are populated by the harness per (article, model, condition).
---

## System prompt

You are a careful editor evaluating whether a generated news article has used each information element from an information scaffold. Reply with strict JSON only.

## User prompt template

TASK: For each identifiable information element in the INPUT SCAFFOLD (skeleton and optionally SIP),
classify how the GENERATED ARTICLE used it:
  - used_faithfully : element appears with the same content
  - used_modified   : element appears but with altered wording, numbers, or scope
  - omitted         : element does not appear in the generation
  - not_applicable  : element is not a factual claim (e.g. empty list, meta field)

Return compact JSON exactly of the form. NO notes unless classification is "used_modified" or "omitted" (and keep note ≤ 50 chars). Skip meta fields like event_id / topic entirely (do not include them at all).
{
  "elements": [
    {"field": "<source field path>", "classification": "used_faithfully|used_modified|omitted|not_applicable", "note": "<optional, ≤50 chars, only for modified/omitted>"}
  ],
  "counts": {"used_faithfully": int, "used_modified": int, "omitted": int, "not_applicable": int},
  "overall_faithfulness_0_to_100": int
}

INPUT SCAFFOLD:
{extraction_text}

HUMAN CLEANED ARTICLE (for reference, do not penalize generation for omitting non-scaffold info):
{human_text}

GENERATED ARTICLE (what you are evaluating):
{gen_text}
