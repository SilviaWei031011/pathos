"""K=8 IRR (Inter-Rater Reliability) for the three-judge emotion pipeline.

Reads the validated K=8 parsed CSVs for GPT-5.4, Sonnet 4.6, and DeepSeek V4 Pro,
then computes pairwise cross-judge agreement across all 9,360 segments.

Metrics per dimension:
  - Spearman rho with 95% bootstrap CI (n_boot=1000, seed=46)
  - Pearson r
  - ICC(2,1), two-way random effects, single rater, absolute agreement
  - Mean absolute difference

For Ekman-7, conditional-threshold variants are also reported for segments where
the pairwise mean for that emotion is >= {0.05, 0.10, 0.15, 0.20}.

Outputs:
  results/emotion_dynamics/llm_judge/irr_K8.csv
  results/emotion_dynamics/llm_judge/irr_K8_three_judge_overall.csv
  results/emotion_dynamics/llm_judge/reports/irr_K8_report.md
  results/emotion_dynamics/llm_judge/reports/irr_K8_three_judge_overall_report.md
"""
from __future__ import annotations

from itertools import combinations
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy.stats import pearsonr, spearmanr


RELEASE_ROOT = Path(__file__).resolve().parents[3]
PARSED = RELEASE_ROOT / "results" / "emotion_dynamics" / "llm_judge"
REPORTS = PARSED / "reports"

JUDGES = ["gpt54", "sonnet46", "deepseek_v4_pro"]
VAD_DIMS = ["valence", "arousal", "dominance"]
EKMAN7_DIMS = ["anger", "disgust", "fear", "joy", "sadness", "surprise", "neutral"]
EKMAN7_THRESHOLDS = [0.05, 0.10, 0.15, 0.20]

N_BOOT = 1000
BOOT_SEED = 46


def icc_2_1_absolute(x: np.ndarray, y: np.ndarray) -> float:
    """ICC(2,1) for a two-rater pair."""
    M = np.column_stack([x, y]).astype(float)
    n, k = M.shape
    grand = M.mean()
    target_means = M.mean(axis=1)
    rater_means = M.mean(axis=0)

    ss_total = ((M - grand) ** 2).sum()
    ss_r = k * ((target_means - grand) ** 2).sum()
    ss_c = n * ((rater_means - grand) ** 2).sum()
    ss_e = ss_total - ss_r - ss_c

    ms_r = ss_r / (n - 1)
    ms_c = ss_c / (k - 1)
    ms_e = ss_e / ((n - 1) * (k - 1))

    denom = ms_r + (k - 1) * ms_e + k * (ms_c - ms_e) / n
    if denom <= 0:
        return float("nan")
    return float((ms_r - ms_e) / denom)


def icc_2_absolute_matrix(matrix: np.ndarray) -> Tuple[float, float]:
    """ICC(2,1) and ICC(2,k) for an n targets x k raters matrix.

    This is the two-way random-effects, absolute-agreement form. ICC(2,1)
    estimates reliability for a single judge; ICC(2,k) estimates reliability
    for the average of all k judges.
    """
    M = np.asarray(matrix, dtype=float)
    M = M[~np.isnan(M).any(axis=1)]
    n, k = M.shape
    if n < 2 or k < 2:
        return float("nan"), float("nan")

    grand = M.mean()
    target_means = M.mean(axis=1)
    rater_means = M.mean(axis=0)

    ss_total = ((M - grand) ** 2).sum()
    ss_targets = k * ((target_means - grand) ** 2).sum()
    ss_raters = n * ((rater_means - grand) ** 2).sum()
    ss_error = ss_total - ss_targets - ss_raters

    ms_targets = ss_targets / (n - 1)
    ms_raters = ss_raters / (k - 1)
    ms_error = ss_error / ((n - 1) * (k - 1))

    denom_21 = ms_targets + (k - 1) * ms_error + (k * (ms_raters - ms_error) / n)
    denom_2k = ms_targets + ((ms_raters - ms_error) / n)
    icc21 = (ms_targets - ms_error) / denom_21 if denom_21 != 0 else float("nan")
    icc2k = (ms_targets - ms_error) / denom_2k if denom_2k != 0 else float("nan")
    return float(icc21), float(icc2k)


def bootstrap_spearman_ci(x: np.ndarray, y: np.ndarray) -> Tuple[float, float]:
    rng = np.random.default_rng(BOOT_SEED)
    n = len(x)
    rhos = np.empty(N_BOOT, dtype=float)
    for b in range(N_BOOT):
        idx = rng.integers(0, n, n)
        xb = x[idx]
        yb = y[idx]
        if xb.std() == 0 or yb.std() == 0:
            rhos[b] = float("nan")
            continue
        rhos[b], _ = spearmanr(xb, yb)
    rhos = rhos[~np.isnan(rhos)]
    if len(rhos) == 0:
        return float("nan"), float("nan")
    return float(np.percentile(rhos, 2.5)), float(np.percentile(rhos, 97.5))


