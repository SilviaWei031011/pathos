#!/usr/bin/env python3
"""Export condition-scoped reader-distance comparisons.

This script rebuilds the four comparison tables used to keep the main
experiment and the SIP ablation analytically separate:

- Human vs LLM, skeleton-only (SO) only
- Human vs LLM, skeleton-plus-SIP (SIP) only
- Human vs LLM, SO+SIP pooled
- SO vs SIP paired by (model, event_id)

It reads the formal distance score files after judge aggregation and writes
CSV reports under results/distance_evaluation/condition_comparisons/.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from significance_analysis import (
    ALPHA,
    DIMS,
    JUDGES,
    N_BOOT,
    SEED,
    bh_fdr,
    bootstrap_ci_independent,
    bootstrap_ci_paired,
    cohens_d_independent,
    cohens_dz_paired,
    wilcoxon_with_dz_and_ci,
    welch_with_d_and_ci,
)


SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
SCORES_DIR = REPO_ROOT / "results" / "distance_evaluation" / "scores"
OUT_DIR = REPO_ROOT / "results" / "distance_evaluation" / "condition_comparisons"

COMBINED_CSV = SCORES_DIR / "combined_dimensions.csv"
FINAL_CSV = SCORES_DIR / "distance_scores_final.csv"


def apply_fdr(rows: list[dict]) -> None:
    adjusted = bh_fdr([r["raw_p"] for r in rows])
    for row, q in zip(rows, adjusted):
        row["fdr_p"] = float(q)


def grounding_series(df: pd.DataFrame) -> pd.Series:
    return (df["D1_positioning"] + df["D2_abstraction"]) / 2


def human_vs_llm(
    df_long: pd.DataFrame,
    df_final: pd.DataFrame,
    out_name: str,
    comparison_label: str,
    conditions: list[str],
    rng: np.random.Generator,
) -> list[dict]:
    rows: list[dict] = []
    condition_scope = "+".join(conditions)

    for judge in JUDGES:
        sub = df_long[df_long["judge"] == judge]
        human_sub = sub[sub["source"] == "human"]
        llm_sub = sub[(sub["source"] == "llm") & (sub["condition"].isin(conditions))]
        for dim in DIMS:
            llm = llm_sub[dim].to_numpy(dtype=float)
            human = human_sub[dim].to_numpy(dtype=float)
            result = welch_with_d_and_ci(llm, human, rng)
            rows.append(
                {
                    "comparison_set": out_name,
                    "comparison": comparison_label,
                    "dimension": dim,
                    "judge": judge,
                    "condition_scope": condition_scope,
                    "n_llm": result["n_a"],
                    "n_human": result["n_b"],
                    "mean_llm": result["mean_a"],
                    "mean_human": result["mean_b"],
                    "mean_diff": result["mean_diff"],
                    "statistic": result["statistic"],
                    "df": result["df"],
                    "raw_p": result["raw_p"],
                    "fdr_p": np.nan,
                    "effect_size": result["effect_size"],
                    "ci_low": result["ci_low"],
                    "ci_high": result["ci_high"],
                }
            )

    final = df_final.copy()
    final["grounding_D1_D2_mean"] = grounding_series(final)
    human_g = final.loc[final["source"] == "human", "grounding_D1_D2_mean"].to_numpy(dtype=float)
    llm_g = final.loc[
        (final["source"] == "llm") & (final["condition"].isin(conditions)),
        "grounding_D1_D2_mean",
    ].to_numpy(dtype=float)
    result = welch_with_d_and_ci(llm_g, human_g, rng)
    rows.append(
        {
            "comparison_set": out_name,
            "comparison": comparison_label,
            "dimension": "grounding_D1_D2_mean",
            "judge": "all_judges_averaged",
            "condition_scope": condition_scope,
            "n_llm": result["n_a"],
            "n_human": result["n_b"],
            "mean_llm": result["mean_a"],
            "mean_human": result["mean_b"],
            "mean_diff": result["mean_diff"],
            "statistic": result["statistic"],
            "df": result["df"],
            "raw_p": result["raw_p"],
            "fdr_p": np.nan,
            "effect_size": result["effect_size"],
            "ci_low": result["ci_low"],
            "ci_high": result["ci_high"],
        }
    )

    apply_fdr(rows)
    return rows


def so_vs_sip_paired(
    df_long: pd.DataFrame,
    df_final: pd.DataFrame,
    rng: np.random.Generator,
) -> list[dict]:
    rows: list[dict] = []
    llm = df_long[df_long["source"] == "llm"]
    for judge in JUDGES:
        sub = llm[llm["judge"] == judge]
        for dim in DIMS:
            wide = sub.pivot_table(
                index=["model", "event_id"],
                columns="condition",
                values=dim,
                aggfunc="first",
            ).dropna(subset=["skeleton_only", "skeleton_plus_sip"])
            diffs = (wide["skeleton_plus_sip"] - wide["skeleton_only"]).to_numpy(dtype=float)
            result = wilcoxon_with_dz_and_ci(diffs, rng)
            rows.append(
                {
                    "comparison_set": "SO_vs_SIP_paired",
                    "comparison": "SIP - SO, paired by model and event_id",
                    "dimension": dim,
                    "judge": judge,
                    "pairing_key": "model + event_id",
                    "n_pairs": result["n_pairs"],
                    "mean_so": float(wide["skeleton_only"].mean()),
                    "mean_sip": float(wide["skeleton_plus_sip"].mean()),
                    "mean_diff_sip_minus_so": result["mean_diff"],
                    "statistic": result["statistic"],
                    "df": np.nan,
                    "raw_p": result["raw_p"],
                    "fdr_p": np.nan,
                    "effect_size": result["effect_size"],
                    "ci_low": result["ci_low"],
                    "ci_high": result["ci_high"],
                }
            )

    final = df_final[df_final["source"] == "llm"].copy()
    final["grounding_D1_D2_mean"] = grounding_series(final)
    wide = final.pivot_table(
        index=["model", "event_id"],
        columns="condition",
        values="grounding_D1_D2_mean",
        aggfunc="first",
    ).dropna(subset=["skeleton_only", "skeleton_plus_sip"])
    diffs = (wide["skeleton_plus_sip"] - wide["skeleton_only"]).to_numpy(dtype=float)
    result = wilcoxon_with_dz_and_ci(diffs, rng)
    rows.append(
        {
            "comparison_set": "SO_vs_SIP_paired",
            "comparison": "SIP - SO, paired by model and event_id",
            "dimension": "grounding_D1_D2_mean",
            "judge": "all_judges_averaged",
            "pairing_key": "model + event_id",
            "n_pairs": result["n_pairs"],
            "mean_so": float(wide["skeleton_only"].mean()),
            "mean_sip": float(wide["skeleton_plus_sip"].mean()),
            "mean_diff_sip_minus_so": result["mean_diff"],
            "statistic": result["statistic"],
            "df": np.nan,
            "raw_p": result["raw_p"],
            "fdr_p": np.nan,
            "effect_size": result["effect_size"],
            "ci_low": result["ci_low"],
            "ci_high": result["ci_high"],
        }
    )

    apply_fdr(rows)
    return rows


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(path, index=False, lineterminator="\n")


def write_readme() -> None:
    readme = f"""# Reader Emotional Distance Condition Comparisons

