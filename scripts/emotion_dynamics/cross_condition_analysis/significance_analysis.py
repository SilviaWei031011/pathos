"""Significance analysis for the Emotion Dynamics track.

Consumes the LLM-judge-based article-level inputs: arc metrics
(`peak_position_*`, `peak_count_A`, `rise_rate_A`, `recovery_rate_A`,
`variability_*`) from `cross_method/article_metrics/`, and the categorical
inputs `consensus_ekman7_K8.csv` and `emotional_entropy` from
`by_source_headline_K8.csv`.

Mirrors `scripts/distance_evaluation/significance_analysis.py` in structure:
three test families, Benjamini-Hochberg FDR applied within each family
independently, 10,000-resample percentile bootstrap 95% CI on every effect
size, fixed random seed.

INPUTS (read-only)
------------------
- results/emotion_dynamics/cross_method/article_metrics/K8_full_corpus/emotion_dynamics_article_level_K8.csv
    1,080 LLM article-level arc metrics (15-column schema).
- results/emotion_dynamics/cross_method/article_metrics/K8_human_corpus/emotion_dynamics_article_level_K8.csv
    90 human article-level arc metrics.
- results/emotion_dynamics/llm_judge/by_source_headline_K8.csv
    1,170 per-article aggregates; carries `emotional_entropy` (Shannon
    entropy over the LLM-judge consensus Ekman-7 argmax distribution).
- results/emotion_dynamics/llm_judge/consensus_ekman7_K8.csv
    9,360 per-segment LLM-judge consensus Ekman-7 probabilities.

OUTPUTS
-------
- results/emotion_dynamics/cross_method/significance/significance_results.csv : 162 tests.
- results/emotion_dynamics/cross_method/significance/significance_summary.md  : human-readable.

CONFIGURATION
-------------
- Random seed: **20260520** (one-off from distance_evaluation's 20260519,
  matching the per-track-seeded-bootstrap convention).
- Bootstrap resamples: 10,000; percentile method.
- FDR: Benjamini-Hochberg step-up, applied within each of the three
  families separately (60 / 60 / 42 tests).
- α = 0.05; markers † q<0.05, †† q<0.01, ††† q<0.001.

TEST FAMILIES
-------------
Family A — Human-vs-LLM (Welch's t-test, independent groups):
    10 metrics × 6 LLMs = 60 tests. 9 arc metrics from article-level CSVs
    + `emotional_entropy` joined from `by_source_headline_K8.csv`.
    For each LLM, pool SO + SIP (n_LLM = 180) and compare to human (n=90).

Family B — SO-vs-SIP (Wilcoxon signed-rank, paired by article_id):
    10 metrics × 6 LLMs = 60 tests. Per LLM, pair the 90 SO articles with
    the 90 SIP articles on article_id and test (SIP - SO).

Family C — Per-class Ekman-7 Human-vs-LLM (Welch's t-test):
    7 Ekman classes × 6 LLMs = 42 tests. For each segment in
    `consensus_ekman7_K8.csv`, take the class probability; group by
    `article_uid` and mean across the 8 segments. Then Welch's t per class
    per LLM (pooled n=180) vs human (n=90).

USAGE
-----
    python3 scripts/emotion_dynamics/cross_condition_analysis/significance_analysis.py

Paths are resolved relative to this script's location.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import ttest_ind, wilcoxon


# -------- Configuration --------

SEED = 20260520
N_BOOT = 10_000
ALPHA = 0.05

# LLM list uses the BERT-side names (those in the article-level CSVs).
LLMS = ["gpt54", "gemini31pro", "deepseek_v3_2", "sonnet46", "opus47", "qwen3_max"]

# 9 article-level arc metrics + 1 emotional_entropy (joined from
# by_source_headline_K8.csv).
ARC_METRICS = [
    "peak_position_A", "peak_position_V", "peak_position_D",
    "peak_count_A",
    "rise_rate_A", "recovery_rate_A",
    "variability_A", "variability_V", "variability_D",
]
EMO_ENTROPY = "emotional_entropy"
METRICS = ARC_METRICS + [EMO_ENTROPY]
assert len(METRICS) == 10

EKMAN7 = ["anger", "disgust", "fear", "joy", "sadness", "surprise", "neutral"]
assert len(EKMAN7) == 7

# SOURCE_REMAP duplicated from cross_method_robustness.py by design
# (self-contained script); keep in sync when updating. Maps article-level
# BERT-side source names to the LLM-judge-side normalized names used in
# consensus_ekman7_K8.csv and by_source_headline_K8.csv.
SOURCE_REMAP = {
    "deepseek_v3_2": "deepseek",
    "gemini31pro":   "gemini31",
    "qwen3_max":     "qwen3max",
    "gpt54":         "gpt54",     # identical
    "opus47":        "opus47",    # identical
    "sonnet46":      "sonnet46",  # identical
}

# Resolve paths from this script's location.
SCRIPT_DIR = Path(__file__).resolve().parent
RELEASE_ROOT = SCRIPT_DIR.parents[2]  # repository root
ED_RESULTS = RELEASE_ROOT / "results" / "emotion_dynamics"

ARTICLE_FULL_CSV = ED_RESULTS / "cross_method" / "article_metrics" / "K8_full_corpus" / "emotion_dynamics_article_level_K8.csv"
ARTICLE_HUMAN_CSV = ED_RESULTS / "cross_method" / "article_metrics" / "K8_human_corpus" / "emotion_dynamics_article_level_K8.csv"
BY_SOURCE_HEADLINE_CSV = ED_RESULTS / "llm_judge" / "by_source_headline_K8.csv"
CONSENSUS_EKMAN7_CSV = ED_RESULTS / "llm_judge" / "consensus_ekman7_K8.csv"

OUT_DIR = ED_RESULTS / "cross_method" / "significance"
OUT_CSV = OUT_DIR / "significance_results.csv"
OUT_MD = OUT_DIR / "significance_summary.md"


# -------- Effect-size + CI helpers --------

def cohens_d_independent(a: np.ndarray, b: np.ndarray) -> float:
    """Cohen's d for two independent groups, with pooled standard deviation."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    na, nb = len(a), len(b)
    if na < 2 or nb < 2:
        return float("nan")
    s_pooled = np.sqrt(((na - 1) * a.var(ddof=1) + (nb - 1) * b.var(ddof=1)) / (na + nb - 2))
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


