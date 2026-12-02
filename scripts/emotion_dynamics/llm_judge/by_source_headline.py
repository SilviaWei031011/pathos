"""Diagnostic/helper by-source emotion-dynamics headline on K=8 consensus.

For each of the 1,170 articles in the K=8 corpus, compute article-level
emotional_entropy (Shannon entropy, base 2, of segment-argmax distribution)
and helper summaries used for source-level diagnostics.

This script is not the canonical methodology §6 implementation of arc-shape
metrics. Canonical VAD arc metrics are implemented in
scripts/emotion_dynamics/core/structural_metrics.py and written through the
article-metric pipeline. The non-entropy helper columns here should be read as
diagnostic summaries only.

Output:
  results/emotion_dynamics/llm_judge/by_source_headline_K8.csv
  results/emotion_dynamics/llm_judge/by_source_headline_K8_summary.csv
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd

RELEASE_ROOT = Path(__file__).resolve().parents[3]
PARSED = RELEASE_ROOT / "results" / "emotion_dynamics" / "llm_judge"

# Reuse the canonical methodology §6 peak/variability definitions.
sys.path.insert(0, str(RELEASE_ROOT / "scripts" / "emotion_dynamics" / "core"))
from structural_metrics import interior_peaks  # noqa: E402

VAD_DIMS = ["valence", "arousal", "dominance"]
EKMAN7_DIMS = ["anger", "disgust", "fear", "joy", "sadness", "surprise", "neutral"]
ALL_DIMS = VAD_DIMS + EKMAN7_DIMS
K = 8


def article_dim_metrics(values: np.ndarray) -> Dict[str, float]:
    variability = float(np.std(values, ddof=0))
    argmax_idx = int(np.argmax(values))
    peak_position = (argmax_idx + 1) / K
    mean_v = float(np.mean(values))
    std_v = float(np.std(values, ddof=0))
    delta = 0.5 * std_v
    peaks = interior_peaks(values, mean_A=mean_v, delta=delta)
    peak_count = len(peaks)
    return {
        "variability": variability,
        "peak_position": peak_position,
        "peak_count": float(peak_count),
        "range": float(values.max() - values.min()),
    }


def shannon_entropy_argmax(seg_array: np.ndarray, n_cats: int) -> float:
    argmax_idx = np.argmax(seg_array, axis=1)
    counts = np.bincount(argmax_idx, minlength=n_cats).astype(float)
    probs = counts / counts.sum()
    nz = probs[probs > 0]
    return float(-np.sum(nz * np.log2(nz)))


def main() -> None:
    vad = pd.read_csv(PARSED / "consensus_vad_K8.csv")
    eka = pd.read_csv(PARSED / "consensus_ekman7_K8.csv")
    assert len(vad) == 9360 and len(eka) == 9360

    art_uids = sorted(vad["article_uid"].unique())
    assert len(art_uids) == 1170

    rows: List[Dict] = []
    for art_uid in art_uids:
        v_sub = vad[vad["article_uid"] == art_uid].sort_values("segment_idx")
        e_sub = eka[eka["article_uid"] == art_uid].sort_values("segment_idx")
        source = v_sub.iloc[0]["source"]
        condition = v_sub.iloc[0]["condition"] if pd.notna(v_sub.iloc[0]["condition"]) else ""

        per_dim_metrics: Dict[str, Dict[str, float]] = {}
        for dim in VAD_DIMS:
            per_dim_metrics[dim] = article_dim_metrics(v_sub[dim].to_numpy())
        for dim in EKMAN7_DIMS:
            per_dim_metrics[dim] = article_dim_metrics(e_sub[dim].to_numpy())

        # Aggregates across dim groups
        def avg(metric: str, dims: List[str]) -> float:
            return float(np.mean([per_dim_metrics[d][metric] for d in dims]))

        entropy = shannon_entropy_argmax(e_sub[EKMAN7_DIMS].to_numpy(), len(EKMAN7_DIMS))

        row = {
            "article_uid": art_uid,
            "source": source,
            "condition": condition,
            "variability_VAD_mean": avg("variability", VAD_DIMS),
            "variability_Ekman7_mean": avg("variability", EKMAN7_DIMS),
            "variability_all_mean": avg("variability", ALL_DIMS),
            "range_VAD_mean": avg("range", VAD_DIMS),
            "range_Ekman7_mean": avg("range", EKMAN7_DIMS),
            "range_all_mean": avg("range", ALL_DIMS),
            "peak_position_VAD_mean": avg("peak_position", VAD_DIMS),
            "peak_position_Ekman7_mean": avg("peak_position", EKMAN7_DIMS),
            "peak_count_VAD_mean": avg("peak_count", VAD_DIMS),
            "peak_count_Ekman7_mean": avg("peak_count", EKMAN7_DIMS),
            "peak_count_all_mean": avg("peak_count", ALL_DIMS),
            "emotional_entropy": entropy,
        }
        # Also per-dim variability for V and A (most interpretable individually)
        for dim in ["valence", "arousal"]:
            row[f"variability_{dim}"] = per_dim_metrics[dim]["variability"]
        rows.append(row)

    df = pd.DataFrame(rows)
    out_csv = PARSED / "by_source_headline_K8.csv"
    df.to_csv(out_csv, index=False, float_format="%.6f")
    print(f"wrote {out_csv} ({len(df)} rows)")

    metric_cols = [
        "variability_VAD_mean", "variability_Ekman7_mean", "variability_all_mean",
        "variability_valence", "variability_arousal",
        "range_VAD_mean", "range_Ekman7_mean", "range_all_mean",
        "peak_position_VAD_mean", "peak_position_Ekman7_mean",
        "peak_count_VAD_mean", "peak_count_Ekman7_mean", "peak_count_all_mean",
        "emotional_entropy",
    ]
    # Order sources human first, then LLMs alphabetical
    source_order = ["human", "deepseek", "gemini31", "gpt54", "opus47", "qwen3max", "sonnet46"]
    agg = df.groupby("source")[metric_cols].mean().reindex(source_order)
    cnt = df.groupby("source").size().reindex(source_order).rename("n_articles")

    print("\n=== By-source means (n articles per source) ===")
    print(cnt.to_string())
    print("\n=== Headline emotion-dynamics by source (K=8) ===")
    print(agg.round(4).to_string())

    # Save the aggregate too
    agg_out = PARSED / "by_source_headline_K8_summary.csv"
    agg.round(6).to_csv(agg_out)
    print(f"\nwrote {agg_out}")


if __name__ == "__main__":
    main()
