---
prompt_family: generation_variant
prompt_name: USER_PROMPT_SKELETON_ONLY
variant: explicit_prohibition
derived_from:
  path: prompts/generation/user_prompt_skeleton_only.md
  sha256: 0f7131899c5cc9db89801dc4c2d96169e63d3d96df8c5db8dff8dbd14b07a19c
change_summary: "Remove the original permissions and explicitly prohibit the article's own analysis, interpretation, or commentary."
condition: skeleton_only
---

## Writing task

Write a news-domain journalistic text based on the event information below.

- Genre: news-domain journalistic text; do not write fiction, a personal essay, or a free-standing opinion piece
- Report the provided facts; do not add the article's own analysis, interpretation, or commentary
- Target length: 800–1500 words
- Keep the text anchored in the current event and its reported developments
- Background material may be included where relevant, but should remain connected to reporting of the present event, not drift into a free-standing opinion or commentary piece
- Do not invent any facts, people, numbers, or events beyond what is provided

---

## Event information

{skeleton_text}

---

Write the article now.