Generated from the formal three-judge distance score tables.

## Files
- `human_vs_llm_SO_only.csv` — Human vs LLM, skeleton-only condition only; 13 tests.
- `human_vs_llm_SIP_only.csv` — Human vs LLM, skeleton-plus-SIP condition only; 13 tests.
- `human_vs_llm_SO_SIP_pooled.csv` — Human vs LLM, SO and SIP pooled; 13 tests.
- `SO_vs_SIP_paired.csv` — SO-vs-SIP paired ablation; 13 tests.

## Notes
- Per-dimension rows are computed separately for GPT-5.4, Claude Sonnet 4.6, and DeepSeek V4 Pro judges.
- The grounding-axis row is `(D1_positioning + D2_abstraction) / 2` using the averaged-across-judges article scores.
- SO-only and SIP-only compare each LLM condition against the same 90 human articles.
- SO+SIP pooled keeps the pooled view explicitly labeled as pooled.
- SO-vs-SIP is paired by `(model, event_id)`.
- FDR is applied across all tests inside each CSV.
- Bootstrap CIs use percentile resampling with {N_BOOT:,} resamples, seed `{SEED}`; α = {ALPHA}.
"""
    (OUT_DIR / "README.md").write_text(readme)


def main() -> int:
    df_long = pd.read_csv(COMBINED_CSV)
    df_final = pd.read_csv(FINAL_CSV)
    rng = np.random.default_rng(SEED)

    specs = [
        (
            "human_vs_llm_SO_only",
            "Human vs LLM, skeleton-only condition only",
            ["skeleton_only"],
        ),
        (
            "human_vs_llm_SIP_only",
            "Human vs LLM, skeleton-plus-SIP condition only",
            ["skeleton_plus_sip"],
        ),
        (
            "human_vs_llm_SO_SIP_pooled",
            "Human vs LLM, SO and SIP pooled",
            ["skeleton_only", "skeleton_plus_sip"],
        ),
    ]

    for name, label, conditions in specs:
        rows = human_vs_llm(df_long, df_final, name, label, conditions, rng)
        write_csv(OUT_DIR / f"{name}.csv", rows)

    rows = so_vs_sip_paired(df_long, df_final, rng)
    write_csv(OUT_DIR / "SO_vs_SIP_paired.csv", rows)
    write_readme()

    for path in sorted(OUT_DIR.glob("*.csv")):
        print(f"Wrote {path.relative_to(REPO_ROOT)} ({len(pd.read_csv(path))} rows)")
    print(f"Wrote {(OUT_DIR / 'README.md').relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
