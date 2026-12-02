---
prompt_family: extraction_review
prompt_name: ADJUDICATOR_USER_TEMPLATE
source_file: scripts/extraction_review/adjudicate_extraction_review_disagreements.py
line_range: 110-144
placeholders: {article_id}, {cleaned_text}, {skeleton_json}, {sip_json}, {claude_review}, {gemini_review}
confidence_level: exact_canonical
notes: Verbatim from source.
---

## Article metadata

- article_id: {article_id}

## Cleaned source article

{cleaned_text}

## Extraction under review

### event_skeleton
```json
{skeleton_json}
```

### shared_information_package
```json
{sip_json}
```

## Claude judge report

```json
{claude_review}
```

## Gemini judge report

```json
{gemini_review}
```

Please adjudicate the disagreement between the two judges and return the
single JSON object specified in the system prompt.
