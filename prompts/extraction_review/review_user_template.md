---
prompt_family: extraction_review
prompt_name: REVIEW_USER_PROMPT_TEMPLATE
source_file: scripts/extraction_review/run_extraction_quality_review.py
line_range: 143-166
placeholders: {article_id}, {topic}, {cleaned_text}, {skeleton_json}, {sip_json}
confidence_level: exact_canonical
notes: Verbatim from source.
---

## Article metadata

- article_id: {article_id}
- topic: {topic}

## Cleaned source article

{cleaned_text}

## Event skeleton to review

```json
{skeleton_json}
```

## Shared information package to review

```json
{sip_json}
```

Please review the extraction above against the cleaned source article and
return the single JSON object specified in the system prompt.