def compute_pair_metrics(x: np.ndarray, y: np.ndarray) -> Dict[str, float]:
    x = x.astype(float)
    y = y.astype(float)
    valid = ~np.isnan(x) & ~np.isnan(y)
    x = x[valid]
    y = y[valid]
    if len(x) < 3 or x.std() == 0 or y.std() == 0:
        return {
            "n": int(len(x)),
            "spearman_rho": float("nan"),
            "spearman_ci_lo": float("nan"),
            "spearman_ci_hi": float("nan"),
            "pearson_r": float("nan"),
            "icc21": float("nan"),
            "mean_abs_diff": float("nan"),
        }
    rho, _ = spearmanr(x, y)
    r, _ = pearsonr(x, y)
    lo, hi = bootstrap_spearman_ci(x, y)
    return {
        "n": int(len(x)),
        "spearman_rho": float(rho),
        "spearman_ci_lo": lo,
        "spearman_ci_hi": hi,
        "pearson_r": float(r),
        "icc21": icc_2_1_absolute(x, y),
        "mean_abs_diff": float(np.mean(np.abs(x - y))),
    }


def load_task(task: str, dims: List[str]) -> Dict[str, pd.DataFrame]:
    out = {}
    for judge in JUDGES:
        df = pd.read_csv(PARSED / f"{judge}_{task}_K8.csv")
        if len(df) != 9360:
            sys.exit(f"{judge}_{task}_K8.csv expected 9360 rows; got {len(df)}")
        out[judge] = df[["segment_uid"] + dims].sort_values("segment_uid").reset_index(drop=True)
    ref = out[JUDGES[0]]["segment_uid"]
    for judge in JUDGES[1:]:
        if not ref.equals(out[judge]["segment_uid"]):
            sys.exit(f"segment_uid alignment mismatch for {task}, judge={judge}")
    return out


def add_pair_rows(rows: List[Dict], task: str, dims: List[str], frames: Dict[str, pd.DataFrame]) -> None:
    for judge_a, judge_b in combinations(JUDGES, 2):
        pair = f"{judge_a}__{judge_b}"
        for dim in dims:
            x = frames[judge_a][dim].to_numpy()
            y = frames[judge_b][dim].to_numpy()
            m = compute_pair_metrics(x, y)
            m.update({
                "task": task,
                "dimension": dim,
                "judge_pair": pair,
                "subset": "all",
                "threshold": 0.0,
            })
            rows.append(m)

            if task != "ekman7":
                continue
            pair_mean = (x.astype(float) + y.astype(float)) / 2.0
            for thr in EKMAN7_THRESHOLDS:
                mask = pair_mean >= thr
                mt = compute_pair_metrics(x[mask], y[mask])
                mt.update({
                    "task": task,
                    "dimension": dim,
                    "judge_pair": pair,
                    "subset": f">={thr:.2f}",
                    "threshold": thr,
                })
                rows.append(mt)


def write_report(df: pd.DataFrame) -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    md = [
        "# K=8 IRR Report — GPT-5.4 × Sonnet 4.6 × DeepSeek V4 Pro",
        "",
        "Sample: **9,360 segments** (1,170 articles × K=8). This report uses the",
        "three validated parsed judge CSVs for each task and reports pairwise",
        "cross-judge agreement.",
        "",
        "## Headline IRR Table",
        "",
        "| Task | Dimension | Judge pair | n | Spearman rho | 95% CI | Pearson r | ICC(2,1) | MAD |",
        "|---|---|---|---:|---:|---|---:|---:|---:|",
    ]
    headline = df[df["subset"] == "all"].copy()
    for _, r in headline.iterrows():
        ci = f"[{r['spearman_ci_lo']:.3f}, {r['spearman_ci_hi']:.3f}]"
        md.append(
            f"| {r['task']} | {r['dimension']} | {r['judge_pair']} | {int(r['n']):,} | "
            f"{r['spearman_rho']:.4f} | {ci} | {r['pearson_r']:.4f} | "
            f"{r['icc21']:.4f} | {r['mean_abs_diff']:.4f} |"
        )

    md += [
        "",
        "## Ekman7 Conditional Spearman rho",
        "",
        "Each cell is Spearman rho on the subset where the pairwise mean emotion score",
        "is at least the threshold.",
        "",
        "| Dimension | Judge pair | tau=0.00 | tau=0.05 | tau=0.10 | tau=0.15 | tau=0.20 |",
        "|---|---|---|---|---|---|---|",
    ]
    for dim in EKMAN7_DIMS:
        for pair in sorted(df["judge_pair"].unique()):
            cells = []
            for thr in [0.0] + EKMAN7_THRESHOLDS:
                row = df[(df["task"] == "ekman7") & (df["dimension"] == dim) &
                         (df["judge_pair"] == pair) & (df["threshold"] == thr)].iloc[0]
                rho = row["spearman_rho"]
                n = int(row["n"])
                cells.append(f"{rho:.3f} ({n:,})" if not np.isnan(rho) else f"— ({n:,})")
            md.append(f"| {dim} | {pair} | " + " | ".join(cells) + " |")

    md += [
        "",
        "## Interpretation Guardrail",
        "",
        "This file is an agreement diagnostic only. The production consensus is the",
        "unweighted mean of the three judges in `consensus_vad_K8.csv` and",
        "`consensus_ekman7_K8.csv`.",
        "",
        "**Outputs**:",
        "- `results/emotion_dynamics/llm_judge/irr_K8.csv`",
        "- `results/emotion_dynamics/llm_judge/reports/irr_K8_report.md`",
        "",
    ]
    (REPORTS / "irr_K8_report.md").write_text("\n".join(md), encoding="utf-8")


