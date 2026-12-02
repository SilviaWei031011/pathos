<!--
prompt_family: extraction
prompt_name: extract_event_skeleton
source_file: prompts/extraction/extract_event_skeleton.md
used_with: scripts/extraction/extract_article.py via build_extraction_prompt()
providers: Anthropic (claude-sonnet-4-6 / claude-opus-4-6), Vertex Claude, OpenAI, DeepSeek
confidence_level: exact_canonical
notes: Canonical prompt file (verbatim copy of prompts/extract_event_skeleton.md). build_extraction_prompt() appends "---\n\n## Article Metadata\n- candidate_id: …\n- topic: …\n\n## Article Text\n{article_text}" to this template.
-->

You are extracting a structured event skeleton from a news article. Capture WHAT HAPPENED in factual, style-neutral form. Do not reproduce the article's phrasing or structure.

Return a single JSON object with exactly these fields:

```json
{
  "event_id": "<use the candidate_id value from the metadata above>",
  "topic": "<use the topic value from the metadata above>",
  "headline_event": "<one factual sentence stating what happened>",
  "date_or_period": "<when the event occurred or was reported>",
  "primary_location": "<main location>",
  "secondary_locations": ["<other relevant locations>"],
  "core_actors": ["<full name and role of each key person or organization>"],
  "trigger": "<proximate cause; not deep historical background>",
  "key_developments": [
    "<3–8 items, chronological or logical order, one factual statement each>"
  ],
  "institutional_responses": ["<actual responses by institutions; empty list if none>"],
  "human_impact": "<concrete effects on people; write 'Not reported in article' if absent>",
  "unresolved": "<genuine uncertainty or ongoing situations; not rhetorical hedging>"
}
```

Rules:
1. All content must come from the article. Do not add, infer, or interpret.
2. Do not copy the article's exact phrasing. Restate facts in neutral language.
3. `key_developments`: 3–8 items ordered chronologically or by logical sequence.
4. `institutional_responses`: empty list `[]` if none mentioned.

Return ONLY the JSON object. No commentary, no markdown fencing.
