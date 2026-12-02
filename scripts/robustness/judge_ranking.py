"""Offline judge ranking consistency and self-bias ranking check.

Input: results/distance_evaluation/scores/combined_dimensions.csv.
Method: article-level raw dimensions; SO primary, SIP separate, pooled for F.3 only.
Outputs: CSV and README.md in results/robustness/judge_ranking/.
Run each step separately; see README.md for definitions and provenance.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
INPUT = ROOT / "results/distance_evaluation/scores/combined_dimensions.csv"
OUTPUT = ROOT / "results/robustness/judge_ranking"
DIMS = ["D1_positioning", "D2_abstraction", "D3_temporal", "D4_framing"]
METRICS = DIMS + ["total_mean"]
JUDGES = ["gpt54", "sonnet46", "deepseek_v4_pro"]
SOURCES = ["human", "gpt54", "gemini31", "sonnet46", "opus47", "deepseekchat", "qwen3max"]
LABELS = {
    "human": "Human", "gpt54": "GPT-5.4", "gemini31": "Gemini 3.1 Pro",
    "sonnet46": "Sonnet 4.6", "opus47": "Opus 4.7", "deepseekchat": "DeepSeek-V3.2",
    "qwen3max": "Qwen3-Max", "deepseek_v4_pro": "DeepSeek V4 Pro", "claude": "Claude family",
}
CONDITIONS = {"SO": "skeleton_only", "SIP": "skeleton_plus_sip", "combined": None}
SEED = 20260914
N_BOOT = 10000
TIE_ATOL = 1e-12  # Only floating-point noise, far below the score resolution.
CONDITION_NOTE = (
    "SO is primary and SIP is separate. Each LLM has n=180 pooled or n=90 per condition; "
    "human n=90 throughout. Current means and ranks come from saved unrounded outputs; "
    "no historical ordering or correlation is required. Dimension-specific and family "
    "comparisons have separate definitions. Overlapping marginal CIs are descriptive, "
    "not a formal test of equality or absence of self-bias."
)


def rel(path):
    return str(path.relative_to(ROOT))


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def header(method, condition="SO/SIP", extra=()):
    role = ("NOT A PRIMARY RESULT: SO+SIP pooled, for comparison with existing paper F.3 only."
            if condition == "combined" else "SO is primary; SIP is a separate ablation comparison.")
    return [role, f"Input: {rel(INPUT)}", f"Input SHA256: {sha256(INPUT)}",
            f"Method: {method}", "Precision: round-trip float parsing; no score rounding before calculation; full float output.",
            CONDITION_NOTE, *extra]


def csv_output(name, frame, method, condition="SO/SIP", extra=()):
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with (OUTPUT / name).open("x", encoding="utf-8", newline="") as f:
        for line in header(method, condition, extra):
            f.write(f"# {line}\n")
        frame.to_csv(f, index=False, lineterminator="\n")


def text_output(name, content, replace=False):
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with (OUTPUT / name).open("w" if replace else "x", encoding="utf-8") as f:
        f.write(content)


def load_data():
    d = pd.read_csv(INPUT, keep_default_na=False, float_precision="round_trip")
    assert len(d) == 3510 and not d.duplicated(["article_id", "judge"]).any()
    assert d.article_id.nunique() == 1170
    assert d.groupby("article_id").judge.nunique().eq(3).all()
    assert d.groupby("article_id")[["event_id", "source", "model", "condition", "topic"]].nunique().eq(1).all().all()
    assert set(d.judge) == set(JUDGES) and set(d.model) == set(SOURCES)
    assert set(d.source) == {"human", "llm"}
    assert set(d.condition) == {"na", "skeleton_only", "skeleton_plus_sip"}
    assert (d.source.eq("human") == d.model.eq("human")).all()
    assert (d.source.eq("human") == d.condition.eq("na")).all()
    assert np.isfinite(d[DIMS].to_numpy()).all()
    assert d[DIMS].ge(1).all().all() and d[DIMS].le(5).all().all()
    human_ids = sorted(d.loc[d.source.eq("human"), "event_id"].unique())
    assert len(human_ids) == 90
    assert not d.duplicated(["judge", "model", "condition", "event_id"]).any()
    counts = d.groupby(["judge", "model", "condition"]).size()
    assert len(counts) == 39 and counts.eq(90).all()
    for _, group in d.groupby(["judge", "model", "condition"]):
        assert sorted(group.event_id) == human_ids
    for judge in JUDGES:
        dim = pd.read_csv(INPUT.parent / f"{judge}_dimensions.csv", keep_default_na=False,
                          float_precision="round_trip").sort_values("article_id").reset_index(drop=True)
        sub = d[d.judge.eq(judge)].sort_values("article_id").reset_index(drop=True)
        pd.testing.assert_frame_equal(sub, dim, check_exact=True)
        med = pd.read_csv(INPUT.parent / f"{judge}_items_median.csv", keep_default_na=False,
                          float_precision="round_trip").sort_values("article_id").reset_index(drop=True)
        assert sub.article_id.equals(med.article_id)
        for q in (2, 4, 7, 11):
            med[f"Q{q}"] = 6 - med[f"Q{q}"]
        for i, dimension in enumerate(DIMS):
            rebuilt = med[[f"Q{q}" for q in range(3 * i + 1, 3 * i + 4)]].mean(axis=1)
            np.testing.assert_allclose(sub[dimension], rebuilt, rtol=0, atol=1e-14)
    d["source"] = d["model"]  # Requested seven-category source, not input human/llm flag.
    d["total_mean"] = d[DIMS].mean(axis=1, skipna=False)
    return d


def subset(d, condition):
    if condition == "combined":
        return d.copy()
    return d[d.condition.eq(CONDITIONS[condition]) | d.source.eq("human")].copy()


def average_ranks(values):
    """Descending average ranks; tolerance merges only representational float noise."""
    a = np.asarray(values, dtype=float)
    order = np.argsort(-a, kind="stable")
    out = np.empty(len(a), dtype=float)
    start = 0
    while start < len(a):
        end = start + 1
        while end < len(a) and abs(a[order[end]] - a[order[start]]) <= TIE_ATOL:
            end += 1
        out[order[start:end]] = (start + 1 + end) / 2
        start = end
    return out


def correlation(x, y):
    rx, ry = average_ranks(x), average_ranks(y)
    rho = float(np.corrcoef(rx, ry)[0, 1])
    concordant = discordant = tie_x = tie_y = tie_both = 0
    for i, j in combinations(range(len(rx)), 2):
        dx, dy = np.sign(rx[i] - rx[j]), np.sign(ry[i] - ry[j])
        if dx == dy == 0:
            tie_both += 1
        elif dx == 0:
            tie_x += 1
        elif dy == 0:
            tie_y += 1
        elif dx == dy:
            concordant += 1
        else:
            discordant += 1
    denom = math.sqrt((concordant + discordant + tie_x) * (concordant + discordant + tie_y))
    tau = (concordant - discordant) / denom if denom else float("nan")
    return {"spearman_rho": rho, "kendall_tau_b": tau, "concordant_pairs": concordant,
            "discordant_pairs": discordant, "ties_judge_a_only": tie_x,
            "ties_judge_b_only": tie_y, "ties_both": tie_both}


def pooled_calibration(d):
    from scipy.stats import spearmanr, kendalltau

    m = d.groupby(["judge", "source"])["total_mean"].mean().unstack("judge").loc[SOURCES]
    # Preserve the original 1e-12 tie convention; independently check the
    # correlation implementation on those exact original rank vectors.
    ranks = {j: pd.Series(average_ranks(m[j]), index=m.index) for j in JUDGES}
    rows = []
    for a, b in combinations(JUDGES, 2):
        result = correlation(m[a], m[b])
        rho = float(spearmanr(ranks[a], ranks[b]).statistic)
        tau = float(kendalltau(ranks[a], ranks[b], variant="b").statistic)
        assert np.isfinite([result["spearman_rho"], result["kendall_tau_b"], rho, tau]).all()
        assert abs(result["spearman_rho"] - rho) < 1e-12
        assert abs(result["kendall_tau_b"] - tau) < 1e-12
        rows.append({"condition": "combined", "metric": "total_mean", "n_sources": 7,
                     "judge_a": a, "judge_b": b, **result, "expected_rho": rho,
                     "expected_tau_b": tau, "passed": True,
                     "reference": "scipy_on_original_tie_aware_ranks",
                     "judge_a_gpt54_rank": float(ranks[a]["gpt54"]),
                     "judge_a_human_rank": float(ranks[a]["human"]),
                     "judge_b_gpt54_rank": float(ranks[b]["gpt54"]),
                     "judge_b_human_rank": float(ranks[b]["human"])})
    return pd.DataFrame(rows)


def bootstrap_mean(group, draws, ids, metric="total_mean"):
    # event_id is a historical field name: it identifies reference articles, not
    # necessarily distinct real-world events. Pooled SO/SIP stay together.
    units = group.groupby("event_id")[metric].mean().reindex(ids).to_numpy()
    assert len(units) == 90 and np.isfinite(units).all()
    means = units[draws].mean(axis=1)
    low, high = np.quantile(means, [0.025, 0.975], method="linear")
    return float(low), float(high)


def distributions(d):
    calibration = pooled_calibration(d)
    ids = sorted(d.event_id.unique())
    draws = np.random.default_rng(SEED).integers(0, len(ids), size=(N_BOOT, len(ids)))
    for condition in CONDITIONS:
        rows = []
        sub = subset(d, condition)
        for judge in JUDGES:
            for source in SOURCES:
                g = sub[sub.judge.eq(judge) & sub.source.eq(source)]
                row = {"condition": condition, "judge": judge, "judge_label": LABELS[judge],
                       "source": source, "source_label": LABELS[source]}
                for metric in METRICS:
                    row.update({f"{metric}_n": len(g), f"{metric}_mean": float(g[metric].mean()),
                                f"{metric}_sd": float(g[metric].std(ddof=1))})
                low, high = bootstrap_mean(g, draws, ids)
                row.update({"total_mean_ci95_low": low, "total_mean_ci95_high": high,
                            "n_reference_articles": len(ids), "bootstrap_replicates": N_BOOT,
                            "bootstrap_seed": SEED})
                rows.append(row)
        csv_output(f"score_distribution_{condition.lower()}.csv", pd.DataFrame(rows),
                   "judge x source article means and sample SD (ddof=1) for each D1-D4; "
                   "total_mean=(D1+D2+D3+D4)/4 per article, then mean and SD across articles. "
                   "Total-mean 95% percentile bootstrap CI: 10000 resamples of 90 reference-article IDs "
                   "with replacement, seed=20260914, numpy PCG64, quantile method=linear. Same ID draws "
                   "across judges/sources/conditions; pooled SO/SIP kept paired. Human appears once. "
                   "n counts article scores, not scoring repetitions; n_reference_articles is the resampling count.",
                   condition)
    csv_output("pooled_calibration.csv", calibration,
               "Pairwise rank correlations of pooled raw total means over seven sources; "
               "rank 1=farthest, average ties, Spearman=Pearson of ranks, Kendall=tau-b. "
               "Independent SciPy coefficient check on the original tie-aware rank vectors; "
               "expected_rho/expected_tau_b are current SciPy references, not historical values. "
               "Actual GPT/human ranks are recorded without a required historical ordering.", "combined")
    text_output("README.md", methods_text() + audit_text(d), replace=True)
    print("Distributions complete: three condition CSVs, pooled calibration and README.md.")


def audit_text(d=None):
    if d is None:
        # A report-only refresh preserves the original audit and runtime versions.
        # It does not rerun input-score validation or score/rank calculations.
        saved = (OUTPUT / "README.md").read_text(encoding="utf-8")
        audit = json.loads(saved.split("```json\n", 1)[1].split("\n```", 1)[0])
        audit["condition_note"] = CONDITION_NOTE
        return "\n## Input validation and hashes\n\n```json\n" + json.dumps(audit, ensure_ascii=False, indent=2) + "\n```\n"
    audit = {"input": rel(INPUT), "method": "Read-only schema/count/key/score checks; compare combined "
             "dimensions with per-judge dimension files and independently reconstruct from median item scores.",
             "input_sha256": sha256(INPUT), "input_rows": len(d), "unique_articles": d.article_id.nunique(),
             "reference_article_ids": d.event_id.nunique(), "missing_dimension_scores": int(d[DIMS].isna().sum().sum()),
             "duplicate_judge_article_keys": int(d.duplicated(["article_id", "judge"]).sum()),
             "per_judge_source_condition_n": 90, "pooled_calibration_passed": True,
             "pooled_calibration_reference": "scipy_on_original_tie_aware_ranks",
             "historical_ranking_required": False, "condition_note": CONDITION_NOTE,
             "validation_versions": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__},
             "score_input_hashes": {rel(p): sha256(p) for p in sorted(INPUT.parent.iterdir()) if p.is_file()}}
    return "\n## Input validation and hashes\n\n```json\n" + json.dumps(audit, ensure_ascii=False, indent=2) + "\n```\n"


def methods_text():
    tree = "\n".join(f"  {p.name}" for p in sorted(INPUT.parent.iterdir()))
    content = f"""<!-- Input: {rel(INPUT)}; Method: per-judge article-level dimension/source means, rank correlations, own-source rank comparisons and reference-article bootstrap. -->