def bootstrap_ci_independent(a, b, n_boot, rng):
    """Percentile-bootstrap 95% CI for Cohen's d on two independent groups."""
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


def bootstrap_ci_paired(diffs, n_boot, rng):
    """Percentile-bootstrap 95% CI for Cohen's d_z on paired diffs."""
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


def bh_fdr(pvals):
    """Benjamini-Hochberg step-up adjusted p-values, in original order."""
    p = np.asarray(pvals, dtype=float)
    n = len(p)
    order = np.argsort(p)
    ranked = p[order]
    raw = ranked * n / np.arange(1, n + 1)
    adj = np.minimum.accumulate(raw[::-1])[::-1]
    adj = np.clip(adj, 0.0, 1.0)
    out = np.empty_like(adj)
    out[order] = adj
    return out


# -------- Test wrappers --------

def welch_with_d_and_ci(a, b, rng):
    """Welch's t-test plus Cohen's d with bootstrap CI. Drops NaN."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    a = a[~np.isnan(a)]
    b = b[~np.isnan(b)]
    res = ttest_ind(a, b, equal_var=False, alternative="two-sided")
    d = cohens_d_independent(a, b)
    ci_lo, ci_hi = bootstrap_ci_independent(a, b, N_BOOT, rng)
    return {
        "n_a": int(len(a)), "n_b": int(len(b)),
        "mean_a": float(a.mean()), "mean_b": float(b.mean()),
        "mean_diff": float(a.mean() - b.mean()),
        "statistic": float(res.statistic),
        "df": float(res.df) if hasattr(res, "df") else float("nan"),
        "raw_p": float(res.pvalue),
        "effect_size": d,
        "ci_low": ci_lo, "ci_high": ci_hi,
    }


def wilcoxon_with_dz_and_ci(diffs, rng):
    """Wilcoxon signed-rank plus Cohen's d_z with bootstrap CI. Drops NaN diffs."""
    d = np.asarray(diffs, dtype=float)
    d = d[~np.isnan(d)]
    if len(d) < 1 or np.all(d == 0):
        return {
            "n_pairs": int(len(d)),
            "mean_diff": float(d.mean()) if len(d) else float("nan"),
            "statistic": float("nan"), "raw_p": float("nan"),
            "effect_size": float("nan"), "ci_low": float("nan"), "ci_high": float("nan"),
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
        "ci_low": ci_lo, "ci_high": ci_hi,
    }


