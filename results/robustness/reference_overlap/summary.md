# Verbatim overlap between Skeleton-Only articles and their reference articles

Shares are shares of an article's words that lie inside word n-grams shared with its reference. Definitions are in the script docstring.

## n = 5

| Model | References | Shared, mean | Shared and absent from the Skeleton, mean | Median | Max | Longest run absent from the Skeleton, mean | Max |
|---|---|---:|---:|---:|---:|---:|---:|
| GPT-5.4 | before 2025 (7 references) | 0.0604 | 0.0209 | 0.0217 | 0.0421 | 7.7 | 14 |
| GPT-5.4 | 2025 or later (83 references) | 0.0468 | 0.0175 | 0.0151 | 0.0593 | 6.6 | 13 |
| Opus 4.7 | before 2025 (7 references) | 0.0718 | 0.0375 | 0.0444 | 0.0566 | 8.9 | 13 |
| Opus 4.7 | 2025 or later (83 references) | 0.0501 | 0.0240 | 0.0212 | 0.0729 | 7.1 | 16 |
| Sonnet 4.6 | before 2025 (7 references) | 0.0583 | 0.0243 | 0.0220 | 0.0484 | 6.7 | 12 |
| Sonnet 4.6 | 2025 or later (83 references) | 0.0412 | 0.0184 | 0.0167 | 0.0588 | 6.9 | 16 |
| Gemini 3.1 Pro | before 2025 (7 references) | 0.0714 | 0.0354 | 0.0325 | 0.0614 | 8.0 | 12 |
| Gemini 3.1 Pro | 2025 or later (83 references) | 0.0467 | 0.0218 | 0.0193 | 0.0727 | 6.7 | 12 |
| DeepSeek-V3.2 | before 2025 (7 references) | 0.0610 | 0.0308 | 0.0405 | 0.0441 | 6.3 | 9 |
| DeepSeek-V3.2 | 2025 or later (83 references) | 0.0471 | 0.0242 | 0.0210 | 0.0632 | 6.9 | 13 |
| Qwen3-Max | before 2025 (7 references) | 0.0565 | 0.0287 | 0.0272 | 0.0535 | 9.7 | 12 |
| Qwen3-Max | 2025 or later (83 references) | 0.0376 | 0.0192 | 0.0164 | 0.0652 | 6.3 | 27 |
| All six models | before 2025 (7 references) | 0.0632 | 0.0296 | 0.0292 | 0.0614 | 7.9 | 14 |
| All six models | 2025 or later (83 references) | 0.0449 | 0.0208 | 0.0178 | 0.0729 | 6.7 | 27 |

## n = 8

| Model | References | Shared, mean | Shared and absent from the Skeleton, mean | Median | Max | Longest run absent from the Skeleton, mean | Max |
|---|---|---:|---:|---:|---:|---:|---:|
| GPT-5.4 | before 2025 (7 references) | 0.0203 | 0.0102 | 0.0000 | 0.0421 | 5.1 | 14 |
| GPT-5.4 | 2025 or later (83 references) | 0.0128 | 0.0054 | 0.0000 | 0.0328 | 4.4 | 18 |
| Opus 4.7 | before 2025 (7 references) | 0.0261 | 0.0176 | 0.0161 | 0.0606 | 6.9 | 13 |
| Opus 4.7 | 2025 or later (83 references) | 0.0141 | 0.0079 | 0.0078 | 0.0374 | 5.5 | 16 |
| Sonnet 4.6 | before 2025 (7 references) | 0.0144 | 0.0086 | 0.0070 | 0.0375 | 5.4 | 13 |
| Sonnet 4.6 | 2025 or later (83 references) | 0.0104 | 0.0053 | 0.0000 | 0.0260 | 4.4 | 16 |
| Gemini 3.1 Pro | before 2025 (7 references) | 0.0223 | 0.0178 | 0.0000 | 0.0575 | 5.3 | 14 |
| Gemini 3.1 Pro | 2025 or later (83 references) | 0.0135 | 0.0079 | 0.0068 | 0.0470 | 4.9 | 14 |
| DeepSeek-V3.2 | before 2025 (7 references) | 0.0171 | 0.0122 | 0.0087 | 0.0400 | 5.1 | 12 |
| DeepSeek-V3.2 | 2025 or later (83 references) | 0.0137 | 0.0078 | 0.0076 | 0.0442 | 5.0 | 16 |
| Qwen3-Max | before 2025 (7 references) | 0.0172 | 0.0138 | 0.0112 | 0.0309 | 10.0 | 14 |
| Qwen3-Max | 2025 or later (83 references) | 0.0099 | 0.0056 | 0.0000 | 0.0333 | 4.3 | 27 |
| All six models | before 2025 (7 references) | 0.0196 | 0.0134 | 0.0081 | 0.0606 | 6.3 | 14 |
| All six models | 2025 or later (83 references) | 0.0124 | 0.0067 | 0.0059 | 0.0470 | 4.7 | 27 |

