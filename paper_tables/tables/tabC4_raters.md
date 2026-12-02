**tab:raters.** The three LLM raters: endpoint, exact model identifier, decoding settings, and access period, by track.

| Rater | Track | Endpoint | Model identifier | Settings | Accessed |
|---|---|---|---|---|---|
| GPT-5.4 | Emotion Dynamics | OpenAI Responses API | gpt-5.4 (returned gpt-5.4-2026-03-05) | reasoning off; temperature not exposed; maximum output tokens: 512 | May and September 2026 |
|  | Reader Emotional Distance | OpenAI Chat Completions API | gpt-5.4 | temperature 0; 3 runs per article | May and September 2026 |
| Claude Sonnet 4.6 | Emotion Dynamics | Anthropic API (22% of calls via an OpenRouter endpoint to the same model) | claude-sonnet-4-6 | temperature 0; maximum output tokens: 512 | May and September 2026 |
|  | Reader Emotional Distance | Anthropic API (4% of calls via an OpenRouter endpoint to the same model) | claude-sonnet-4-6 | temperature 0; 3 runs per article | May and September 2026 |
| DeepSeek V4 Pro | Emotion Dynamics | DeepSeek API | deepseek-v4-pro | temperature 0; thinking off; maximum output tokens: 512 | July and September 2026 |
|  | Reader Emotional Distance | DeepSeek API | deepseek-v4-pro | temperature 0; thinking off; 3 runs per article | July and September 2026 |