## Judge ranking consistency: methods and reproducibility

SO is the primary result; SIP is a separate ablation comparison. Results with combined or pooled in their filenames are only for comparison with the pooled analysis in the existing paper F.3 and are not primary results.

## Input and score definitions

Input: `{rel(INPUT)}`. SHA256: `{sha256(INPUT)}`.

The score directory has no subdirectories and contains the following existing files:

```text
results/distance_evaluation/scores/
{tree}
```

combined_dimensions.csv is used because it retains raw scores for the four dimensions at the article × judge level.
The input source field is human/llm; source in this analysis is defined as human plus six generating models (mapped from the model column).
The existing pipeline takes the median of three ratings for each item, reverse-scores Q2/Q4/Q7/Q11 as 6−score, and then averages the three items within each dimension.
Reference: the write_item_score_files function in scripts/distance_evaluation/final_aggregate.py (lines 275–310).
This script validates the per-judge dimension files and reconstructs dimensions from item medians as a cross-check; it does not reverse-score again.
The main dimension columns in distance_scores_final.csv are averaged across judges and are not used as input for this analysis; z-scores are not used.

D1=social/narrative positioning, D2=concrete–abstract representation, D3=temporal immediacy, D4=interpretive framing. Scores range from 1–5; higher scores indicate greater distance.
The total mean for each article is (D1+D2+D3+D4)/4, then averaged across articles within each judge × source; total-score SD is the SD of article total means, not the average of the four dimension SDs.
Data are read in round-trip mode, without rounding before calculation; CSVs retain the original floating-point output precision.

