"""K=8 Consensus — simple per-dimension mean of GPT-5.4, Sonnet 4.6, and DeepSeek V4 Pro.

Design decisions:
  Q1 — VAD consensus: simple mean (gpt54 + sonnet46 + deepseek_v4_pro) / 3
       per dimension. No weighting.
  Q2 — Ekman7 consensus: simple per-category mean. NO normalization. The seven
       categories are treated as independent multi-label intensities (the prompt
       explicitly says "Probabilities need not sum to 1"). Sums may exceed 1.0.
  Q3 — all dimensions and all judges are processed uniformly. The older two-judge
       consensus is superseded by this three-judge consensus.

Per-row disagreement diagnostic:
  vad_disagreement = mean pairwise absolute judge difference over
      {valence, arousal, dominance}
  ekman7_disagreement = mean pairwise absolute judge difference over the
      7 Ekman categories

Outputs (in results/emotion_dynamics/llm_judge/):
  consensus_vad_K8.csv     — 9,360 rows × [metadata + V/A/D + vad_disagreement]
  consensus_ekman7_K8.csv  — 9,360 rows × [metadata + 7 emotions + ekman7_disagreement]

Validation: 9,360 rows each, no NaN, all score columns in [0, 1].
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import List
from itertools import combinations

import numpy as np
import pandas as pd

RELEASE_ROOT = Path(__file__).resolve().parents[3]
PARSED = RELEASE_ROOT / "results" / "emotion_dynamics" / "llm_judge"

META_COLS = ["segment_uid", "article_uid", "source", "condition", "original_article_id", "segment_idx"]
VAD_DIMS = ["valence", "arousal", "dominance"]
EKMAN7_DIMS = ["anger", "disgust", "fear", "joy", "sadness", "surprise", "neutral"]
JUDGES = ["gpt54", "sonnet46", "deepseek_v4_pro"]


def build_consensus(task: str, dims: List[str], disagreement_col: str, out_filename: str) -> pd.DataFrame:
    judge_frames = {judge: pd.read_csv(PARSED / f"{judge}_{task}_K8.csv") for judge in JUDGES}
    bad_counts = {judge: len(df) for judge, df in judge_frames.items() if len(df) != 9360}
    if bad_counts:
        sys.exit(f"[{task}] expected 9360 rows per judge; bad counts={bad_counts}")

    # Confirm metadata columns are identical between judges before averaging
    sorted_frames = {
        judge: df.sort_values("segment_uid").reset_index(drop=True)
        for judge, df in judge_frames.items()
    }
    meta_ref = sorted_frames[JUDGES[0]][META_COLS]
    for judge in JUDGES[1:]:
        if not meta_ref.equals(sorted_frames[judge][META_COLS]):
            sys.exit(f"[{task}] metadata columns differ for judge={judge}; aborting")

    consensus = pd.DataFrame(meta_ref)
    abs_diffs = []
    for dim in dims:
        values = [sorted_frames[judge][dim].astype(float).to_numpy() for judge in JUDGES]
        consensus[dim] = np.mean(np.column_stack(values), axis=1)
        for a, b in combinations(values, 2):
            abs_diffs.append(np.abs(a - b))
    # Mean pairwise absolute judge difference across all dimensions, per row.
    consensus[disagreement_col] = np.mean(np.column_stack(abs_diffs), axis=1)

    # Validation -----------------------------------------------------------
    if len(consensus) != 9360:
        sys.exit(f"[{task}] consensus row count {len(consensus)} != 9360")
    score_cols = dims + [disagreement_col]
    if consensus[score_cols].isna().any().any():
        sys.exit(f"[{task}] NaN found in {consensus[score_cols].isna().sum().to_dict()}")
    for c in score_cols:
        col_min = consensus[c].min()
        col_max = consensus[c].max()
        if col_min < 0.0 or col_max > 1.0:
            sys.exit(f"[{task}] column {c} out of [0,1]: min={col_min} max={col_max}")
    if consensus["segment_uid"].nunique() != 9360:
        sys.exit(f"[{task}] segment_uid not unique")

    out_path = PARSED / out_filename
    consensus.to_csv(out_path, index=False, float_format="%.4f")
    print(f"wrote {out_path} ({len(consensus)} rows, {len(consensus.columns)} cols)")
    return consensus


def summarize_disagreement(df: pd.DataFrame, col: str, label: str) -> None:
    s = df[col]
    print(f"\n{label} per-row disagreement ({col}):")
    print(f"  n          : {len(s):,}")
    print(f"  mean       : {s.mean():.4f}")
    print(f"  std        : {s.std():.4f}")
    print(f"  min        : {s.min():.4f}")
    print(f"  p25        : {s.quantile(0.25):.4f}")
    print(f"  median     : {s.median():.4f}")
    print(f"  p75        : {s.quantile(0.75):.4f}")
    print(f"  p95        : {s.quantile(0.95):.4f}")
    print(f"  p99        : {s.quantile(0.99):.4f}")
    print(f"  max        : {s.max():.4f}")


def main() -> None:
    vad = build_consensus("vad", VAD_DIMS, "vad_disagreement", "consensus_vad_K8.csv")
    eka = build_consensus("ekman7", EKMAN7_DIMS, "ekman7_disagreement", "consensus_ekman7_K8.csv")

    # Diagnostics --------------------------------------------------------
    print("\n=== First 3 rows of consensus_vad_K8.csv ===")
    print(vad.head(3).to_string(index=False))

    print("\n=== First 3 rows of consensus_ekman7_K8.csv ===")
    print(eka.head(3).to_string(index=False))

    summarize_disagreement(vad, "vad_disagreement", "VAD")
    summarize_disagreement(eka, "ekman7_disagreement", "Ekman7")

    # Ekman7 sum diagnostic (intentionally non-simplex, per Q2)
    eka_sum = eka[EKMAN7_DIMS].sum(axis=1)
    print("\n=== Ekman7 per-row sum (intentionally not normalized) ===")
    print(f"  min        : {eka_sum.min():.4f}")
    print(f"  p05        : {eka_sum.quantile(0.05):.4f}")
    print(f"  median     : {eka_sum.median():.4f}")
    print(f"  mean       : {eka_sum.mean():.4f}")
    print(f"  p95        : {eka_sum.quantile(0.95):.4f}")
    print(f"  max        : {eka_sum.max():.4f}")
    print(f"  rows in [0.9, 1.1]: {((eka_sum >= 0.9) & (eka_sum <= 1.1)).sum():,}")


if __name__ == "__main__":
    main()
