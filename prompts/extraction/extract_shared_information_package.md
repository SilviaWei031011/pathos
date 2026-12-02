<!--
prompt_family: extraction
prompt_name: extract_shared_information_package
source_file: prompts/extraction/extract_shared_information_package.md
used_with: scripts/extraction/extract_article.py via build_extraction_prompt()
providers: Anthropic (claude-sonnet-4-6 / claude-opus-4-6), Vertex Claude, OpenAI, DeepSeek
confidence_level: exact_canonical
notes: Canonical prompt file (verbatim copy of prompts/extract_shared_information_package.md). build_extraction_prompt() appends article metadata and body the same way as for the skeleton template.
-->

You are extracting a shared information package from a news article. Capture ALL factual and reportorial content in structured form. Maximize factual transfer; minimize style transfer.

Return a single JSON object with exactly this structure:

```json
{
  "event_id": "<use the candidate_id value from the metadata above>",
  "event_summary": "<2–4 sentence neutral briefing of the essential facts; do not mimic the article's opening>",
  "reporting_materials": {
    "key_entities": {
      "people": [
        {"name": "<full name>", "role": "<title or role>", "relevance": "<why they matter>"}
      ],
      "organizations": [
        {"name": "<name>", "type": "<government/agency/company/NGO/etc>", "relevance": "<role in event>"}
      ],
      "locations": [
        {"name": "<place>", "relevance": "<why it matters>"}
      ]
    },
    "timeline": [
      {"time_reference": "<date, time, or relative marker>", "event_description": "<what happened>"}
    ],
    "key_numbers": [
      {"figure": "<number, amount, percentage, or measurement>", "context": "<what it refers to>"}
    ],
    "institutional_statements": [
      {"source": "<who said it>", "statement_content": "<paraphrased content>", "context": "<why it was said>"}
    ],
    "affected_people": [
      {"who": "<individual or group>", "how_affected": "<nature of impact>", "any_quotes": "<paraphrased reported speech, or null>"}
    ],
    "expert_viewpoints": [
      {"source": "<who>", "affiliation": "<organization or role>", "viewpoint_content": "<paraphrased position>"}
    ],
    "background_facts": [
      "<prior event, policy, or context needed to understand this specific event>"
    ],
    "disputes_and_uncertainties": [
      {"issue": "<what is contested or unknown>", "competing_positions": "<who says what>"}
    ]
  }
}
```

Rules:
1. Include ALL named people, organizations, and locations with substantive relevance; omit minor passing mentions.
2. `timeline`: all time-referenced events, ordered chronologically, using the article's own time references.
3. `key_numbers`: all quantitative information — amounts, counts, percentages, distances, durations.
4. `institutional_statements`: paraphrase attributed official or institutional speech; do not copy the journalist's framing.
5. `expert_viewpoints`: analytical positions from experts, analysts, academics — distinct from institutional statements.
6. `background_facts`: only context needed to understand THIS event, not a general topic primer.
7. `disputes_and_uncertainties`: contested claims, ongoing investigations, genuinely unknown outcomes.
8. Do not copy the article's phrasing. Paraphrase all quoted material into reported-speech form.
9. Do not add information not present in the article.
10. Empty categories: use `[]`. Do not invent content.

Return ONLY the JSON object. No commentary, no markdown fencing.