## Conditions, sample sizes, and confidence intervals

- SO: skeleton_only; 90 articles per judge × LLM source, and 90 human articles.
- SIP: skeleton_plus_sip, namely SO+SIP; 90 articles per judge × LLM source, reusing the same 90 human articles. The two condition results are not independent.
- combined: 180 articles per judge × LLM source, and 90 human articles counted only once; only for comparison with the F.3 analysis.
- n, mean, and sample standard deviation (ddof=1) are reported for each dimension and the total mean. n excludes rating repetitions.
- Total-mean CI: 95% percentile bootstrap, 10,000 resamples, seed=20260914, numpy PCG64, and linear interpolation for the 2.5%/97.5% quantiles.
- Each resample draws 90 reference-article IDs with replacement (the data column is event_id), using the same sampling indices for all judges/sources/conditions.
  The pooled version first averages SO/SIP within each ID and then resamples IDs, keeping the two conditions paired: n=180 scores, but the resampling units are the 90 reference articles.
  Human is not counted twice because of the two conditions. These IDs identify reference articles; they are not claimed to represent 90 distinct real-world events.
- CIs are marginal intervals for source means, not confidence intervals for source differences or ranks; overlap does not imply a nonsignificant formal test.

## Current pooled validation

The current pooled coefficients are calculated by the original correlation function. They are independently checked against scipy.stats.spearmanr and scipy.stats.kendalltau(variant="b") on the original average-rank vectors, preserving the original 1e-12 floating-point tie convention. The coefficient tolerance is 1e-12; SciPy p-values are neither used nor reported. Historical coefficients and source ordering are not required.
pooled_calibration.csv records both the original coefficients and current SciPy references, the check result, and each judge's actual GPT and human pooled ranks. This is a coefficient-consistency check, not an added significance test. Current SO/SIP ranks are read from the saved rank tables. Pooled comparisons are not primary results.

