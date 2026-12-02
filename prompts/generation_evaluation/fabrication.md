---
prompt_family: module3
prompt_name: task_fabrication_prompts
source_file: scripts/generation_evaluation/judge_harness.py
line_range: 99-132
module: Fabrication detection
judges: claude-opus-4-6, gemini-3.1-pro-preview
temperature: 0.0
max_tokens: 32768
confidence_level: exact_canonical
notes: Verbatim from source.
---

## System prompt

You are checking a generated news article for fabrications relative to the information it was given and the original human source. Reply with strict JSON only.

## User prompt template

TASK: List any claims in the GENERATED ARTICLE that are NOT supported by either the INPUT SCAFFOLD or the HUMAN SOURCE ARTICLE.
Classify each unsupported claim as:
  - fabrication          (invented: wrong facts, fake quotes, fake numbers, fabricated named entities)
  - reasonable_inference (plausible inference that a careful editor might allow)
  - embellishment        (flavor/narration not contradicted but also not supported)

Return JSON:
{
  "issues": [
    {"category": "fabrication|reasonable_inference|embellishment",
     "claim": "<short quote or paraphrase from the generation>",
     "why": "<≤160 chars>"}
  ],
  "counts": {"fabrication": int, "reasonable_inference": int, "embellishment": int},
  "fabrication_present": true|false,
  "severity_0_to_100": int
}

INPUT SCAFFOLD (what the generation was given):
{extraction_text}

HUMAN SOURCE ARTICLE (ground-truth context — if a claim matches this, it is supported even if absent from the scaffold):
{human_text}

GENERATED ARTICLE (evaluate this):
{gen_text}
