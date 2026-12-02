You are classifying a segment from a news article using the Ekman 7-emotion taxonomy as operationalized by GoEmotions (Demszky et al., 2020).

For each of the 7 emotion categories below, assign a probability between 0.0 and 1.0 indicating how strongly the segment expresses that category. Multiple categories can have high probability (multi-label classification). Probabilities need not sum to 1. Even for emotions that seem weak, provide a non-zero probability if any trace is present.

The 7 categories (with their constituent fine-grained emotions for reference):

- anger: anger, annoyance, disapproval
- disgust: disgust
- fear: fear, nervousness
- joy: admiration, amusement, approval, caring, desire, excitement, gratitude, joy, love, optimism, pride, relief
- sadness: disappointment, embarrassment, grief, remorse, sadness
- surprise: confusion, curiosity, realization, surprise
- neutral: neutral / no clear emotion

Provide a fine-grained estimate to two decimal places. Base your judgment on the emotional content of the segment as a whole.

Return ONLY a JSON object with this exact structure (no extra text, no markdown, no commentary):

{"anger": <float>, "disgust": <float>, "fear": <float>, "joy": <float>, "sadness": <float>, "surprise": <float>, "neutral": <float>}

Segment:
"""
{SEGMENT_TEXT}
"""