## Ranking method and model identity

Each judge ranks sources in descending order of source means separately for every dimension and the total mean; rank 1 is farthest.
Ties receive average ranks; only floating-point representation errors no greater than 1e-12 are treated as ties, without rounding scores to display precision.
Spearman ρ is the Pearson correlation of average ranks; Kendall τ-b is calculated from concordant, discordant, and tied pairs.
These are rank correlations of aggregate means over 7 sources (including human) or 6 LLMs, not article-level correlations; no p-values treating the article count as the ranking sample size are reported.

The model-level version retains seven sources: GPT–GPT and Sonnet–Sonnet are strictly the same model; Sonnet–Opus and DeepSeek V4 Pro–V3.2 are the same family, different model, and are labeled separately.
The family version combines Sonnet and Opus into the Claude family, equally averaging the two models within each reference-article ID and then averaging across 90 IDs; other sources are unchanged.
The family version has six groups with human/five LLM-only groups. The two versions have different ranking denominators, so ranks cannot be directly subtracted to interpret changes from model to family.
When comparing the own judge with the other two judges, negative rank_delta means the own judge rates the target farther, and positive values mean closer; this is not a significance test.
Ranking agreement helps distinguish overall calibration differences from relative source positions, but cannot prove that the judge recognized the author or fully rule out self-bias.

## Execution and file reading

Script: scripts/robustness/judge_ranking.py. It uses only existing local score files and makes no API calls.
Run the analysis in stages: `python3 scripts/robustness/judge_ranking.py --step distributions`, followed by correlations, own-ranks, and dimension-intervals. Use `--step report` to refresh this document from the saved outputs without rerunning analysis.
Dependencies: numpy and pandas; independent coefficient validation uses SciPy 1.13.1; figures also require matplotlib, and PDF visual validation uses pdftoppm (Poppler).
CSVs use exclusive creation; README.md describes the analysis outputs. For analysis reproduction, use `--output-dir` to specify a new output directory.
Generate final figures with `python3 scripts/robustness/plot_judge_self_bias.py --condition so` and `--condition sip`. Use its `--figures-dir` option for another output directory, or `--replace-figures` only when explicitly redrawing existing final figures.
The paper's Appendix F rank table uses `scripts/robustness/make_table_f4.py::build_triplet` to render the saved rank and correlation CSVs as CSV, Markdown and LaTeX.
CSV headers contain provenance and method notes beginning with #; read them with `pandas.read_csv(path, comment='#', float_precision='round_trip')`.

