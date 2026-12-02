---
prompt_family: extraction
prompt_name: build_extraction_prompt (user-side wrapper)
source_file: scripts/extraction/extract_article.py
line_range: 206-215
placeholders: {prompt_template}, {candidate_id}, {topic}, {article_text}
confidence_level: exact_canonical
notes: This is not a standalone prompt — it is the wrapper function that stitches the extraction template (event_skeleton or shared_information_package) to the article metadata and body. The rendered prompt is: `<template>\n\n---\n\n## Article Metadata\n\n- candidate_id: {candidate_id}\n- topic: {topic}\n\n## Article Text\n\n{article_text}\n`.
---

# Wrapper logic (from scripts/extraction/extract_article.py:206-215)

```python
def build_extraction_prompt(prompt_template: str, article_text: str,
                            candidate_id: str, topic: str) -> str:
    """Build a complete extraction prompt from template + article."""
    prompt = prompt_template.strip()
    prompt += "\n\n---\n\n"
    prompt += f"## Article Metadata\n\n"
    prompt += f"- candidate_id: {candidate_id}\n"
    prompt += f"- topic: {topic}\n\n"
    prompt += f"## Article Text\n\n{article_text.strip()}\n"
    return prompt
```

# Rendered shape

```
<contents of prompts/extract_event_skeleton.md OR prompts/extract_shared_information_package.md>

---

## Article Metadata

- candidate_id: <e.g. POL_GUA_001 or final_id POL_001>
- topic: <e.g. Politics>

## Article Text

<cleaned article body>
```