## Longest runs shared with the reference and absent from the Skeleton (n = 8)

| References | Words | Reference | Year | Model | Text |
|---|---:|---|---:|---|---|
| before 2025 (7 references) | 14 | DAA_010 | 2022 | GPT-5.4 | in southern spain more than 3 200 people fled fires in the mijas hills |
| before 2025 (7 references) | 14 | ENV_010 | 2023 | Gemini 3.1 Pro | by hassaan ghazali an investment manager at the uae independent climate change accelerators uicca |
| before 2025 (7 references) | 14 | ENV_010 | 2023 | Qwen3-Max | by hassaan ghazali an investment manager at the uae independent climate change accelerators uicca |
| before 2025 (7 references) | 13 | ENV_010 | 2023 | GPT-5.4 | by hassaan ghazali an investment manager at the uae independent climate change accelerators |
| before 2025 (7 references) | 13 | ENV_010 | 2023 | Opus 4.7 | by hassaan ghazali an investment manager at the uae independent climate change accelerators |
| before 2025 (7 references) | 13 | ENV_010 | 2023 | Sonnet 4.6 | by hassaan ghazali an investment manager at the uae independent climate change accelerators |
| before 2025 (7 references) | 12 | DAA_010 | 2022 | Gemini 3.1 Pro | in italy the government has declared a state of emergency in the |
| before 2025 (7 references) | 12 | ENV_010 | 2023 | DeepSeek-V3.2 | uk backed projects worth 49 million pounds 62 million would be announced |
| before 2025 (7 references) | 11 | CLJ_010 | 2022 | Qwen3-Max | to undergo two years of hormone therapy or genital surgery before |
| before 2025 (7 references) | 11 | DAA_007 | 2011 | Gemini 3.1 Pro | 7 545 people have been evacuated and at least 58 people |
| 2025 or later (83 references) | 27 | SAT_002 | 2025 | Qwen3-Max | [reference text withheld: 27 words, sha256 701e230965fb45b14c44d0ada1954c4790b2c0f7dcdc65edbedcb22d3aa31c3d] |
| 2025 or later (83 references) | 18 | ENV_004 | 2026 | GPT-5.4 | with pact collective a nonprofit that collects hard to recycle beauty packaging through in store bins carly snider |
| 2025 or later (83 references) | 16 | CLJ_002 | 2026 | Opus 4.7 | step of publishing an open letter from an anonymous investigative judge who warned that belgium was |
| 2025 or later (83 references) | 16 | CLJ_002 | 2026 | Sonnet 4.6 | the antwerp court took the unusual step of publishing an open letter from an anonymous investigative |
| 2025 or later (83 references) | 16 | EBF_002 | 2026 | Sonnet 4.6 | for a week brent crude the international benchmark climbed as high as 119 50 a barrel |
| 2025 or later (83 references) | 16 | EBF_003 | 2026 | DeepSeek-V3.2 | said lori wallach director of the rethink trade program at the american economic liberties project the |
| 2025 or later (83 references) | 15 | CLJ_008 | 2026 | DeepSeek-V3.2 | in may 2024 section 18 of the victim and prisoners act 2024 jade's law was |
| 2025 or later (83 references) | 14 | POL_009 | 2026 | Opus 4.7 | asked the government not to publish certain documents in order not to prejudice its |
| 2025 or later (83 references) | 14 | UCW_002 | 2026 | Gemini 3.1 Pro | israeli strike on one of its ambulances in the tyre district of south lebanon |
| 2025 or later (83 references) | 13 | CLJ_009 | 2026 | GPT-5.4 | reduce the number of police forces in england and wales from 43 to |
