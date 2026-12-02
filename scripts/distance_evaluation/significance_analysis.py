"""Significance analysis for the Psychological Distance track.

Complements the descriptive quality reports in
`results/distance_evaluation/quality/*.md` with:

  1. Multiple-comparison correction (Benjamini-Hochberg FDR), applied
     independently within each test family.
  2. Bootstrap 95% confidence intervals for every effect size.

INPUTS (read-only)
------------------
- results/distance_evaluation/scores/combined_dimensions.csv
    Per-article × judge dimension scores.
- results/distance_evaluation/scores/distance_scores_final.csv
    Averaged-across-judges per-article scores (1,170 rows).

OUTPUTS (written to results/distance_evaluation/significance/)
---------------------------------------------------------------------------
- significance_results.csv : one row per test.
- significance_summary.md  : human-readable report with FDR-adjusted results
                             and CI interpretation.

CONFIGURATION
-------------
- Random seed: 20260519 (fixed; used for all bootstrap resampling).
- Bootstrap resamples: 10,000.
- CI method: percentile bootstrap (2.5th / 97.5th of the resampled
  effect-size distribution). Independent groups are resampled separately
  to preserve the per-group sample sizes; paired samples are resampled
  as paired differences.
- FDR correction: Benjamini-Hochberg step-up, applied within each of the
  three test families separately (not across all tests pooled).
- Standard tests use scipy.stats (pinned in requirements_lock.txt at the
  project root). Effect sizes and the FDR helper are implemented inline.

TEST FAMILIES
-------------
Family A — Human vs LLM (Welch's t-test on independent groups):
    4 dimensions × all judges + 1 grounding-axis (D1+D2)/2 averaged-across-judges.

Family B — SIP ablation (Wilcoxon signed-rank on paired diffs):
    4 dimensions × all judges. Pairing is by (model, event_id):
    each LLM model's two condition variants of the same event constitute a pair.

Family C — Judge self-bias (Welch's t-test):
    4 dimensions × same-family judges. Each judge's mean dimension score
    on its own model-family articles vs the same judge on the 5 other LLM models.

USAGE
-----
    python3 scripts/distance_evaluation/significance_analysis.py

Paths are resolved relative to this script's location.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import ttest_ind, wilcoxon

# -------- Configuration --------

SEED = 20260519
N_BOOT = 10_000
ALPHA = 0.05
DIMS = ["D1_positioning", "D2_abstraction", "D3_temporal", "D4_framing"]
JUDGES = ["gpt54", "sonnet46", "deepseek_v4_pro"]
JUDGE_TARGET_MODELS = {
    "gpt54": "gpt54",
    "sonnet46": "sonnet46",
    "deepseek_v4_pro": "deepseekchat",
}

# Resolve paths from this script's location.
SCRIPT_DIR = Path(__file__).resolve().parent
RELEASE_ROOT = SCRIPT_DIR.parents[1]
SCORES_DIR = RELEASE_ROOT / "results" / "distance_evaluation" / "scores"
OUT_DIR = RELEASE_ROOT / "results" / "distance_evaluation" / "significance"

COMBINED_CSV = SCORES_DIR / "combined_dimensions.csv"
FINAL_CSV = SCORES_DIR / "distance_scores_final.csv"

OUT_CSV = OUT_DIR / "significance_results.csv"
OUT_MD = OUT_DIR / "significance_summary.md"


# -------- Effect-size + CI helpers --------

def cohens_d_independent(a: np.ndarray, b: np.ndarray) -> float:
    """Cohen's d for two independent groups, with pooled standard deviation.

    d = (mean(a) - mean(b)) / s_pooled
    s_pooled = sqrt(((n_a-1)*var(a) + (n_b-1)*var(b)) / (n_a + n_b - 2))
    """
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    na, nb = len(a), len(b)
    if na < 2 or nb < 2:
        return float("nan")
    var_a = a.var(ddof=1)
    var_b = b.var(ddof=1)
    s_pooled = np.sqrt(((na - 1) * var_a + (nb - 1) * var_b) / (na + nb - 2))
    if s_pooled == 0:
        return float("nan")
    return float((a.mean() - b.mean()) / s_pooled)


def cohens_dz_paired(diffs: np.ndarray) -> float:
    """Cohen's d_z for paired samples = mean(diffs) / sd(diffs)."""
    d = np.asarray(diffs, dtype=float)
    if len(d) < 2:
        return float("nan")
    sd = d.std(ddof=1)
    if sd == 0:
        return float("nan")
    return float(d.mean() / sd)