def compute_overall_rows(task: str, dims: List[str], frames: Dict[str, pd.DataFrame]) -> List[Dict]:
    rows: List[Dict] = []
    for dim in dims:
        mat = np.column_stack([frames[judge][dim].to_numpy(dtype=float) for judge in JUDGES])
        valid = ~np.isnan(mat).any(axis=1)
        icc21, icc2k = icc_2_absolute_matrix(mat[valid])
        rows.append({
            "task": task,
            "dimension": dim,
            "n": int(valid.sum()),
            "n_judges": len(JUDGES),
            "icc21_single_judge": icc21,
            "icc2k_average_judges": icc2k,
            "judge_set": "__".join(JUDGES),
        })
    return rows


def write_overall_report(df: pd.DataFrame) -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    md = [
        "# K=8 Three-Judge Overall ICC Report",
        "",
        "Sample: **9,360 segments** (1,170 articles × K=8). This report complements",
        "`irr_K8.csv`, which reports pairwise judge agreement. Here, GPT-5.4,",
        "Sonnet 4.6, and DeepSeek V4 Pro are treated as three raters in one",
        "two-way random-effects absolute-agreement model.",
        "",
        "- ICC(2,1): reliability of a single judge.",
        "- ICC(2,k): reliability of the average of all three judges.",
        "",
        "| Task | Dimension | n | ICC(2,1) single judge | ICC(2,k) three-judge average |",
        "|---|---|---:|---:|---:|",
    ]
    for _, r in df.iterrows():
        md.append(
            f"| {r['task']} | {r['dimension']} | {int(r['n']):,} | "
            f"{r['icc21_single_judge']:.4f} | {r['icc2k_average_judges']:.4f} |"
        )
    md += [
        "",
        "Interpretation: ICC(2,k) is the reliability of the consensus score used",
        "downstream, because the production VAD and Ekman-7 values average the",
        "three judges without weights.",
        "",
    ]
    (REPORTS / "irr_K8_three_judge_overall_report.md").write_text("\n".join(md), encoding="utf-8")


def main() -> None:
    rows: List[Dict] = []
    vad_frames = load_task("vad", VAD_DIMS)
    ekman_frames = load_task("ekman7", EKMAN7_DIMS)
    add_pair_rows(rows, "vad", VAD_DIMS, vad_frames)
    add_pair_rows(rows, "ekman7", EKMAN7_DIMS, ekman_frames)

    cols = [
        "task", "dimension", "judge_pair", "subset", "threshold", "n",
        "spearman_rho", "spearman_ci_lo", "spearman_ci_hi",
        "pearson_r", "icc21", "mean_abs_diff",
    ]
    df = pd.DataFrame(rows, columns=cols)
    out_csv = PARSED / "irr_K8.csv"
    df.to_csv(out_csv, index=False, float_format="%.4f")
    print(f"wrote {out_csv}")
    write_report(df)
    print(f"wrote {REPORTS / 'irr_K8_report.md'}")

    overall_rows = compute_overall_rows("vad", VAD_DIMS, vad_frames)
    overall_rows += compute_overall_rows("ekman7", EKMAN7_DIMS, ekman_frames)
    overall_df = pd.DataFrame(overall_rows)
    overall_csv = PARSED / "irr_K8_three_judge_overall.csv"
    overall_df.to_csv(overall_csv, index=False, float_format="%.4f")
    print(f"wrote {overall_csv}")
    write_overall_report(overall_df)
    print(f"wrote {REPORTS / 'irr_K8_three_judge_overall_report.md'}")


if __name__ == "__main__":
    main()