score_distribution_so.csv, score_distribution_sip.csv, and score_distribution_combined.csv each contain 21 rows; each row contains n/mean/sd for the four dimensions and total mean, plus total-mean bootstrap CIs.
README.md consolidates methods, dimension-wise rank interpretation, input validation, and hashes. pooled_calibration.csv records current pooled coefficients, independent SciPy references and actual endpoint ranks.
Final figures are in figures/ at the project root; results/robustness/judge_ranking/ contains CSVs, Appendix F LaTeX table fragments, and README.md.
"""
    return content


def rank_rows(d, family=False):
    rows = []
    for condition in ("SO", "SIP"):
        sub = subset(d, condition)
        if family:
            sub.loc[sub.source.isin(["sonnet46", "opus47"]), "source"] = "claude"
            # Equal model weights per reference article; raw-score n is retained separately.
        counts = sub.groupby(["judge", "source"]).size()
        if family:
            sub = sub.groupby(["judge", "source", "event_id"], as_index=False)[METRICS].mean()
        means = sub.groupby(["judge", "source"])[METRICS].mean()
        sources = ([s for s in SOURCES if s not in {"sonnet46", "opus47"}] + ["claude"]
                   if family else SOURCES)
        for include_human in (True, False):
            selected = [s for s in sources if include_human or s != "human"]
            universe = "with_human" if include_human else "llm_only"
            for judge in JUDGES:
                for metric in METRICS:
                    values = means.loc[judge, metric].reindex(selected)
                    ranks = average_ranks(values)
                    for source, mean, rank in zip(selected, values, ranks):
                        rows.append({"condition": condition, "definition": "vendor" if family else "model",
                                     "universe": universe, "n_sources": len(selected), "judge": judge,
                                     "metric": metric, "source": source, "source_mean": float(mean),
                                     "source_rank": float(rank), "n_article_scores": int(counts[judge, source]),
                                     "n_reference_articles": 90})
    return pd.DataFrame(rows)


def correlations(d):
    ranks = rank_rows(d)
    csv_output("source_rankings_so_sip.csv", ranks,
               "For SO and SIP separately, rank each judge's source means descending for D1-D4 and "
               "total_mean; rank 1=farthest; with_human=7 sources, llm_only=6. Ties average, "
               "abs tolerance 1e-12 for floating-point noise only. Human included once in each comparison.")
    rows = []
    for (condition, universe, metric), g in ranks.groupby(["condition", "universe", "metric"], sort=False):
        m = g.pivot(index="source", columns="judge", values="source_mean")
        for a, b in combinations(JUDGES, 2):
            rows.append({"condition": condition, "universe": universe, "metric": metric,
                         "n_sources": len(m), "judge_a": a, "judge_b": b, **correlation(m[a], m[b])})
    result = pd.DataFrame(rows)
    assert len(result) == 60 and len(ranks) == 390
    csv_output("rank_correlations_so_sip.csv", result,
               "Spearman rho=Pearson correlation of average source ranks; Kendall tau-b="
               "(concordant-discordant)/sqrt((C+D+ties_a_only)*(C+D+ties_b_only)). "
               "D1-D4 and article total_mean separately, SO/SIP separately, seven sources with human "
               "and six LLMs only. n_sources is the correlation sample size; no article-level p-values. "
               "Ranking uses full source means, with only <=1e-12 float noise treated as a tie.")
    print(result[result.metric.eq("total_mean")].to_string(index=False))
    print("Rank correlations complete: 390 source ranks and 60 pairwise correlation rows.")


def own_comparisons(ranks, targets):
    rows = []
    for target, owner, relation in targets:
        for universe in ("with_human", "llm_only"):
            for metric in METRICS:
                g = ranks[ranks.source.eq(target) & ranks.universe.eq(universe) & ranks.metric.eq(metric)]
                others = [j for j in JUDGES if j != owner]
                row = {"definition": str(g.definition.iloc[0]), "target_source": target,
                       "target_label": LABELS[target], "own_judge": owner, "relationship": relation,
                       "universe": universe, "metric": metric, "n_sources": int(g.n_sources.iloc[0])}
                for condition in ("SO", "SIP"):
                    c = g[g.condition.eq(condition)].set_index("judge")
                    for judge in JUDGES:
                        row[f"{condition}_{judge}_rank"] = float(c.loc[judge, "source_rank"])
                        row[f"{condition}_{judge}_mean"] = float(c.loc[judge, "source_mean"])
                    own = float(c.loc[owner, "source_rank"])
                    other_values = c.loc[others, "source_rank"]
                    row[f"{condition}_own_rank"] = own
                    row[f"{condition}_other_judges_mean_rank"] = float(other_values.mean())
                    row[f"{condition}_rank_delta_vs_other_mean"] = own - float(other_values.mean())
                    for other in others:
                        row[f"{condition}_rank_delta_vs_{other}"] = own - float(other_values[other])
                    row[f"{condition}_all_three_agree"] = bool(c.source_rank.nunique() == 1)
                    row[f"{condition}_own_outside_other_rank_range"] = bool(
                        own < other_values.min() or own > other_values.max())
                rows.append(row)
    return pd.DataFrame(rows)


def own_ranks(d):
    model_ranks = rank_rows(d)
    vendor_ranks = rank_rows(d, family=True)
    model = own_comparisons(model_ranks, [
        ("gpt54", "gpt54", "same_model"),
        ("sonnet46", "sonnet46", "same_model"),
        ("opus47", "sonnet46", "same_vendor_different_model"),
        ("deepseekchat", "deepseek_v4_pro", "same_vendor_different_model"),
    ])
    vendor = own_comparisons(vendor_ranks, [
        ("gpt54", "gpt54", "same_vendor_same_model"),
        ("claude", "sonnet46", "same_vendor_two_model_family"),
        ("deepseekchat", "deepseek_v4_pro", "same_vendor_different_model"),
    ])
    method = ("SO and SIP shown side by side. Each judge ranks each source by its raw dimension/total mean; "
              "rank 1=farthest, average ties (float noise tolerance 1e-12). rank_delta=own-foreign; "
              "negative means own judge ranks target farther, positive closer. Two foreign ranks "
              "remain separately visible; their mean rank is only a descriptive comparison. "
              "Own-outside-other-range is descriptive, not a significance test or proof of self-recognition. "
              "Blank foreign-delta fields are not applicable when that column's judge is the owner.")
    csv_output("own_model_ranks_so_sip.csv", model, method + " Model version: seven sources with human/six LLMs. "
               "GPT-GPT and Sonnet-Sonnet are exact model matches. Sonnet-Opus and DeepSeek V4 Pro-V3.2 "
               "are explicitly same family, different model; V4 Pro has no exact-model generated source.")
    csv_output("vendor_source_rankings_so_sip.csv", vendor_ranks,
               "Within each reference ID, average Sonnet and Opus raw scores equally as Claude family; "
               "average across 90 IDs, then rank all six groups including human or five LLM groups. "
               "Other sources unchanged. n_article_scores=180 for Claude, 90 otherwise; "
               "n_reference_articles=90. Rank 1=farthest, average ties, float tolerance 1e-12.")
    csv_output("own_vendor_ranks_so_sip.csv", vendor, method + " Family version: combine Sonnet and Opus "
               "equally within reference ID into Claude family, then average 90 IDs. "
               "Six groups with human/five LLM groups. Absolute rank numbers across model/family "
               "universes are not directly comparable because the denominator changes.")
    assert len(model) == 40 and len(vendor) == 30 and len(vendor_ranks) == 330
    summary_report(read_output("score_distribution_so.csv"), d)
    for title, table in (("Model", model), ("Family", vendor)):
        print(title)
        columns = ["target_source", "metric"] + [f"{c}_{j}_rank" for c in ("SO", "SIP") for j in JUDGES]
        print(table[table.universe.eq("with_human")][columns].to_string(index=False))
    print("Own-source ranking comparisons complete, with SO/SIP side by side.")


def pooled_rank_report():
    """Display actual current pooled checks and each judge's saved endpoint ranks."""
    calibration = read_output("pooled_calibration.csv")
    assert len(calibration) == 3 and calibration.passed.eq(True).all()
    assert calibration.reference.eq("scipy_on_original_tie_aware_ranks").all()
    lines = ["## Current pooled coefficient validation and actual ranks", "",
             "The original coefficient implementation is compared with SciPy on the same original tie-aware rank vectors. "
             "No historical correlation or source ordering is required. No p-values are used.", "",
             "| Judge pair | Original rho | SciPy rho | Original tau-b | SciPy tau-b | Passed |",
             "|---|---:|---:|---:|---:|---|"]
    ranks = {}
    for r in calibration.itertuples(index=False):
        lines.append(f"| {LABELS[r.judge_a]} / {LABELS[r.judge_b]} | {r.spearman_rho:.6f} | {r.expected_rho:.6f} | "
                     f"{r.kendall_tau_b:.6f} | {r.expected_tau_b:.6f} | {bool(r.passed)} |")
        for side in ("a", "b"):
            judge = getattr(r, f"judge_{side}")
            actual = (getattr(r, f"judge_{side}_gpt54_rank"), getattr(r, f"judge_{side}_human_rank"))
            assert judge not in ranks or ranks[judge] == actual
            ranks[judge] = actual
    assert set(ranks) == set(JUDGES)
    lines += ["", "| Judge | Actual pooled GPT-5.4 rank | Actual pooled Human rank |", "|---|---:|---:|"]
    for judge in JUDGES:
        gpt, human = ranks[judge]
        lines.append(f"| {LABELS[judge]} | {gpt:g} | {human:g} |")
    source = read_output("source_rankings_so_sip.csv")
    lines += ["", "Actual total-mean ranks of all seven sources, read from source_rankings_so_sip.csv. Rank 1 is farthest.", "",
              "| Condition | Source | GPT-5.4 judge | Sonnet 4.6 judge | DeepSeek V4 Pro judge |", "|---|---|---:|---:|---:|"]
    for condition in ("SO", "SIP"):
        for name in SOURCES:
            group = source[source.condition.eq(condition) & source.universe.eq("with_human") &
                           source.metric.eq("total_mean") & source.source.eq(name)].set_index("judge")
            assert len(group) == 3 and set(group.index) == set(JUDGES)
            values = " | ".join(f"{group.loc[j, 'source_rank']:g}" for j in JUDGES)
            lines.append(f"| {condition} | {LABELS[name]} | {values} |")
    return "\n".join(lines)


