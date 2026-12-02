---
prompt_family: corpus_cleaning
prompt_name: CLEANING_USER_PROMPT_TEMPLATE
source_file: scripts/corpus_cleaning/run_corpus_cleaning_judges.py
line_range: 116-145
placeholders: {article_id}, {article_text}
confidence_level: exact_canonical
notes: Verbatim from source. Python `{{...}}` curly-brace escapes unescape to single braces in the rendered prompt (shown here as single braces).
---

Evaluate the following scraped news article for non-article noise.

Article ID: {article_id}

--- BEGIN ARTICLE TEXT ---
{article_text}
--- END ARTICLE TEXT ---

Return exactly one JSON object with this structure (no markdown fences,
no prose before or after, all internal quotes properly escaped):

{
  "article_id": "{article_id}",
  "judge": "your_judge_name",
  "original_word_count": <integer>,
  "is_clean": <true or false>,
  "extraneous_content_found": [
    {
      "content_excerpt": "<exact passage>",
      "approximate_location": "<beginning | middle | end>",
      "type": "<type label>",
      "confidence": "<high | medium | low>"
    }
  ],
  "suggested_cleaned_text": "<cleaned text if is_clean=false, or empty string if is_clean=true>",
  "cleaned_word_count": <integer>,
  "concerns_or_notes": "<any additional notes or empty string>"
}