# -------- Data loading + joining --------

def make_article_uid(source: str, condition: str, article_id: str) -> str:
    """LLM-judge convention. Human: 'human__{article_id}'.
    LLM: '{remapped_source}__{condition}__{article_id}'."""
    if source == "human":
        return f"human__{article_id}"
    src_j = SOURCE_REMAP[source]
    return f"{src_j}__{condition}__{article_id}"


def load_article_level() -> pd.DataFrame:
    """Concat LLM + human article-level data and join in emotional_entropy."""
    df_llm = pd.read_csv(ARTICLE_FULL_CSV)
    df_hum = pd.read_csv(ARTICLE_HUMAN_CSV)
    df = pd.concat([df_llm, df_hum], ignore_index=True)
    assert len(df) == 1170, f"expected 1170 articles, got {len(df)}"
    df["article_uid"] = df.apply(
        lambda r: make_article_uid(r["source"], r["condition"], r["article_id"]),
        axis=1,
    )
    df_bsh = pd.read_csv(BY_SOURCE_HEADLINE_CSV, usecols=["article_uid", "emotional_entropy"])
    df = df.merge(df_bsh, on="article_uid", how="left", validate="one_to_one")
    n_missing = int(df["emotional_entropy"].isna().sum())
    assert n_missing == 0, f"{n_missing} articles failed emotional_entropy join"
    return df


def load_per_article_ekman7_means() -> pd.DataFrame:
    """Aggregate consensus_ekman7_K8.csv to per-article mean per class."""
    df_seg = pd.read_csv(CONSENSUS_EKMAN7_CSV)
    assert len(df_seg) == 9360, f"expected 9360 segments, got {len(df_seg)}"
    agg = df_seg.groupby("article_uid", as_index=False)[EKMAN7].mean()
    keys = df_seg[["article_uid", "source", "condition", "original_article_id"]].drop_duplicates()
    out = keys.merge(agg, on="article_uid", validate="one_to_one")
    assert len(out) == 1170, f"expected 1170 per-article ekman7 means, got {len(out)}"
    # Map LLM-judge source names back to BERT-side names for consistency
    # with the LLMS list used by Family A/B.
    reverse_remap = {v: k for k, v in SOURCE_REMAP.items() if v != k}
    out["bert_source"] = out["source"].map(lambda s: reverse_remap.get(s, s))
    return out


# -------- Family builders --------

def family_a_human_vs_llm(df: pd.DataFrame, rng) -> list[dict]:
    """Family A: Welch's t for each (metric, LLM)."""
    rows = []
    human = df[df["source"] == "human"]
    assert len(human) == 90, f"expected 90 human rows, got {len(human)}"
    for llm in LLMS:
        llm_df = df[df["source"] == llm]
        assert len(llm_df) == 180, f"{llm} expected 180 pooled rows, got {len(llm_df)}"
        for metric in METRICS:
            a = llm_df[metric].to_numpy()
            b = human[metric].to_numpy()
            r = welch_with_d_and_ci(a, b, rng)
            rows.append({
                "comparison_group": "human_vs_llm",
                "comparison": "LLM vs Human (Welch t, pooled SO+SIP)",
                "metric": metric, "llm": llm,
                "n": 270,                                       # nominal: 180 LLM + 90 human
                "n_used": r["n_a"] + r["n_b"],                  # actual after NaN drop
                "_n_a_actual": r["n_a"], "_n_b_actual": r["n_b"],  # internal for markdown
                "mean_llm": r["mean_a"], "mean_human": r["mean_b"],
                "mean_diff": r["mean_diff"],
                "statistic": r["statistic"], "df": r["df"],
                "raw_p": r["raw_p"],
                "effect_size": r["effect_size"],
                "ci_low": r["ci_low"], "ci_high": r["ci_high"],
            })
    return rows


