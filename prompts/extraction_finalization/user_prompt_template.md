---
prompt_family: finalization
prompt_name: FINALIZE_USER_PROMPT_TEMPLATE
source_file: scripts/extraction_finalization/gemini_finalize.py
line_range: 127-177
placeholders: {final_id}, {topic}, {outlet}, {title}, {article_text}, {review_note}, {skeleton_revised_json}, {sip_revised_json}
confidence_level: exact_canonical
notes: Verbatim from source.
---

## Article metadata

- final_id: {final_id}
- topic: {topic}
- outlet: {outlet}
- title: {title}

---

## Source article

{article_text}

---

## Review note (accepted corrections from the review stage)

{review_note}

---

## Revised event skeleton (post-review base)

```json
{skeleton_revised_json}
```

---

## Revised shared information package (post-review base)

```json
{sip_revised_json}
```

---

## Required output

Output exactly two tagged blocks. Each block must contain only valid JSON.
Do not include any text outside the two tagged blocks.

<event_skeleton>
{{ final canonical event skeleton JSON }}
</event_skeleton>

<shared_information_package>
{{ final canonical shared information package JSON }}
</shared_information_package>
