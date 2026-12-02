"""RoBERTa + DeBERTa 28-class GoEmotions inference.

Two transformer classifiers produce per-segment 28-class probability vectors:
SamLowe/roberta-base-go_emotions (primary BERT) and
mrm8488/deberta-v3-small-goemotions (architecturally-independent secondary).
The 28-class outputs feed the Demszky 28→7 standard-Ekman-7 mapping in
llm_judge/cross_method_robustness.py, used as the BERT robustness
comparison against the primary LLM-judge Ekman-7 path.
"""
from __future__ import annotations

import os
from typing import List, Tuple

import numpy as np
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer


# Canonical 28-class label order (GoEmotions taxonomy).
GOEMOTIONS_LABELS: List[str] = [
    "admiration", "amusement", "anger", "annoyance", "approval", "caring", "confusion",
    "curiosity", "desire", "disappointment", "disapproval", "disgust", "embarrassment",
    "excitement", "fear", "gratitude", "grief", "joy", "love", "nervousness", "optimism",
    "pride", "realization", "relief", "remorse", "sadness", "surprise", "neutral",
]


def resolve_label_names(model) -> List[str]:
    """Resolve id2label to the 28-class GoEmotions taxonomy. If id2label is LABEL_0..N, fall back to canonical order.
    If model's labels match canonical (case-insensitive) but in different order, return in model order so we can reindex.
    """
    id2label = getattr(getattr(model, "config", None), "id2label", None) or {}
    n = getattr(model.config, "num_labels", 0)
    names = [id2label.get(i, str(i)) for i in range(n)]
    # LABEL_N placeholders → use canonical
    if len(names) == 28 and all(isinstance(x, str) and x.upper().startswith("LABEL_") for x in names):
        return list(GOEMOTIONS_LABELS)
    return names


def canonical_reindex_map(model_labels: List[str]) -> List[int]:
    """For each canonical GOEMOTIONS_LABELS index i, return the index j in model_labels."""
    lower = [s.lower() for s in model_labels]
    idx = []
    for lab in GOEMOTIONS_LABELS:
        if lab in lower:
            idx.append(lower.index(lab))
        else:
            raise ValueError(f"Model labels missing canonical label '{lab}': {model_labels}")
    return idx


class GoEmotionsClassifier:
    def __init__(self, model_id: str, device: str = "cpu", batch_size: int = 16):
        self.model_id = model_id
        self.tokenizer = AutoTokenizer.from_pretrained(model_id)
        self.model = AutoModelForSequenceClassification.from_pretrained(model_id)
        if device == "mps" and torch.backends.mps.is_available():
            self.device = torch.device("mps")
        else:
            self.device = torch.device("cpu")
        self.model.to(self.device)
        self.model.eval()
        self.batch_size = batch_size

        # Resolve labels + reindex map to canonical order
        self.model_labels = resolve_label_names(self.model)
        if len(self.model_labels) != 28:
            raise ValueError(f"Model {model_id} has {len(self.model_labels)} labels, expected 28.")
        self.reindex = canonical_reindex_map(self.model_labels)

        # Revision hash (HF snapshot hash). Best-effort: read from cache symlink.
        self.revision = self._resolve_revision()

    def _resolve_revision(self) -> str:
        cache_dir = os.path.expanduser("~/.cache/huggingface/hub")
        repo_slug = "models--" + self.model_id.replace("/", "--")
        refs_main = os.path.join(cache_dir, repo_slug, "refs", "main")
        if os.path.exists(refs_main):
            with open(refs_main) as f:
                return f.read().strip()
        return "unknown"

    def classify_batch(self, texts: List[str]) -> np.ndarray:
        """Return (N, 28) array of probabilities in canonical GOEMOTIONS_LABELS order."""
        all_probs: List[np.ndarray] = []
        is_deberta = "deberta" in self.model_id.lower()
        with torch.no_grad():
            for start in range(0, len(texts), self.batch_size):
                batch = texts[start:start + self.batch_size]
                enc = self.tokenizer(batch, truncation=True, padding=True, return_tensors="pt")
                enc = {k: v.to(self.device) for k, v in enc.items()}
                logits = self.model(**enc).logits

                # 28-class: try problem_type first, else fall back to best-of heuristic.
                problem_type = str(getattr(self.model.config, "problem_type", None) or "").lower()
                if "multi_label" in problem_type:
                    scores = torch.sigmoid(logits)
                else:
                    scores = torch.softmax(logits, dim=-1)

                # Normalize per-row so cluster sums are comparable. For DeBERTa (which often behaves multi-label
                # even when not declared as such), force row-normalization if sum >> 1.
                row_sums = scores.sum(dim=-1, keepdim=True).clamp_min(1e-12)
                if is_deberta and float(row_sums.mean().item()) > 2.0:
                    scores = scores / row_sums
                else:
                    scores = scores / row_sums
                all_probs.append(scores.cpu().numpy())
        arr = np.concatenate(all_probs, axis=0) if all_probs else np.zeros((0, 28))
        # Reindex to canonical 28-class order
        arr = arr[:, self.reindex]
        return arr