def family_b_sip_within_llm(df: pd.DataFrame, rng) -> list[dict]:
    """Family B: paired Wilcoxon (SIP - SO) per (metric, LLM)."""
    rows = []
    llm_df_all = df[df["source"].isin(LLMS)]
    # Pre-pass: sanity check that pairing is exactly 90 per LLM.
    for llm in LLMS:
        sub = llm_df_all[llm_df_all["source"] == llm]
        so_ids = set(sub.loc[sub["condition"] == "skeleton_only", "article_id"])
        sip_ids = set(sub.loc[sub["condition"] == "skeleton_plus_sip", "article_id"])
        n_so, n_sip = len(so_ids), len(sip_ids)
        common = so_ids & sip_ids
        n_pairs = len(common)
        if n_so != 90 or n_sip != 90 or n_pairs != 90:
            print(
                f"PAIRING ISSUE: LLM={llm}  SO_ids={n_so}  SIP_ids={n_sip}  "
                f"paired_ids={n_pairs} (expected 90/90/90). Aborting.",
                file=sys.stderr,
            )
            raise SystemExit(2)
        print(f"[Family B sanity] {llm}: 90 SO × 90 SIP, {n_pairs} paired article_ids", file=sys.stderr)
    # Now run the tests.
    for llm in LLMS:
        sub = llm_df_all[llm_df_all["source"] == llm]
        so = sub[sub["condition"] == "skeleton_only"].set_index("article_id")
        sip = sub[sub["condition"] == "skeleton_plus_sip"].set_index("article_id")
        common = sorted(set(so.index) & set(sip.index))
        for metric in METRICS:
            so_vec = so.loc[common, metric].to_numpy()
            sip_vec = sip.loc[common, metric].to_numpy()
            diffs = sip_vec - so_vec
            r = wilcoxon_with_dz_and_ci(diffs, rng)
            rows.append({
                "comparison_group": "so_vs_sip",
                "comparison": "SIP - SO (Wilcoxon signed-rank, paired by article_id)",
                "metric": metric, "llm": llm,
                "n": 90,                                        # nominal pair count
                "n_used": r["n_pairs"],                         # actual after NaN drop
                "_n_a_actual": r["n_pairs"], "_n_b_actual": float("nan"),  # paired: single n
                "mean_llm": float("nan"), "mean_human": float("nan"),
                "mean_diff": r["mean_diff"],
                "statistic": r["statistic"], "df": float("nan"),
                "raw_p": r["raw_p"],
                "effect_size": r["effect_size"],
                "ci_low": r["ci_low"], "ci_high": r["ci_high"],
            })
    return rows


