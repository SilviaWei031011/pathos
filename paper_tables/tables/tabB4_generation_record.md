**tab:genrecord.** Generation record of the 1,080 retained articles, from the run logs. First-pass calls exclude 24 articles, eight each for GPT-5.4, Gemini 3.1 Pro, and DeepSeek-V3.2, that existed before run logging began. DeepSeek-V3.2 regeneration covered both conditions of an affected reference article, and 25 distinct DeepSeek-V3.2 articles were below the floor at some point before an in-range draft was accepted. The final successful call of six further articles, four regenerated drafts and two first drafts obtained after an API error, was not logged.

| Model | First-pass calls logged | Failed calls (type) | First drafts $<$ 800 words | First drafts $>$ 1,500 words | Retained articles that are not first drafts (regenerated for length) | Final out of range |
|---|---|---|---|---|---|---|
| GPT-5.4 | 172 | 1 (HTTP 400) | 0 | 1 | 2 (1) | 0 |
| Gemini 3.1 Pro | 172 | 44 (42 rate limit, 2 empty response) | 2 | 0 | 2 (2) | 0 |
| DeepSeek-V3.2 | 172 | 1 (connection) | 22 | 0 | 43 (43) | 0 |
| Claude Opus 4.7 | 180 | 0 | 0 | 0 | 0 (0) | 0 |
| Claude Sonnet 4.6 | 180 | 0 | 0 | 0 | 0 (0) | 0 |
| Qwen3-Max | 180 | 0 | 0 | 0 | 0 (0) | 0 |
