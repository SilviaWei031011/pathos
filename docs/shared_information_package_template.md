# Shared Information Package Template

## Purpose

The shared information package (SIP) carries the detailed reportorial material extracted from a retained human news article. Combined with the event skeleton, it provides an LLM with a maximally fair information input for generating a comparable news article.

### Design Principle

**Maximize factual/reportorial information transfer. Minimize style transfer.**

The goal is to give models everything a reporter would know after covering the story, without telling them how to write it. This preserves the ability to observe each model's own news-writing patterns.

---

## Shared Information Package Schema

### 1. Event Summary

A 2-4 sentence factual summary of the event. Written in neutral informational prose. Not a lede — just a briefing.

```
event_summary : string
```

### 2. Reporting Materials Package

The detailed factual and reportorial content, organized into structured categories. This is the core information transfer layer.

```
key_entities:
  people     : list[{name, role, relevance}]
  organizations : list[{name, type, relevance}]
  locations  : list[{name, relevance}]

timeline : list[{time_reference, event_description}]

key_numbers : list[{figure, context}]
  # dollar amounts, counts, percentages, measurements, etc.

institutional_statements : list[{source, statement_content, context}]
  # official positions, government responses, agency announcements

affected_people : list[{who, how_affected, any_quotes}]
  # people impacted by the event, including interview material

expert_viewpoints : list[{source, affiliation, viewpoint_content}]
  # expert or official analysis, quotes, positions

background_facts : list[string]
  # prior events, historical context, relevant policy, legal context
  # only facts needed to understand the current event

disputes_and_uncertainties : list[{issue, competing_positions}]
  # unresolved factual questions, contested claims, ongoing investigations
```

### 3. Minimal Constraints

Genuinely minimal writing constraints. These define the genre and boundaries only — they do NOT prescribe structure, tone, narrative arc, or emotional register.

```
constraints:
  genre              : "reported journalistic article"
  factual_boundary   : "no invented facts beyond what is provided"
  target_word_count  : {min: 700, max: 1600}
  excluded_modes     : ["fiction", "creative writing", "personal essay"]
```

Note: the corpus includes articles ranging from straight reported news to more analytical or explanatory pieces. The genre constraint reflects this range — "reported journalistic article" covers the full spectrum. The excluded modes list rules out clearly incompatible forms, not the analytical or explanatory register some corpus articles themselves use.

Note on `target_word_count`: the 700–1600 range in the SIP constraint block is a wider acceptance envelope; the generation prompts themselves target the stricter 800–1500 band. The cleaned human reference texts range from 737 to 1488 words.

---

## What Is Extracted vs. What Is Not

### Extracted (maximize)
- All named entities with roles
- All quoted material (attributed to source, paraphrased if needed to avoid direct style transfer)
- All numbers, dates, measurements
- All institutional positions and responses
- All affected-population information
- All expert/official viewpoints
- All background facts needed for comprehension
- All unresolved questions or disputes

### Not Extracted (minimize style transfer)
- Original paragraph structure or ordering
- Original sentence phrasing (quotes are paraphrased to content, not copied verbatim)
- Rhetorical devices, metaphors, or distinctive word choices
- Emotional framing language
- Narrative-arc structure (lede → development → kicker)
- The human article's editorial emphasis or de-emphasis choices

---

## Design Notes

- Quotes from sources should be preserved as reported speech content (what was said and by whom), but paraphrased rather than copied verbatim, to avoid transplanting the human journalist's exact quote-selection and phrasing choices.
- `key_numbers` should include ALL quantitative information from the article.
- `background_facts` should be limited to what a reader needs to understand this specific event — not a general topic primer.
- The `constraints` section is deliberately minimal. It tells the model WHAT KIND of text to produce, not HOW to write it. The genre value reflects the actual corpus range — reported journalistic articles, which may include analytical or explanatory elements — rather than a strict hard-news-only characterization.
- There are no instructions about narrative arc, emotional tone, framing strategy, or structural choices. Those are properties we want to observe in the model output, not prescribe.