def range_criterion_report():
    """Display the saved original downstream displacement output when available."""
    lines = ["### Range criterion: saved own-rank flags and displacement", "",
             "An outside-range flag compares the own judge's rank with the closed interval of the other two judges. "
             "The flags, tied endpoints and displacement below are read from the original downstream CSV; "
             "no scores, ranks or flags are recomputed for this report. Rank 1 is farthest. "
             "Definitions have overlapping targets and different denominators; these descriptive cells are not independent bias trials.", ""]
    path = OUTPUT / "own_rank_displacement.csv"
    if not path.exists():
        lines += ["Displacement output is pending the separate original downstream derivation. "
                  "The saved own-rank tables below are available; refresh the final report after deriving own_rank_displacement.csv.", ""]
        return "\n".join(lines)
    rows = read_output(path.name)
    assert len(rows) == 140
    assert not rows.duplicated(["definition", "target_source", "own_judge", "relationship",
                                "universe", "metric", "condition"]).any()
    assert rows.outside_range.isin([True, False]).all()
    assert rows.other_judges_tied.isin([True, False]).all()
    selected = rows[rows.universe.eq("with_human")]
    assert len(selected) == 70
    hits = selected[selected.outside_range.eq(True)]
    lines += [f"The file contains {len(rows)} rows; the following display uses its {len(selected)} with-human cells. "
              f"There are {len(hits)} True cells, of which {int(hits.other_judges_tied.sum())} have equal other-judge endpoints. "
              f"Among True cells, {int(hits.displacement.le(1).sum())} have displacement at most one position.", "",
              "| Saved displacement | True cells |", "|---:|---:|"]
    for value, count in hits.displacement.value_counts().sort_index().items():
        lines.append(f"| {value:g} | {count} |")
    groups = [("Strictly the same model", selected.definition.eq("model") & selected.relationship.eq("same_model"), 10),
              ("Same family, different model", selected.definition.eq("model") & selected.relationship.eq("same_family_different_model"), 10),
              ("Family aggregation", selected.definition.eq("family"), 15)]
    lines += ["", "| Definition (with human) | SO True / cells | SIP True / cells |", "|---|---:|---:|"]
    for label, mask, expected in groups:
        cells = selected[mask]
        values = []
        for condition in ("SO", "SIP"):
            group = cells[cells.condition.eq(condition)]
            assert len(group) == expected
            values.append(f"{int(group.outside_range.sum())}/{len(group)}")
        lines.append(f"| {label} | {values[0]} | {values[1]} |")
    lines += ["", "All current True cells are listed below; unlisted cells are False.", "",
              "| Condition | Definition / relationship | Target | Metric | Own rank | Other min | Other max | Others tied | Displacement |",
              "|---|---|---|---|---:|---:|---:|---|---:|"]
    for r in hits.itertuples(index=False):
        lines.append(f"| {r.condition} | {r.definition} / {r.relationship} | {LABELS[r.target_source]} | {r.metric} | "
                     f"{r.own_rank:g} | {r.other_rank_min:g} | {r.other_rank_max:g} | {bool(r.other_judges_tied)} | {r.displacement:g} |")
    total = selected[selected.definition.eq("model") & selected.relationship.eq("same_model") & selected.metric.eq("total_mean")]
    assert len(total) == 4
    lines += ["", "| Strict same-model total mean | Condition | Saved outside-range flag |", "|---|---|---|"]
    for r in total.itertuples(index=False):
        lines.append(f"| {LABELS[r.target_source]} | {r.condition} | {bool(r.outside_range)} |")
    lines += ["", "A total-mean flag does not replace dimension-wise assessment. "
              "Outside-range flags and displacement do not establish self-recognition or rule out dimension-specific self-bias."]
    return "\n".join(lines)