def family_c_ekman7_class_human_vs_llm(df_ekman: pd.DataFrame, rng) -> list[dict]:
    """Family C: per-class Ekman-7 Welch's t (per-article mean) Human vs each LLM."""
    rows = []
    human = df_ekman[df_ekman["bert_source"] == "human"]
    assert len(human) == 90, f"expected 90 human rows, got {len(human)}"
    for llm in LLMS:
        llm_df = df_ekman[df_ekman["bert_source"] == llm]
        assert len(llm_df) == 180, f"{llm} expected 180 ekman7 article-means, got {len(llm_df)}"
        for cls in EKMAN7:
            a = llm_df[cls].to_numpy()
            b = human[cls].to_numpy()
            r = welch_with_d_and_ci(a, b, rng)
            rows.append({
                "comparison_group": "per_class_human_vs_llm",
                "comparison": "LLM vs Human (Welch t on per-article mean class probability)",
                "metric": f"ekman_{cls}", "llm": llm,
                "n": 270,                                       # nominal: 180 LLM + 90 human
                "n_used": r["n_a"] + r["n_b"],                  # actual (Ekman7 has no NaN → = 270)
                "_n_a_actual": r["n_a"], "_n_b_actual": r["n_b"],
                "mean_llm": r["mean_a"], "mean_human": r["mean_b"],
                "mean_diff": r["mean_diff"],
                "statistic": r["statistic"], "df": r["df"],
                "raw_p": r["raw_p"],
                "effect_size": r["effect_size"],
                "ci_low": r["ci_low"], "ci_high": r["ci_high"],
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
    cols = [
        "comparison_group", "comparison", "metric", "llm",
        "n", "n_used",
        "mean_llm", "mean_human", "mean_diff",
        "statistic", "df", "raw_p", "fdr_p",
        "effect_size", "ci_low", "ci_high",
    ]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df_out = pd.DataFrame(rows)[cols]
    df_out.to_csv(OUT_CSV, index=False, lineterminator="\n")


def _fmt(x, nd=4):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
    if abs(x) < 1e-4 and x != 0:
        return f"{x:.2e}"
    return f"{x:.{nd}f}"


def _stars(p):
    if isinstance(p, float) and np.isnan(p): return ""
    if p < 0.001: return " †††"
    if p < 0.01:  return " ††"
    if p < 0.05:  return " †"
    return ""


def write_summary_md(rows: list[dict]) -> None:
    by_group = {"human_vs_llm": [], "so_vs_sip": [], "per_class_human_vs_llm": []}
    for r in rows:
        by_group[r["comparison_group"]].append(r)

    n_total = len(rows)
    n_sig_raw = sum(1 for r in rows if r["raw_p"] < ALPHA)
    n_sig_fdr = sum(1 for r in rows if r["fdr_p"] < ALPHA)
    n_flipped = sum(1 for r in rows if r["raw_p"] < ALPHA and r["fdr_p"] >= ALPHA)

    lines: list[str] = []
    lines.append("# Significance analysis — Emotion Dynamics track")
    lines.append("")
    lines.append(
        f"This report tests {n_total} hypotheses on the Emotion Dynamics track, "
        "organized into three comparison groups: Human-vs-LLM differences on "
        "article-level arc metrics, SO-vs-SIP differences within each LLM, and "
        "per-class Ekman-7 Human-vs-LLM differences. Each group is "
        "**Benjamini-Hochberg FDR-corrected** independently; every effect size "
        "carries a **percentile-bootstrap 95% confidence interval**."
    )
    lines.append("")
    lines.append("## Configuration")
    lines.append("")
    lines.append(f"- Bootstrap: percentile method, **{N_BOOT:,} resamples**, seed `{SEED}`.")
    lines.append(f"- FDR: Benjamini-Hochberg step-up, applied **independently within each family** "
                 f"(not across all {n_total} tests pooled).")
    lines.append(f"- Significance threshold: α = {ALPHA}.")
    lines.append("- Marker convention in the FDR-p column: † q < 0.05; †† q < 0.01; ††† q < 0.001.")
    lines.append("- Bootstrap RNGs are per-comparison-group via `numpy.random.SeedSequence.spawn(3)`; "
                 "the per-group bootstrap is independent of which other groups were computed.")
    lines.append("- Inputs (read-only):")
    lines.append(f"  - `{ARTICLE_FULL_CSV.relative_to(RELEASE_ROOT)}`")
    lines.append(f"  - `{ARTICLE_HUMAN_CSV.relative_to(RELEASE_ROOT)}`")
    lines.append(f"  - `{BY_SOURCE_HEADLINE_CSV.relative_to(RELEASE_ROOT)}`")
    lines.append(f"  - `{CONSENSUS_EKMAN7_CSV.relative_to(RELEASE_ROOT)}`")
    lines.append("")
    lines.append("## Methods")
    lines.append("")
    lines.append(
        "Three comparison groups address structurally different questions and are "
        "corrected for multiple comparisons independently within each group."
    )
    lines.append("")
    lines.append(
        "**Human-vs-LLM comparisons (Welch's t-test).** For each of 10 article-level "
        "metrics (9 arc-shape metrics from the article-level CSVs plus "
        "`emotional_entropy`) and each of 6 LLMs, compare the LLM-pooled mean "
        "(n=180; SO+SIP combined) to the human mean (n=90) with Welch's t-test "
        "(unequal variances allowed, two-sided). Effect size: Cohen's d (pooled SD); "
        "CI: percentile bootstrap with groups resampled independently. 10 × 6 = **60 tests**."
    )
    lines.append("")
    lines.append(
        "**SO-vs-SIP within-LLM comparisons (paired Wilcoxon signed-rank).** For each "
        "of the same 10 metrics and each LLM, pair the 90 skeleton-only articles "
        "with the 90 skeleton-plus-SIP articles on `article_id` and test the per-pair "
        "difference `SIP − SO` with the Wilcoxon signed-rank (two-sided). Effect size: "
        "Cohen's d_z = mean(diff)/sd(diff); CI: percentile bootstrap on the diff vector. "
        "10 × 6 = **60 tests**."
    )
    lines.append("")
    lines.append(
        "**Per-class Ekman-7 Human-vs-LLM comparisons (Welch's t-test).** From "
        "`consensus_ekman7_K8.csv`, group each article's 8 segments by `article_uid` "
        "and take the per-class mean across segments — this yields a per-article "
        "expected class probability per Ekman-7 category. Per-article class "
        "probability = mean of segment-level class probabilities across the article's "
        "K=8 segments (alternative aggregations such as max would emphasize peak "
        "emotional moments; mean preserves the article-level expected probability "
        "and is consistent with how article-level arc metrics are computed). "
        "Then, for each Ekman class and each LLM, Welch's t Human vs LLM-pooled "
        "(n=90 vs n=180), with bootstrap CI on Cohen's d. 7 × 6 = **42 tests**."
    )
    lines.append("")
    lines.append(
        "**Source-name handling.** Article-level CSVs use BERT-side source names "
        "(`gpt54, gemini31pro, deepseek_v3_2, sonnet46, opus47, qwen3_max`); the "
        "LLM-judge files use the normalized names (`gpt54, gemini31, deepseek, "
        "sonnet46, opus47, qwen3max`). A `SOURCE_REMAP` table inside the script "
        "translates between them — same partition as in "
        "`llm_judge/cross_method_robustness.py`. Article-level rows are joined to "
        "`by_source_headline_K8.csv` via `article_uid = f\"{remap(source)}__{condition}"
        "__{article_id}\"` for LLM rows and `f\"human__{article_id}\"` for human rows. "
        "The `emotional_entropy` column used by the Human-vs-LLM comparisons is "
        "joined in via this `article_uid` key (validated one-to-one)."
    )
    lines.append("")
    lines.append(
        "**Sample-size accounting.** The CSV records two sample-size columns. `n` is "
        "the nominal per-group sample size (Human-vs-LLM and per-class Ekman-7: "
        "270 = 180 LLM + 90 human; SO-vs-SIP: 90 paired articles per LLM). `n_used` "
        "is the actual sample size used after NaN exclusion (`rise_rate_A` and "
        "`recovery_rate_A` are NaN when `peak_count_A == 0`; the wrappers drop NaN "
        "before calling `scipy.stats.ttest_ind` or `scipy.stats.wilcoxon`). For the "
        "per-class Ekman-7 group, the consensus_ekman7 per-class probabilities are "
        "always defined, so `n_used == n` for every row. The per-row n_LLM/n_Human "
        "columns in the per-group tables below report the actual NaN-dropped counts "
        "per side; the CSV's `n_used` is their sum."
    )
    lines.append("")
    lines.append("## Headline counts")
    lines.append("")
    lines.append(f"- Total tests: **{n_total}** "
                 f"({len(by_group['human_vs_llm'])} Human-vs-LLM, "
                 f"{len(by_group['so_vs_sip'])} SO-vs-SIP, "
                 f"{len(by_group['per_class_human_vs_llm'])} per-class Ekman-7).")
    lines.append(f"- Significant before correction (raw p < {ALPHA}): **{n_sig_raw}/{n_total}**.")
    lines.append(f"- Significant after FDR correction (q < {ALPHA}): **{n_sig_fdr}/{n_total}**.")
    lines.append(f"- Flipped from significant → non-significant by FDR: **{n_flipped}**.")
    lines.append("")

    # --- Human-vs-LLM ---
    fam_a = by_group["human_vs_llm"]
    n_a_raw = sum(1 for r in fam_a if r["raw_p"] < ALPHA)
    n_a_fdr = sum(1 for r in fam_a if r["fdr_p"] < ALPHA)
    lines.append("## Human-vs-LLM comparisons")
    lines.append("")
    lines.append(f"60 tests = 10 metrics × 6 LLMs. After FDR: **{n_a_fdr}/60** "
                 f"remain significant (raw: {n_a_raw}/60).")
    lines.append("")
    lines.append("| Metric | LLM | n_LLM | n_Human | mean_LLM | mean_Human | Δ | t | df | raw p | FDR p | Cohen's d | 95% CI |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    # Sort by metric × LLM for deterministic order
    fam_a_sorted = sorted(fam_a, key=lambda r: (METRICS.index(r["metric"]), LLMS.index(r["llm"])))
    for r in fam_a_sorted:
        n_llm = int(r["_n_a_actual"])   # actual after NaN drop
        n_hum = int(r["_n_b_actual"])
        marker = _stars(r["fdr_p"])
        lines.append(
            f"| {r['metric']} | {r['llm']} | {n_llm} | {n_hum} | "
            f"{_fmt(r['mean_llm'], 4)} | {_fmt(r['mean_human'], 4)} | {_fmt(r['mean_diff'], 4)} | "
            f"{_fmt(r['statistic'], 2)} | {_fmt(r['df'], 1)} | "
            f"{_fmt(r['raw_p'])} | {_fmt(r['fdr_p'])}{marker} | "
            f"{_fmt(r['effect_size'], 3)} | [{_fmt(r['ci_low'], 3)}, {_fmt(r['ci_high'], 3)}] |"
        )
    lines.append("")

    # --- SO-vs-SIP ---
    fam_b = by_group["so_vs_sip"]
    n_b_raw = sum(1 for r in fam_b if r["raw_p"] < ALPHA)
    n_b_fdr = sum(1 for r in fam_b if r["fdr_p"] < ALPHA)
    lines.append("## SO-vs-SIP within-LLM comparisons")
    lines.append("")
    lines.append(f"60 tests = 10 metrics × 6 LLMs. After FDR: **{n_b_fdr}/60** "
                 f"remain significant (raw: {n_b_raw}/60).")
    lines.append("")
    lines.append("| Metric | LLM | n_pairs | mean Δ (SIP − SO) | Wilcoxon W | raw p | FDR p | d_z | 95% CI |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    fam_b_sorted = sorted(fam_b, key=lambda r: (METRICS.index(r["metric"]), LLMS.index(r["llm"])))
    for r in fam_b_sorted:
        marker = _stars(r["fdr_p"])
        lines.append(
            f"| {r['metric']} | {r['llm']} | {r['n_used']} | {_fmt(r['mean_diff'], 4)} | "
            f"{_fmt(r['statistic'], 1)} | {_fmt(r['raw_p'])} | {_fmt(r['fdr_p'])}{marker} | "
            f"{_fmt(r['effect_size'], 3)} | [{_fmt(r['ci_low'], 3)}, {_fmt(r['ci_high'], 3)}] |"
        )
    lines.append("")

    # --- Per-class Ekman-7 ---
    fam_c = by_group["per_class_human_vs_llm"]
    n_c_raw = sum(1 for r in fam_c if r["raw_p"] < ALPHA)
    n_c_fdr = sum(1 for r in fam_c if r["fdr_p"] < ALPHA)
    lines.append("## Per-class Ekman-7 Human-vs-LLM comparisons")
    lines.append("")
    lines.append(f"42 tests = 7 classes × 6 LLMs. After FDR: **{n_c_fdr}/42** "
                 f"remain significant (raw: {n_c_raw}/42).")
    lines.append("")
    lines.append("| Class | LLM | n_LLM | n_Human | mean_LLM | mean_Human | Δ | t | df | raw p | FDR p | Cohen's d | 95% CI |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    ekman_order = [f"ekman_{c}" for c in EKMAN7]
    fam_c_sorted = sorted(fam_c, key=lambda r: (ekman_order.index(r["metric"]), LLMS.index(r["llm"])))
    for r in fam_c_sorted:
        n_llm = int(r["_n_a_actual"])   # actual after NaN drop (Ekman7 → always 180)
        n_hum = int(r["_n_b_actual"])   # actual (Ekman7 → always 90)
        marker = _stars(r["fdr_p"])
        lines.append(
            f"| {r['metric'].replace('ekman_', '')} | {r['llm']} | {n_llm} | {n_hum} | "
            f"{_fmt(r['mean_llm'], 4)} | {_fmt(r['mean_human'], 4)} | {_fmt(r['mean_diff'], 4)} | "
            f"{_fmt(r['statistic'], 2)} | {_fmt(r['df'], 1)} | "
            f"{_fmt(r['raw_p'])} | {_fmt(r['fdr_p'])}{marker} | "
            f"{_fmt(r['effect_size'], 3)} | [{_fmt(r['ci_low'], 3)}, {_fmt(r['ci_high'], 3)}] |"
        )
    lines.append("")

    # --- Interpretation paragraph (observed facts only) ---
    # Top |effect sizes| per family
    def top_effects(fam_rows, k=3):
        scored = [r for r in fam_rows if np.isfinite(r["effect_size"])]
        scored.sort(key=lambda r: abs(r["effect_size"]), reverse=True)
        return scored[:k]

    top_a = top_effects(fam_a, 3)
    top_c = top_effects(fam_c, 3)
    top_b = top_effects(fam_b, 3)

    def fmt_top(r, suffix=""):
        return f"`{r['metric']}/{r['llm']}` (d={r['effect_size']:+.2f}{suffix})"

    lines.append("## Top effect sizes per comparison group — observed facts")
    lines.append("")
    lines.append(
        "The three largest |effect sizes| per comparison group, with each one's "
        "FDR-adjusted significance noted in the per-group tables above. Reported as "
        "observed facts; substantive interpretation is left to the paper."
    )
    lines.append("")
    lines.append(
        f"- **Human-vs-LLM** (10 metrics × 6 LLMs = 60 tests): "
        f"**{n_a_fdr}/60** FDR-significant. Largest |Cohen's d|: "
        + ", ".join(fmt_top(r) for r in top_a) + "."
    )
    lines.append(
        f"- **Per-class Ekman-7 Human-vs-LLM** (7 classes × 6 LLMs = 42 tests): "
        f"**{n_c_fdr}/42** FDR-significant. Largest |Cohen's d|: "
        + ", ".join(fmt_top(r) for r in top_c) + "."
    )
    lines.append(
        f"- **SO-vs-SIP within each LLM** (60 tests): "
        f"**{n_b_fdr}/60** FDR-significant. Largest |d_z|: "
        + ", ".join(fmt_top(r) for r in top_b) + "."
    )
    lines.append("")

    # --- FDR notes ---
    lines.append("## Notes on multiple comparisons")
    lines.append("")
    lines.append(
        "FDR is applied **within each comparison group**, not across all 162 tests "
        "pooled. The rationale: the three groups address structurally different "
        "questions (does the LLM-pool differ from human on metric M? does SIP-context "
        "change metric M within an LLM? does per-class Ekman-7 expectation differ "
        "between human and LLM?). Pooling all 162 tests under a single correction "
        "would obscure which lines of evidence survive."
    )
    lines.append("")
    lines.append(
        "A reader who prefers a single pooled correction can recompute it from the "
        "`raw_p` column of `significance_results.csv` by applying BH to all 162 raw "
        "p-values together."
    )
    lines.append("")

    # --- Reproducibility ---
    lines.append("## Reproducibility")
    lines.append("")
    lines.append("- Script: `scripts/emotion_dynamics/cross_condition_analysis/significance_analysis.py`")
    lines.append(f"- Bootstrap seed: `{SEED}` (deterministic `numpy.random.default_rng`); "
                 "per-comparison-group child RNGs via `numpy.random.SeedSequence.spawn(3)`.")
    lines.append("- scipy version requirement: `scipy>=1.13` (pinned in `requirements_lock.txt`).")
    lines.append("- All test statistics, raw p-values, FDR-adjusted p-values, effect sizes, "
                 "and bootstrap CIs are also available in machine-readable form at "
                 "`significance_results.csv` (one row per test).")
    lines.append("")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")


# -------- main --------

def main() -> int:
    # Per-comparison-group RNG isolation via SeedSequence.spawn(3). Each group's
    # bootstrap is then independent of which other groups were computed, so the
    # CIs are invariant under unrelated input changes elsewhere in the pipeline.
    ss = np.random.SeedSequence(SEED)
    rng_a, rng_b, rng_c = (np.random.default_rng(s) for s in ss.spawn(3))

    print(f"[significance_analysis] reading article-level data", file=sys.stderr)
    df_articles = load_article_level()
    print(f"[significance_analysis] {len(df_articles)} articles loaded", file=sys.stderr)

    print(f"[significance_analysis] reading + aggregating consensus_ekman7_K8.csv", file=sys.stderr)
    df_ekman = load_per_article_ekman7_means()
    print(f"[significance_analysis] {len(df_ekman)} per-article Ekman-7 means", file=sys.stderr)

    rows: list[dict] = []
    print(f"[significance_analysis] Human-vs-LLM comparisons (60 tests)...", file=sys.stderr)
    rows.extend(family_a_human_vs_llm(df_articles, rng_a))
    print(f"[significance_analysis] SO-vs-SIP within-LLM sanity-check + 60 tests...", file=sys.stderr)
    rows.extend(family_b_sip_within_llm(df_articles, rng_b))
    print(f"[significance_analysis] Per-class Ekman-7 Human-vs-LLM (42 tests)...", file=sys.stderr)
    rows.extend(family_c_ekman7_class_human_vs_llm(df_ekman, rng_c))

    assert len(rows) == 162, f"expected 162 tests, got {len(rows)}"
    apply_fdr_per_family(rows)

    write_csv(rows)
    write_summary_md(rows)

    print(f"[significance_analysis] wrote {OUT_CSV}", file=sys.stderr)
    print(f"[significance_analysis] wrote {OUT_MD}", file=sys.stderr)
    print(f"[significance_analysis] {len(rows)} tests total", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
