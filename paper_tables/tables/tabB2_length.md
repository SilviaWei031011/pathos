**tab:length.** Mean length and structure of generated articles by model and condition, with the human reference.

| Model | Condition | Words | Range | Paragraphs | Sentences |
|---|---|---|---|---|---|
| GPT-5.4 | SO | 1201 | 981–1396 | 20.6 | 53.7 |
|  | SIP | 1277 | 992–1443 | 21.8 | 57.3 |
| Gemini 3.1 Pro | SO | 976 | 816–1169 | 14.2 | 42.3 |
|  | SIP | 1043 | 849–1229 | 16.7 | 47.0 |
| DeepSeek-V3.2 | SO | 912 | 801–1099 | 17.1 | 44.2 |
|  | SIP | 970 | 803–1228 | 19.1 | 45.7 |
| Claude Sonnet 4.6 | SO | 1210 | 959–1404 | 25.9 | 52.6 |
|  | SIP | 1210 | 944–1458 | 26.4 | 55.3 |
| Claude Opus 4.7 | SO | 1035 | 938–1147 | 22.1 | 44.1 |
|  | SIP | 1054 | 926–1171 | 22.3 | 46.9 |
| Qwen3-Max | SO | 984 | 802–1195 | 18.7 | 47.4 |
|  | SIP | 953 | 821–1102 | 18.2 | 46.2 |
| Human reference | — | 999 | 737–1488 | 23.6 | 44.2 |

*Note.* n = 90 articles per row. Words are whitespace tokens; all 1,080 generated articles fall inside the 800–1,500-word target. Paragraphs are newline-separated blocks, the native unit of LLM output; human paragraphs follow the cleaned source structure.
