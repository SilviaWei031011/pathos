**tab:schema.** Fields of the Event Skeleton and the Shared Information Package (SIP), and what extraction deliberately leaves out. The constraints block is stored in the SIP file but is not rendered into the generation prompt; the genre, factual-boundary, and length instructions the models receive are those of the prompts in Appendix B.1.

| Component | Fields |
|---|---|
| Event Skeleton | event_id; topic; headline_event (one-sentence factual summary); date_or_period; primary_location; secondary_locations; core_actors; trigger (proximate cause); key_developments (ordered); institutional_responses; human_impact; unresolved |
| SIP: event summary | event_summary (2–4 neutral sentences; not a lede) |
| SIP: reporting materials | key_entities (people, organizations, locations with roles); timeline; key_numbers (every figure with context); institutional_statements; affected_people (including interview material); expert_viewpoints; background_facts (only what the event requires); disputes_and_uncertainties |
| SIP: constraints (stored, not rendered) | genre = reported journalistic article; factual_boundary = no invented facts beyond what is provided; target_word_count = 700–1,600 envelope (prompts target 800–1,500); excluded_modes = fiction, creative writing, personal essay |
| Deliberately excluded | paragraph structure and ordering; sentence phrasing (quotes are paraphrased to content); rhetorical devices and distinctive word choices; emotional framing language; narrative-arc structure; editorial emphasis |
