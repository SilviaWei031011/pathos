"""Sentence-aware K-segmentation; see docs/emotion_dynamics_methodology.md §3.

spaCy en_core_web_sm establishes sentence boundaries; segments grow by
appending whole sentences until reaching the per-segment word-count target
(total_words / K). Deterministic given input text.
"""
from __future__ import annotations

from typing import List, Dict, Any

import spacy


_NLP = None


def get_nlp():
    global _NLP
    if _NLP is None:
        # Disable parser + NER for speed; only need sentence boundaries + tokenization.
        # Use `sentencizer` component for sentence boundaries.
        _NLP = spacy.load("en_core_web_sm", disable=["ner", "lemmatizer", "attribute_ruler"])
    return _NLP


def _sentence_word_counts(doc) -> List[int]:
    counts = []
    for sent in doc.sents:
        # Word count = non-whitespace, non-punctuation alpha/numeric tokens
        n = sum(1 for t in sent if not t.is_space and not t.is_punct)
        counts.append(n)
    return counts


def segment_article(text: str, K: int = 8) -> Dict[str, Any]:
    """Split article into K sentence-aware segments with approximately equal word counts.

    Returns dict with keys:
      - K, total_word_count, total_sentence_count
      - segments: list of K dicts, each {segment_idx (1..K), word_count, sentence_indices, text}

    Algorithm: compute cumulative word counts per sentence. For each boundary k in [1..K-1],
    choose the sentence boundary nearest to target = k * total_words / K (ties break toward
    the left). Last segment takes whatever remains.
    """
    nlp = get_nlp()
    doc = nlp(text)
    sentences = list(doc.sents)
    sent_word_counts = _sentence_word_counts(doc)
    total_words = sum(sent_word_counts)
    n_sents = len(sentences)

    if n_sents < K:
        raise ValueError(
            f"Article has only {n_sents} sentences, fewer than K={K}. Cannot segment."
        )
    if total_words == 0:
        raise ValueError("Article contains no words.")

    # Cumulative word counts after each sentence (cumsum[i] = words in sentences[0..i])
    cumsum = []
    running = 0
    for n in sent_word_counts:
        running += n
        cumsum.append(running)

    # Choose K-1 boundaries among sentence end indices [0..n_sents-2] (can't end at the last sentence).
    targets = [k * total_words / K for k in range(1, K)]

    boundaries = []  # boundary b means segments k ends at sentence index b (inclusive)
    cursor = 0
    for t in targets:
        # Find the sentence boundary in [cursor, n_sents - (K - len(boundaries) - 1) - 1] closest to t.
        # We need at least one sentence remaining for each subsequent segment, including the last.
        segments_left_after_this = K - len(boundaries) - 1  # how many more boundaries will be placed + last
        # After placing this boundary at index b, we need n_sents - 1 - b >= segments_left_after_this sentences to fit.
        # i.e. b <= n_sents - 1 - segments_left_after_this
        max_b = n_sents - 1 - segments_left_after_this
        min_b = cursor  # must be after previous boundary
        if min_b > max_b:
            raise ValueError(
                f"Cannot allocate {K} segments across {n_sents} sentences; conflict at boundary {len(boundaries)+1}."
            )
        # Candidates: b in [min_b, max_b]. Pick the one whose cumsum[b] is closest to t.
        best_b = min_b
        best_dist = abs(cumsum[min_b] - t)
        for b in range(min_b, max_b + 1):
            d = abs(cumsum[b] - t)
            if d < best_dist:
                best_dist = d
                best_b = b
        boundaries.append(best_b)
        cursor = best_b + 1

    # Now split sentences into K segments using boundaries.
    segments = []
    start = 0
    for k in range(K):
        if k < K - 1:
            end = boundaries[k]  # inclusive
        else:
            end = n_sents - 1
        sent_indices = list(range(start, end + 1))
        seg_text = " ".join(sentences[i].text.strip() for i in sent_indices)
        seg_word_count = sum(sent_word_counts[i] for i in sent_indices)
        segments.append({
            "segment_idx": k + 1,
            "word_count": seg_word_count,
            "sentence_indices": sent_indices,
            "text": seg_text,
        })
        start = end + 1

    return {
        "K": K,
        "total_word_count": total_words,
        "total_sentence_count": n_sents,
        "segments": segments,
    }


if __name__ == "__main__":
    import sys
    with open(sys.argv[1]) as f:
        t = f.read()
    out = segment_article(t, K=8)
    print(f"total_words={out['total_word_count']}, total_sents={out['total_sentence_count']}")
    for s in out["segments"]:
        print(f"  seg {s['segment_idx']}: {s['word_count']} words, {len(s['sentence_indices'])} sentences")
