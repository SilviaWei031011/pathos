---
prompt_family: generation
prompt_name: USER_PROMPT_SKELETON_ONLY
source_file: scripts/generation/run_generation.py
line_range: 141-165
used_with: condition = "skeleton_only"
placeholders: {skeleton_text} — human-readable event skeleton rendered by render_skeleton()
confidence_level: exact_canonical
notes: Verbatim from source. {skeleton_text} is interpolated from render_skeleton() which emits `label: value` lines for fields event_id, topic, headline_event, date_or_period, primary_location, secondary_locations, core_actors, trigger, key_developments, institutional_responses, human_impact, unresolved.
---

## Writing task

Write a news-domain journalistic text based on the event information below.

- Genre: news-domain journalistic text — this may be reported, analytical, or explanatory in character, as the materials and topic warrant; do not write fiction, a personal essay, or a free-standing opinion piece
- Target length: 800–1500 words
- Keep the text anchored in the current event and its reported developments
- Background and interpretive material may be included where relevant, but should remain connected to reporting of the present event, not drift into a free-standing opinion or commentary piece
- Do not invent any facts, people, numbers, or events beyond what is provided

---

## Event information

{skeleton_text}

---

Write the article now.