def own_rank_report(model, vendor):
    method = "Read saved descending mean-score ranks under GPT, Sonnet, DeepSeek; SO and SIP side by side; model and family universes separate."
    lines = [f"<!-- {line} -->" for line in header(method)]
    lines += ["## Own-model ranks: model-level and family comparisons", "",
              "Triplets are ordered by GPT-5.4 / Sonnet 4.6 / DeepSeek V4 Pro judge. Rank 1 is farthest; tied ranks are averaged. "
              "The tables retain human. The CSVs also retain LLM-only results, unrounded source means, rank differences and saved outside-range flags.", ""]
    for table, title in ((model, "Individual models: seven sources"), (vendor, "Family aggregation: six groups")):
        lines += ["### " + title, "",
                  "| Evaluated source | Relationship | Dimension | SO: GPT / Sonnet / DeepSeek | SIP: GPT / Sonnet / DeepSeek |",
                  "|---|---|---|---|---|"]
        for _, r in table[table.universe.eq("with_human")].iterrows():
            metric = "Total mean" if r.metric == "total_mean" else r.metric.split("_")[0]
            values = [" / ".join(f"{r[f'{c}_{j}_rank']:g}" for j in JUDGES) for c in ("SO", "SIP")]
            lines.append(f"| {LABELS[r.target_source]} | {r.relationship.replace('vendor', 'family')} | {metric} | {values[0]} | {values[1]} |")
        lines += [""]
    lines += ["GPT–GPT and Sonnet–Sonnet are exact model matches. Sonnet–Opus and DeepSeek V4 Pro–V3.2 are same-family, different-model comparisons. "
              "The Claude group first averages Sonnet and Opus with equal weights within each reference article. "
              "Different source universes have different ranking denominators; changes across universes cannot establish an increase or decrease in bias.", "",
              "The current saved outside-range flags are reported separately. Rank patterns are descriptive; "
              "they do not establish that a judge recognized authorship or rule out dimension-specific self-bias. "
              "Total-mean agreement cannot substitute for dimension-wise or family-wise assessment.", "",
              "Unrounded means, sample SDs and the original 10,000-resample percentile bootstrap intervals are in score_distribution_*.csv. "
              "Overlapping marginal intervals do not constitute a formal test of mean or rank equality."]
    return "\n".join(lines)


def read_output(name):
    return pd.read_csv(OUTPUT / name, comment="#", float_precision="round_trip")


def dimension_intervals(d):
    sub = subset(d, "SO")
    ids = sorted(sub.event_id.unique())
    draws = np.random.default_rng(SEED).integers(0, len(ids), size=(N_BOOT, len(ids)))
    rows = []
    for judge in JUDGES:
        for source in SOURCES:
            g = sub[sub.judge.eq(judge) & sub.source.eq(source)]
            for metric in DIMS:
                low, high = bootstrap_mean(g, draws, ids, metric=metric)
                rows.append({"condition": "SO", "judge": judge, "source": source, "metric": metric,
                             "n": len(g), "mean": float(g[metric].mean()), "sd": float(g[metric].std(ddof=1)),
                             "ci95_low": low, "ci95_high": high, "n_reference_articles": len(ids),
                             "bootstrap_replicates": N_BOOT, "bootstrap_seed": SEED})
    frame = pd.DataFrame(rows)
    assert len(frame) == 84
    csv_output("dimension_bootstrap_ci_so.csv", frame,
               "SO article-level D1-D4 means, sample SD (ddof=1) and 95% percentile bootstrap intervals. "
               "10000 resamples of 90 reference-article IDs with replacement; seed=20260914; numpy PCG64; "
               "linear 2.5%/97.5% quantiles. The same draw indices are shared by all judges, sources and "
               "dimensions, matching the total-mean CI sampling design. Human included once.", "SO")
    print("Dimension intervals complete: 84 SO judge-source-dimension rows.")