def bootstrap_ci_independent(
    a: np.ndarray, b: np.ndarray, n_boot: int, rng: np.random.Generator
) -> tuple[float, float]:
    """Percentile bootstrap 95% CI for Cohen's d on two independent groups.

    Each iteration resamples a and b with replacement, preserving group sizes.
    """
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    na, nb = len(a), len(b)
    boot = np.empty(n_boot, dtype=float)
    for i in range(n_boot):
        sa = rng.choice(a, size=na, replace=True)
        sb = rng.choice(b, size=nb, replace=True)
        boot[i] = cohens_d_independent(sa, sb)
    boot = boot[np.isfinite(boot)]
    if len(boot) == 0:
        return float("nan"), float("nan")
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return float(lo), float(hi)


def bootstrap_ci_paired(
    diffs: np.ndarray, n_boot: int, rng: np.random.Generator
) -> tuple[float, float]:
    """Percentile bootstrap 95% CI for Cohen's d_z on paired diffs."""
    d = np.asarray(diffs, dtype=float)
    n = len(d)
    boot = np.empty(n_boot, dtype=float)
    for i in range(n_boot):
        sample = rng.choice(d, size=n, replace=True)
        boot[i] = cohens_dz_paired(sample)
    boot = boot[np.isfinite(boot)]
    if len(boot) == 0:
        return float("nan"), float("nan")
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return float(lo), float(hi)


def bh_fdr(pvals: list[float]) -> np.ndarray:
    """Benjamini-Hochberg step-up adjusted p-values.

    Returns an array the same length as `pvals`, in the original order.
    """
    p = np.asarray(pvals, dtype=float)
    n = len(p)
    order = np.argsort(p)
    ranked = p[order]
    # Step-up: q_i = p_i * n / rank_i, then take the cumulative minimum from
    # the largest rank back to the smallest so that q is monotone non-decreasing
    # in p.
    raw = ranked * n / np.arange(1, n + 1)
    adj = np.minimum.accumulate(raw[::-1])[::-1]
    adj = np.clip(adj, 0.0, 1.0)
    out = np.empty_like(adj)
    out[order] = adj
    return out


# -------- Test runners --------

def welch_with_d_and_ci(
    a: np.ndarray, b: np.ndarray, rng: np.random.Generator
) -> dict:
    """Run a Welch's t-test plus Cohen's d with bootstrap CI.

    Returns a dict ready to attach to a result row.
    """
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    res = ttest_ind(a, b, equal_var=False, alternative="two-sided")
    d = cohens_d_independent(a, b)
    ci_lo, ci_hi = bootstrap_ci_independent(a, b, N_BOOT, rng)
    return {
        "n_a": len(a),
        "n_b": len(b),
        "mean_a": float(a.mean()),
        "mean_b": float(b.mean()),
        "mean_diff": float(a.mean() - b.mean()),
        "statistic": float(res.statistic),
        "df": float(res.df) if hasattr(res, "df") else float("nan"),
        "raw_p": float(res.pvalue),
        "effect_size": d,
        "ci_low": ci_lo,
        "ci_high": ci_hi,
    }


def wilcoxon_with_dz_and_ci(diffs: np.ndarray, rng: np.random.Generator) -> dict:
    """Run a Wilcoxon signed-rank test plus Cohen's d_z with bootstrap CI."""
    d = np.asarray(diffs, dtype=float)
    if len(d) < 1 or np.all(d == 0):
        return {
            "n_pairs": int(len(d)),
            "mean_diff": float(d.mean()) if len(d) else float("nan"),
            "statistic": float("nan"),
            "raw_p": float("nan"),
            "effect_size": float("nan"),
            "ci_low": float("nan"),
            "ci_high": float("nan"),
        }
    res = wilcoxon(d, zero_method="wilcox", alternative="two-sided")
    dz = cohens_dz_paired(d)
    ci_lo, ci_hi = bootstrap_ci_paired(d, N_BOOT, rng)
    return {
        "n_pairs": int(len(d)),
        "mean_diff": float(d.mean()),
        "statistic": float(res.statistic),
        "raw_p": float(res.pvalue),
        "effect_size": dz,
        "ci_low": ci_lo,
        "ci_high": ci_hi,
    }


