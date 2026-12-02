**tab:models.** Generation models: provider endpoint, exact API identifier, decoding parameters, and reasoning configuration. Main-corpus generation calls were made between 21 March and 25 April 2026 with the shared system prompt and condition-specific user prompt of Appendix B.1. The reasoning column states what each request sent and the provider's documented default for that endpoint.

| Model | Provider (endpoint) | API identifier | Temp. | Max output tokens | Reasoning / thinking | Notes |
|---|---|---|---|---|---|---|
| GPT-5.4 | OpenAI (Chat Completions API) | gpt-5.4 | 0.7 | 2,500 | reasoning_effort not set; documented default for this model is none (no reasoning) |  |
| Gemini 3.1 Pro | Google (Vertex AI) | gemini-3.1-pro-preview | 0.7 | 8,192 | no thinking configuration; thinking is on by default at thinking_level HIGH and cannot be turned off for this model |  |
| DeepSeek-V3.2 | DeepSeek (OpenAI-compatible API) | deepseek-chat | 0.7 | 4,096 | deepseek-chat is the non-thinking mode of V3.2; no thinking parameter set | rolling alias; all calls on 16 Apr 2026, when it resolved to V3.2 |
| Claude Sonnet 4.6 | Anthropic (Messages API) | claude-sonnet-4-6 | 0.7 | 4,096 | no thinking parameter; thinking off by default |  |
| Claude Opus 4.7 | Anthropic (Messages API) | claude-opus-4-7 | provider default | 4,096 | no thinking parameter; thinking off by default | API rejects temperature, top_p, top_k |
| Qwen3-Max | Alibaba Cloud (DashScope, OpenAI-compatible) | qwen3-max-2026-01-23 | 0.7 | 4,096 | enable_thinking = False, set explicitly; also the documented default | dated snapshot |