def summary_report(stats, d=None, *, write=True):
    r = read_output("rank_correlations_so_sip.csv")
    lines = [f"<!-- {line} -->" for line in header("Summary of saved per-source statistics, ranking correlations, own ranks and original 10000-resample percentile bootstrap CIs; full precision retained in CSV.")]
    lines += ["# Judge ranking consistency: results report", "",
              "SO is primary; SIP is separate. Pooled results are for comparison with F.3 only. "
              "Displayed correlations and intervals use six decimals; saved CSVs retain original precision. "
              "This report reads saved results and does not recompute scores, ranks, bootstrap intervals or outside-range flags.", "",
              "## Total-mean rank correlations", "", "| Universe | Judge pair | SO rho | SO tau-b | SIP rho | SIP tau-b |",
              "|---|---|---:|---:|---:|---:|"]
    for universe in ("with_human", "llm_only"):
        for a, b in combinations(JUDGES, 2):
            g = r[r.universe.eq(universe) & r.metric.eq("total_mean") & r.judge_a.eq(a) & r.judge_b.eq(b)].set_index("condition")
            values = [g.loc[c, metric] for c in ("SO", "SIP") for metric in ("spearman_rho", "kendall_tau_b")]
            label = "7 sources (including human)" if universe == "with_human" else "6 LLMs"
            lines.append(f"| {label} | {LABELS[a]} / {LABELS[b]} | " + " | ".join(f"{v:.6f}" for v in values) + " |")
    lines += ["", "## Dimension-wise ranges across the three judge pairs", "",
              "| Condition | Universe | Dimension | Spearman rho range | Kendall tau-b range |", "|---|---|---|---:|---:|"]
    for condition in ("SO", "SIP"):
        for universe in ("with_human", "llm_only"):
            for metric in DIMS:
                g = r[r.condition.eq(condition) & r.universe.eq(universe) & r.metric.eq(metric)]
                lines.append(f"| {condition} | {universe} | {metric.split('_')[0]} | "
                             f"{g.spearman_rho.min():.6f}–{g.spearman_rho.max():.6f} | {g.kendall_tau_b.min():.6f}–{g.kendall_tau_b.max():.6f} |")
    lines += ["", "Total-mean correlations do not replace dimension-wise checks.", "", pooled_rank_report(), "",
              range_criterion_report(), "", "## Saved total means and bootstrap intervals for three middle sources (SO)", "",
              "| Judge | Source | Total mean | 95% CI lower | 95% CI upper |", "|---|---|---:|---:|---:|"]
    for judge in JUDGES:
        for source in ("gemini31", "deepseekchat", "opus47"):
            q = stats[stats.judge.eq(judge) & stats.source.eq(source)].iloc[0]
            lines.append(f"| {LABELS[judge]} | {LABELS[source]} | {q.total_mean_mean:.6f} | {q.total_mean_ci95_low:.6f} | {q.total_mean_ci95_high:.6f} |")
    lines += ["", "Intervals are marginal, descriptive intervals, not tests of pairwise differences or evidence for a sampling explanation. "
              "Each LLM has 180 pooled scores or 90 scores per condition; human has 90 scores. "
              "The 90 reference articles are the resampling units, with SO/SIP paired within article in pooled analyses.", "",
              "## Outputs and validation", ""]
    for name in ("score_distribution_so.csv", "score_distribution_sip.csv", "score_distribution_combined.csv",
                 "pooled_calibration.csv", "rank_correlations_so_sip.csv", "source_rankings_so_sip.csv",
                 "own_model_ranks_so_sip.csv", "own_vendor_ranks_so_sip.csv", "vendor_source_rankings_so_sip.csv",
                 "dimension_bootstrap_ci_so.csv", "own_rank_displacement.csv"):
        if (OUTPUT / name).exists():
            lines.append(f"- `{name}`: {len(read_output(name))} saved rows; SHA-256 `{sha256(OUTPUT / name)}`.")
        else:
            lines.append(f"- `{name}`: pending its original pipeline step; not represented as complete.")
    lines += ["", "Current validation comprises the original input schema/count/key/finite/range and item-median reconstruction checks, "
              "plus independent SciPy checks of the three current pooled coefficient pairs. "
              "Historical independent checks of all bootstrap/rank outputs are not reused as evidence for this run. "
              "The report makes no new significance test.", "",
              own_rank_report(read_output("own_model_ranks_so_sip.csv"), read_output("own_vendor_ranks_so_sip.csv")),
              methods_text(), audit_text(d)]
    content = "\n".join(lines)
    if write:
        text_output("README.md", content, replace=True)
    return content


def main():
    global OUTPUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--step", required=True, choices=["distributions", "correlations", "own-ranks", "dimension-intervals", "report"])
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    if args.output_dir:
        OUTPUT = args.output_dir.resolve()
    if args.step == "report":
        summary_report(read_output("score_distribution_so.csv"))
        print("Report refreshed from saved CSVs and the retained input audit; no scores or ranks recomputed.")
        return
    d = load_data()
    pooled_calibration(d)
    {"distributions": distributions, "correlations": correlations,
     "own-ranks": own_ranks, "dimension-intervals": dimension_intervals}[args.step](d)


if __name__ == "__main__":
    main()
