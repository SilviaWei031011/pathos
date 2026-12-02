# Event Skeleton Template

## Purpose

The event skeleton is the standardized structural layer of the extraction framework. It captures WHAT HAPPENED in a form that is outlet-neutral and style-neutral.

The skeleton is extracted from a retained human news article and later provided to LLMs as part of a shared information package, so that model-generated articles can be compared to the human original under matched information conditions.

The skeleton does NOT carry writing-style information. It is a factual scaffold only.

---

## Event Skeleton Schema

```
event_id          : string    # equals the final_id / filename stem (e.g. POL_001)
topic             : string    # one of the 9 benchmark topics
headline_event    : string    # one-sentence factual summary of what happened
date_or_period    : string    # when the event occurred or was reported
primary_location  : string    # where the event primarily took place
secondary_locations : list[string]  # other relevant locations (may be empty)
core_actors       : list[string]    # key people, organizations, entities involved
trigger           : string    # what precipitated the event
key_developments  : list[string]    # ordered sequence of main factual developments
institutional_responses : list[string]  # responses by governments, agencies, organizations
human_impact      : string    # effects on affected populations or communities
unresolved        : string    # what remains uncertain, disputed, or ongoing
```

---

## Design Notes

- All fields should contain factual content only, not editorial interpretation.
- `key_developments` should be ordered chronologically or by logical sequence.
- `trigger` is the proximate cause, not deep background.
- `unresolved` captures genuine uncertainty, not rhetorical hedging.
- Narrative structure is deliberately excluded from the extraction. It is a writing-level property we want to observe in downstream outputs, not prescribe to models.

---

## Relationship to Other Components

The event skeleton is one of two extraction outputs. The other is the shared information package, which carries the detailed reportorial material (quotes, numbers, expert viewpoints, background facts, etc.).

Together they form the complete information input for LLM article generation.
