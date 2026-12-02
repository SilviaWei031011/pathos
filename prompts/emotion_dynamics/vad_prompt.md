You are evaluating a segment from a news article on three emotional dimensions: Valence, Arousal, and Dominance.

Rate the segment on each dimension using a continuous scale from 0.0 to 1.0:

- Valence: 0.0 = extremely negative/unpleasant; 0.5 = neutral; 1.0 = extremely positive/pleasant.
- Arousal: 0.0 = completely calm/low-energy; 0.5 = moderate; 1.0 = highly intense/activating.
- Dominance: 0.0 = the content conveys powerlessness/submission; 0.5 = neutral; 1.0 = strong control/dominance.

Provide a fine-grained estimate to two decimal places. Base your judgment on the emotional content of the segment as a whole, not on any single word.

Return ONLY a JSON object with this exact structure (no extra text, no markdown, no commentary):

{"valence": <float>, "arousal": <float>, "dominance": <float>}

Segment:
"""
{SEGMENT_TEXT}
"""
