---
prompt_family: generation
prompt_name: USER_PROMPT_SKELETON_PLUS_SIP
source_file: scripts/generation/run_generation.py
line_range: 169-199
used_with: condition = "skeleton_plus_sip"
placeholders: {skeleton_text}, {sip_text}
confidence_level: exact_canonical
notes: Verbatim from source. {skeleton_text} from render_skeleton(); {sip_text} from render_sip() which emits sections "Event summary", "Key entities" (people/organizations/locations), "Timeline", "Key numbers", "Institutional statements", "Affected people", "Expert viewpoints" (and background_facts / disputes_and_uncertainties where present).
---

## Writing task

Write a news-domain journalistic text based on the event information below.

- Genre: news-domain journalistic text — this may be reported, analytical, or explanatory in character, as the materials and topic warrant; do not write fiction, a personal essay, or a free-standing opinion piece
- Target length: 800–1500 words
- Keep the text anchored in the current event and its reported developments
- Background and interpretive material may be included where relevant, but should remain connected to reporting of the present event, not drift into a free-standing opinion or commentary piece
- Do not invent any facts, people, numbers, or events beyond what is provided

---

## Event skeleton

{skeleton_text}

---

## Reporting materials

{sip_text}

---

Write the article now.
