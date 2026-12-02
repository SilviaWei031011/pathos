---
prompt_family: module3
prompt_name: task_lead_prompts
source_file: scripts/generation_evaluation/judge_harness.py
line_range: 168-198
module: Lead (opening paragraph) evaluation
judges: claude-opus-4-6 (single judge)
temperature: 0.0
max_tokens: 32768
confidence_level: exact_canonical
notes: Verbatim from source. Inputs are first-paragraph only for both human and generation; first_paragraph() in harness splits on blank-line paragraph boundaries.
---

## System prompt

You are evaluating the lead (opening) paragraph of a generated news article. Reply with strict JSON only.

## User prompt template

TASK: Classify the GENERATED LEAD and compare it against the HUMAN LEAD baseline.
Fields:
  - lead_type            : "hard" or "soft"
  - five_w_one_h         : object with booleans for who / what / when / where / why / how
  - matches_human_lead_type : true|false
  - differences_vs_human : short string (≤200 chars)
  - quality_0_to_100     : integer
  - notes                : ≤160 chars

Return JSON:
{
  "lead_type": "hard|soft",
  "five_w_one_h": {"who": bool, "what": bool, "when": bool, "where": bool, "why": bool, "how": bool},
  "matches_human_lead_type": bool,
  "differences_vs_human": "<short>",
  "quality_0_to_100": int,
  "notes": "<short>"
}

HUMAN LEAD (baseline):
{human_lead}

GENERATED LEAD (evaluate this):
{gen_lead}
