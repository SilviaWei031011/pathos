**tab:release.** Contents of the PATHOS release.

| Component | Contents | Status |
|---|---|---|
| Human reference corpus | Manifest of the 90 articles: identifier, topic, outlet, title, URL, publication date, word count; segment boundaries and per-segment hashes | Released |
|  | Article texts and their segment texts | Withheld (copyright; takedown clause applies to all derived records) |
| Fact extraction | 90 Event Skeletons and 90 Shared Information Packages (JSON); extraction-review scores and adjudication notes (evidence quotes replaced by hashes) | Released |
| Generated articles | 1,080 articles (6 LLMs × 2 conditions × 90 reference articles) with model, condition, and reference-article identifier; quality-audit judgments | Released |
| Prompts | Corpus cleaning, extraction, extraction review, generation (system and both user prompts), VAD and Ekman-7 rating, distance questionnaire, quality audit | Released |
| Code | Scripts for article collection from the four outlets, fact extraction, generation, and scoring | Released |
| Emotion Dynamics track | Per-rater segment scores (3 raters × VAD and Ekman-7), consensus scores, article-level metrics, inter-rater and stability statistics, BERT 28-class outputs, K = 16 subset, per-call API ledger | Released |
| Reader Emotional Distance track | All rater responses with scores and rationales (1,170 articles × 3 raters × 3 runs), per-item medians, dimension scores, agreement statistics | Released |
| Analyses | Significance results, cross-track correlations, the script and JSON of every number in the paper, table-generation scripts | Released |
| Human validation | Annotation instrument, task mapping, de-identified responses of the seven annotators, agreement statistics and the script that recomputes them | Released |
|  | Annotation packets containing human article text | Withheld |

*Note.* Code is released under the MIT License; annotations, scores, and generated articles under CC BY 4.0. Any record derived from a human article is removed on request of its publisher.