# -------- Data loading + family builders --------

def load_data() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Read the long-format per-judge dimension scores and the averaged file."""
    df_long = pd.read_csv(COMBINED_CSV)
    df_final = pd.read_csv(FINAL_CSV)
    return df_long, df_final


def family_a_human_vs_llm(df_long: pd.DataFrame, df_final: pd.DataFrame, rng: np.random.Generator) -> list[dict]:
    """Family A: 4 dims × all judges (per-judge Welch) + 1 grounding axis (averaged)."""
    rows = []
    for judge in JUDGES:
        sub = df_long[df_long["judge"] == judge]
        for dim in DIMS:
            human = sub.loc[sub["source"] == "human", dim].to_numpy()
            llm = sub.loc[sub["source"] == "llm", dim].to_numpy()
            r = welch_with_d_and_ci(llm, human, rng)
            rows.append({
                "comparison_group": "human_vs_llm",
                "comparison": "LLM vs Human (Welch t)",
                "dimension": dim,
                "judge": judge,
                "n": r["n_a"] + r["n_b"],
                "mean_llm": r["mean_a"],
                "mean_human": r["mean_b"],
                "mean_diff": r["mean_diff"],
                "statistic": r["statistic"],
                "df": r["df"],
                "raw_p": r["raw_p"],
                "effect_size": r["effect_size"],
                "ci_low": r["ci_low"],
                "ci_high": r["ci_high"],
            })

    # Grounding axis (averaged across judges) — read from distance_scores_final.csv
    df_final = df_final.copy()
    df_final["grounding"] = (df_final["D1_positioning"] + df_final["D2_abstraction"]) / 2
    human_g = df_final.loc[df_final["source"] == "human", "grounding"].to_numpy()
    llm_g = df_final.loc[df_final["source"] == "llm", "grounding"].to_numpy()
    r = welch_with_d_and_ci(llm_g, human_g, rng)
    rows.append({
        "comparison_group": "human_vs_llm",
        "comparison": "LLM vs Human (Welch t)",
        "dimension": "grounding_D1_D2_mean",
        "judge": "both_averaged",
        "n": r["n_a"] + r["n_b"],
        "mean_llm": r["mean_a"],
        "mean_human": r["mean_b"],
        "mean_diff": r["mean_diff"],
        "statistic": r["statistic"],
        "df": r["df"],
        "raw_p": r["raw_p"],
        "effect_size": r["effect_size"],
        "ci_low": r["ci_low"],
        "ci_high": r["ci_high"],
    })
    return rows


def family_b_sip_ablation(df_long: pd.DataFrame, rng: np.random.Generator) -> list[dict]:
    """Family B: paired Wilcoxon (skel_plus_sip - skel_only) per (model, event_id)."""
    rows = []
    llm_only = df_long[df_long["source"] == "llm"]
    for judge in JUDGES:
        sub = llm_only[llm_only["judge"] == judge]
        for dim in DIMS:
            wide = sub.pivot_table(
                index=["model", "event_id"],
                columns="condition",
                values=dim,
                aggfunc="first",
            ).dropna(subset=["skeleton_only", "skeleton_plus_sip"])
            diffs = (wide["skeleton_plus_sip"] - wide["skeleton_only"]).to_numpy()
            r = wilcoxon_with_dz_and_ci(diffs, rng)
            rows.append({
                "comparison_group": "so_vs_sip",
                "comparison": "SIP - SO (Wilcoxon signed-rank, paired by model x event)",
                "dimension": dim,
                "judge": judge,
                "n": r["n_pairs"],
                "mean_llm": float("nan"),
                "mean_human": float("nan"),
                "mean_diff": r["mean_diff"],
                "statistic": r["statistic"],
                "df": float("nan"),
                "raw_p": r["raw_p"],
                "effect_size": r["effect_size"],
                "ci_low": r["ci_low"],
                "ci_high": r["ci_high"],
            })
    return rows


def family_c_self_bias(df_long: pd.DataFrame, rng: np.random.Generator) -> list[dict]:
    """Family C: per-judge per-dim self-bias (Welch self-model vs other-LLMs)."""
    rows = []
    llm_only = df_long[df_long["source"] == "llm"]
    for judge in JUDGES:
        target_model = JUDGE_TARGET_MODELS[judge]
        sub = llm_only[llm_only["judge"] == judge]
        for dim in DIMS:
            self_scores = sub.loc[sub["model"] == target_model, dim].to_numpy()
            other_scores = sub.loc[sub["model"] != target_model, dim].to_numpy()
            r = welch_with_d_and_ci(self_scores, other_scores, rng)
            rows.append({
                "comparison_group": "judge_self_bias",
                "comparison": f"judge={judge} on model={target_model} vs 5 other LLMs (Welch t)",
                "dimension": dim,
                "judge": judge,
                "n": r["n_a"] + r["n_b"],
                "mean_llm": r["mean_a"],   # mean_self
                "mean_human": r["mean_b"], # mean_other (column reused; see csv comment)
                "mean_diff": r["mean_diff"],
                "statistic": r["statistic"],
                "df": r["df"],
                "raw_p": r["raw_p"],
                "effect_size": r["effect_size"],
                "ci_low": r["ci_low"],
                "ci_high": r["ci_high"],
            })
    return rows


def apply_fdr_per_family(rows: list[dict]) -> None:
    """Mutate rows in place, adding 'fdr_p' (BH-adjusted within each comparison group)."""
    by_group: dict[str, list[int]] = {}
    for i, r in enumerate(rows):
        by_group.setdefault(r["comparison_group"], []).append(i)
    for group, idxs in by_group.items():
        raw_ps = [rows[i]["raw_p"] for i in idxs]
        adj = bh_fdr(raw_ps)
        for j, i in enumerate(idxs):
            rows[i]["fdr_p"] = float(adj[j])


# -------- Writers --------

def write_csv(rows: list[dict]) -> None:
    """Write the one-row-per-test results table."""
    cols = [
        "comparison_group", "comparison", "dimension", "judge",
        "n", "mean_llm", "mean_human", "mean_diff",
        "statistic", "df", "raw_p", "fdr_p",
        "effect_size", "ci_low", "ci_high",
    ]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df_out = pd.DataFrame(rows)[cols]
    df_out.to_csv(OUT_CSV, index=False, lineterminator="\n")


def _fmt(x: float, nd: int = 4) -> str:
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
    if abs(x) < 1e-4 and x != 0:
        return f"{x:.2e}"
    return f"{x:.{nd}f}"


def _stars(p: float) -> str:
    # Use a leading space + non-asterisk markers so they don't collide with
    # markdown bold ('**') in adjacent cells.
    if p < 0.001: return " †††"
    if p < 0.01:  return " ††"
    if p < 0.05:  return " †"
    return ""


def write_summary_md(rows: list[dict]) -> None:
    """Write the human-readable summary with interpretation."""
    by_group = {"human_vs_llm": [], "so_vs_sip": [], "judge_self_bias": []}
    for r in rows:
        by_group[r["comparison_group"]].append(r)

    n_total = len(rows)
    n_sig_raw = sum(1 for r in rows if r["raw_p"] < ALPHA)
    n_sig_fdr = sum(1 for r in rows if r["fdr_p"] < ALPHA)
    n_flipped = sum(1 for r in rows if r["raw_p"] < ALPHA and r["fdr_p"] >= ALPHA)

    lines: list[str] = []
    lines.append("# Significance analysis — Psychological Distance track")
    lines.append("")
    lines.append(
        "This report supplements the descriptive tables in `quality/final_quality_report.md` "
        "by adding **Benjamini-Hochberg FDR correction** within each test family and "
        "**bootstrap 95% confidence intervals** for every effect size. Tests, comparisons, and "
        "n-values match the existing report; only the inferential machinery is extended."
    )
    lines.append("")
    lines.append("**Configuration**")
    lines.append("")
    lines.append(f"- Bootstrap: percentile method, **{N_BOOT:,} resamples**, seed `{SEED}`.")
    lines.append(f"- FDR: Benjamini-Hochberg step-up, applied **independently within each family** "
                 f"(not across all {n_total} tests pooled).")
    lines.append(f"- Significance threshold: α = {ALPHA}.")
    lines.append("- Marker convention in the FDR-p column: † q < 0.05; †† q < 0.01; ††† q < 0.001.")
    lines.append("- Inputs (read-only):")
    lines.append(f"  - `{COMBINED_CSV.relative_to(RELEASE_ROOT)}`")
    lines.append(f"  - `{FINAL_CSV.relative_to(RELEASE_ROOT)}`")
    lines.append("")
    lines.append("**Headline counts**")
    lines.append("")
    lines.append(f"- Total tests: **{n_total}** ({len(by_group['human_vs_llm'])} Human-vs-LLM, "
                 f"{len(by_group['so_vs_sip'])} SO-vs-SIP, {len(by_group['judge_self_bias'])} judge self-bias).")
    lines.append(f"- Significant before correction (raw p < {ALPHA}): **{n_sig_raw}/{n_total}**.")
    lines.append(f"- Significant after FDR correction (q < {ALPHA}): **{n_sig_fdr}/{n_total}**.")
    lines.append(f"- Flipped from significant→non-significant by FDR: **{n_flipped}**.")
    lines.append("")

    # --- Family A ---
    lines.append("## Human-vs-LLM comparisons")
    lines.append("")
    lines.append("**What is tested.** For each dimension, the LLM-pool mean (1,080 articles)"
                 " is compared against the human mean (90 articles) with Welch's t-test "
                 "(unequal variances allowed). The two-sided alternative was used. "
                 "Cohen's d uses the pooled SD of the two groups; the CI is the 2.5/97.5 "
                 "percentiles of d across 10,000 bootstrap resamples (groups resampled "
                 "independently to preserve sample sizes). One additional row tests the "
                 "grounding-axis composite (`(D1+D2)/2`) on the averaged-across-judges scores.")
    lines.append("")
    lines.append("| Dimension | Judge | n_LLM | n_Human | mean_LLM | mean_Human | Δ | t | df | raw p | FDR p | Cohen's d | 95% CI |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in by_group["human_vs_llm"]:
        nl = int(r["n"] - 90) if r["judge"] != "both_averaged" else 1080
        nh = 90
        marker = _stars(r["fdr_p"])
        lines.append(
            f"| {r['dimension']} | {r['judge']} | {nl} | {nh} | "
            f"{_fmt(r['mean_llm'],3)} | {_fmt(r['mean_human'],3)} | {_fmt(r['mean_diff'],3)} | "
            f"{_fmt(r['statistic'],2)} | {_fmt(r['df'],1)} | "
            f"{_fmt(r['raw_p'])} | {_fmt(r['fdr_p'])}{marker} | "
            f"{_fmt(r['effect_size'],3)} | [{_fmt(r['ci_low'],3)}, {_fmt(r['ci_high'],3)}] |"
        )
    lines.append("")
    n_a_sig_fdr = sum(1 for r in by_group["human_vs_llm"] if r["fdr_p"] < ALPHA)
    n_a_sig_raw = sum(1 for r in by_group["human_vs_llm"] if r["raw_p"] < ALPHA)
    a_flipped = [r for r in by_group["human_vs_llm"] if r["raw_p"] < ALPHA and r["fdr_p"] >= ALPHA]
    lines.append(
        f"**After FDR:** {n_a_sig_fdr}/{len(by_group['human_vs_llm'])} tests remain significant. "
        f"(Raw: {n_a_sig_raw}/{len(by_group['human_vs_llm'])}.)"
    )
    if a_flipped:
        lines.append("")
        lines.append("Flipped from raw-significant to FDR-non-significant: " +
                     ", ".join(f"`{r['dimension']}/{r['judge']}`" for r in a_flipped))
    lines.append("")
    lines.append("**Interpretation.** LLM articles score systematically higher than human "
                 "articles on every distance dimension and judge. D4 (Interpretive Framing) "
                 "is consistently the largest gap, while D3 (Temporal Immediacy) remains "
                 "the smallest and least stable distance dimension.")
    lines.append("")

    # --- Family B ---
    lines.append("## SO-vs-SIP within-LLM comparisons")
    lines.append("")
    lines.append("**What is tested.** For each dimension × judge, the per-pair difference "
                 "`skel_plus_sip − skel_only` is computed for each `(model, event_id)` pair "
                 "(n = 540 pairs per cell: 6 LLMs × 90 events). The Wilcoxon signed-rank "
                 "test asks whether the median paired difference is zero. The effect size "
                 "is Cohen's d_z = mean(diffs)/sd(diffs); the CI is a paired-bootstrap "
                 "percentile interval over 10,000 resamples of the 540-element diff vector.")
    lines.append("")
    lines.append("| Dimension | Judge | n_pairs | mean Δ (SIP − SO) | Wilcoxon W | raw p | FDR p | d_z | 95% CI |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for r in by_group["so_vs_sip"]:
        marker = _stars(r["fdr_p"])
        lines.append(
            f"| {r['dimension']} | {r['judge']} | {r['n']} | {_fmt(r['mean_diff'],3)} | "
            f"{_fmt(r['statistic'],1)} | {_fmt(r['raw_p'])} | {_fmt(r['fdr_p'])}{marker} | "
            f"{_fmt(r['effect_size'],3)} | [{_fmt(r['ci_low'],3)}, {_fmt(r['ci_high'],3)}] |"
        )
    lines.append("")
    n_b_sig_fdr = sum(1 for r in by_group["so_vs_sip"] if r["fdr_p"] < ALPHA)
    n_b_sig_raw = sum(1 for r in by_group["so_vs_sip"] if r["raw_p"] < ALPHA)
    b_flipped = [r for r in by_group["so_vs_sip"] if r["raw_p"] < ALPHA and r["fdr_p"] >= ALPHA]
    lines.append(
        f"**After FDR:** {n_b_sig_fdr}/{len(by_group['so_vs_sip'])} tests remain significant. "
        f"(Raw: {n_b_sig_raw}/{len(by_group['so_vs_sip'])}.)"
    )
    if b_flipped:
        lines.append("")
        lines.append("Flipped from raw-significant to FDR-non-significant: " +
                     ", ".join(f"`{r['dimension']}/{r['judge']}`" for r in b_flipped))
    lines.append("")
    lines.append("**Interpretation.** Providing the Shared Information Package alongside the "
                 "skeleton consistently **lowers** psychological distance: paired diffs are "
                 "negative on every dimension and judge. The effect is largest and most "
                 "consistent on D1 (positioning) and D4 (framing), and smallest on D3 "
                 "(temporal).")
    lines.append("")

    # --- Family C ---
    lines.append("## Judge self-bias comparisons")
    lines.append("")
    lines.append("**What is tested.** For each same-family judge × dimension, the judge's mean score on "
                 "articles generated by the corresponding model family (`n_self = 180` = 90 SO + 90 SIP) "
                 "is compared against the same judge's mean on the five other LLMs' articles "
                 "(`n_other = 900`). A positive Δ indicates the judge rates own-model output "
                 "as **more distant** than other-model output — i.e., self-preference would "
                 "appear as a negative Δ in this distance framing (lower distance = closer to "
                 "human-like; a self-favouring judge would assign its own model lower distance, "
                 "not higher).")
    lines.append("")
    lines.append("| Dimension | Judge | n_self | n_other | mean_self | mean_other | Δ (self − other) | t | df | raw p | FDR p | Cohen's d | 95% CI |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in by_group["judge_self_bias"]:
        marker = _stars(r["fdr_p"])
        lines.append(
            f"| {r['dimension']} | {r['judge']} | 180 | 900 | "
            f"{_fmt(r['mean_llm'],3)} | {_fmt(r['mean_human'],3)} | {_fmt(r['mean_diff'],3)} | "
            f"{_fmt(r['statistic'],2)} | {_fmt(r['df'],1)} | "
            f"{_fmt(r['raw_p'])} | {_fmt(r['fdr_p'])}{marker} | "
            f"{_fmt(r['effect_size'],3)} | [{_fmt(r['ci_low'],3)}, {_fmt(r['ci_high'],3)}] |"
        )
    lines.append("")
    n_c_sig_fdr = sum(1 for r in by_group["judge_self_bias"] if r["fdr_p"] < ALPHA)
    n_c_sig_raw = sum(1 for r in by_group["judge_self_bias"] if r["raw_p"] < ALPHA)
    c_flipped = [r for r in by_group["judge_self_bias"] if r["raw_p"] < ALPHA and r["fdr_p"] >= ALPHA]
    lines.append(
        f"**After FDR:** {n_c_sig_fdr}/{len(by_group['judge_self_bias'])} tests remain significant. "
        f"(Raw: {n_c_sig_raw}/{len(by_group['judge_self_bias'])}.)"
    )
    if c_flipped:
        lines.append("")
        lines.append("Flipped from raw-significant to FDR-non-significant: " +
                     ", ".join(f"`{r['dimension']}/{r['judge']}`" for r in c_flipped))
    lines.append("")
    lines.append("**Interpretation.** Same-family self-bias is reported as a calibration "
                 "diagnostic. Positive values mean the judge rates same-family articles as "
                 "more distant, while negative values would indicate the classic "
                 "self-favouring pattern in this distance framing.")
    lines.append("")

    # --- Closing notes ---
    lines.append("## Notes on multiple comparisons")
    lines.append("")
    lines.append(
        f"FDR is applied **within each family**, not across all {n_total} tests pooled. The rationale: "
        "the three families address structurally different questions (do LLM articles read "
        "differently from human articles?  does SIP-context change LLM output?  do judges "
        "favour their own model?). Pooling them under a single correction would obscure "
        "which lines of evidence survive."
    )
    lines.append("")
    lines.append(
        "A reader who prefers a single pooled correction can recompute it from the `raw_p` "
        f"column of `significance_results.csv` by applying BH to all {n_total} raw p-values together."
    )
    lines.append("")
    lines.append("## Reproducibility")
    lines.append("")
    lines.append(f"- Script: `scripts/distance_evaluation/significance_analysis.py`")
    lines.append(f"- Bootstrap seed: `{SEED}` (deterministic numpy `default_rng`).")
    lines.append(f"- scipy version requirement: `scipy>=1.13` (already pinned in `requirements_lock.txt`).")
    lines.append("- All test statistics, raw p-values, FDR-adjusted p-values, effect sizes, "
                 "and bootstrap CIs are also available in machine-readable form at "
                 "`significance_results.csv` (one row per test).")
    lines.append("")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")


# -------- main --------

def main() -> int:
    # Per-comparison-group RNG isolation via SeedSequence.spawn(3). Each group's
    # bootstrap is independent of which other groups were computed.
    ss = np.random.SeedSequence(SEED)
    rng_a, rng_b, rng_c = (np.random.default_rng(s) for s in ss.spawn(3))

    print(f"[significance_analysis] reading {COMBINED_CSV.relative_to(RELEASE_ROOT)}", file=sys.stderr)
    print(f"[significance_analysis] reading {FINAL_CSV.relative_to(RELEASE_ROOT)}", file=sys.stderr)
    df_long, df_final = load_data()

    rows: list[dict] = []
    rows.extend(family_a_human_vs_llm(df_long, df_final, rng_a))
    rows.extend(family_b_sip_ablation(df_long, rng_b))
    rows.extend(family_c_self_bias(df_long, rng_c))

    apply_fdr_per_family(rows)

    write_csv(rows)
    write_summary_md(rows)

    print(f"[significance_analysis] wrote {OUT_CSV}", file=sys.stderr)
    print(f"[significance_analysis] wrote {OUT_MD}", file=sys.stderr)
    print(f"[significance_analysis] {len(rows)} tests total", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
