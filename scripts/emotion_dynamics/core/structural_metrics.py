"""Article-level structural metrics (arc shape); see docs/emotion_dynamics_methodology.md §6.

Computes peak_position_{V,A,D}, peak_count_A, rise_rate_A, recovery_rate_A,
and variability_{V,A,D} from per-segment V/A/D curves. The canonical input
curves are LLM-judge consensus VAD (results/emotion_dynamics/llm_judge/
consensus_vad_K{8,16}.csv) joined to articles by segment_uid.
"""
from __future__ import annotations

import math
from typing import List, Tuple, Optional, Dict, Any

import numpy as np


def peak_position(curve: List[float]) -> float:
    """argmax(curve) / K, normalized [0, 1]. If curve is all NaN, return NaN."""
    arr = np.asarray(curve, dtype=float)
    if np.all(np.isnan(arr)):
        return float("nan")
    # argmax ignores NaN -> use nanargmax; ties broken by lowest index (numpy default).
    idx = int(np.nanargmax(arr))
    K = len(arr)
    return (idx + 1) / K  # 1-based position / K, so first segment = 1/K, last = 1.0


def interior_peaks(curve: List[float], mean_A: float, delta: float) -> List[int]:
    """Peak indices k (0-based) where A[k] > A[k-1], A[k] > A[k+1], A[k] > mean + delta.
    Edges cannot be peaks by definition (a peak requires both neighbors).
    """
    arr = np.asarray(curve, dtype=float)
    peaks = []
    for k in range(1, len(arr) - 1):
        if arr[k] > arr[k - 1] and arr[k] > arr[k + 1] and arr[k] > mean_A + delta:
            peaks.append(k)
    return peaks


def _preceding_valley(curve: np.ndarray, peak_k: int) -> int:
    """Index of preceding valley: argmin over [0, peak_k - 1]. Assumes peak_k >= 1."""
    return int(np.nanargmin(curve[:peak_k]))


def _following_valley(curve: np.ndarray, peak_k: int) -> int:
    """Index of following valley: argmin over [peak_k + 1, K - 1]. Assumes peak_k <= K - 2."""
    offset = peak_k + 1
    return offset + int(np.nanargmin(curve[offset:]))


def rise_recovery_rates(curve: List[float], peaks: List[int]) -> Tuple[float, float]:
    """Average rise rate and recovery rate across peaks.

    For each peak k, preceding valley j = argmin in [0, k-1], following valley l = argmin in [k+1, K-1].
    RiseRate_k = (A[k] - A[j]) / (k - j); RecoveryRate_k = (A[k] - A[l]) / (l - k).
    Return (mean RiseRate, mean RecoveryRate) or (NaN, NaN) if no peaks / undefined.
    """
    arr = np.asarray(curve, dtype=float)
    K = len(arr)
    if not peaks:
        return float("nan"), float("nan")
    rises = []
    recoveries = []
    for k in peaks:
        # Preceding valley
        if k >= 1:
            j = _preceding_valley(arr, k)
            if k - j != 0 and not math.isnan(arr[j]):
                rises.append((arr[k] - arr[j]) / (k - j))
        # Following valley
        if k <= K - 2:
            l = _following_valley(arr, k)
            if l - k != 0 and not math.isnan(arr[l]):
                recoveries.append((arr[k] - arr[l]) / (l - k))
    rise = float(np.mean(rises)) if rises else float("nan")
    recovery = float(np.mean(recoveries)) if recoveries else float("nan")
    return rise, recovery


def variability(curve: List[float]) -> float:
    """Population std dev of A across K segments (ddof=0, i.e. 1/K normalization)."""
    arr = np.asarray(curve, dtype=float)
    if np.all(np.isnan(arr)):
        return float("nan")
    return float(np.nanstd(arr, ddof=0))


def compute_article_metrics(
    V_curve: List[float],
    A_curve: List[float],
    D_curve: List[float],
) -> Dict[str, Any]:
    """Compute all article-level metrics. Arousal is the primary axis for peak metrics."""
    arr_A = np.asarray(A_curve, dtype=float)
    mean_A = float(np.nanmean(arr_A))
    std_A = float(np.nanstd(arr_A, ddof=0))
    delta = 0.5 * std_A

    peaks = interior_peaks(A_curve, mean_A=mean_A, delta=delta)
    rise, recovery = rise_recovery_rates(A_curve, peaks)

    return {
        "peak_position_A": peak_position(A_curve),
        "peak_position_V": peak_position(V_curve),
        "peak_position_D": peak_position(D_curve),
        "peak_count_A": len(peaks),
        "rise_rate_A": rise,
        "recovery_rate_A": recovery,
        "variability_A": variability(A_curve),
        "variability_V": variability(V_curve),
        "variability_D": variability(D_curve),
    }
