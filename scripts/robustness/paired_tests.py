#!/usr/bin/env python3
"""Human-vs-LLM and SO-vs-SIP contrasts with the reference article as the unit.

Every generated article is written from one human reference article, so each
contrast is computed on per-reference differences (n = 90 reference articles).

Read-only inputs (paths relative to the repository root):
  results/emotion_dynamics/cross_method/article_metrics/K8_full_corpus/ and
    K8_human_corpus/emotion_dynamics_article_level_K8.csv: variability and peak
    position of valence, arousal and dominance per article;
  results/emotion_dynamics/llm_judge/by_source_headline_K8.csv: dominant-emotion
    entropy per article;
  results/emotion_dynamics/llm_judge/consensus_ekman7_K8.csv: segment scores of the
    seven categories, averaged over the eight segments of an article;
  results/distance_evaluation/scores/{rater}_dimensions.csv for the three raters:
    D1--D4 per article and rater;
  results/emotion_dynamics/condition_comparisons/human_vs_llm_SO_only.csv and
  results/distance_evaluation/condition_comparisons/{human_vs_llm_SO_only,
    SO_vs_SIP_paired}.csv: saved tests, used only to verify that this script reads
    the same values (their raw p values are reproduced before anything is written).

Families (Benjamini-Hochberg within each family and condition):
  emotion_dynamics    7 metrics x 6 LLMs: LLM article minus its reference article.
  emotion_class       7 category means x 6 LLMs: same pairing, each condition alone.
  distance_by_rater   4 dimensions x 3 raters: the mean of the six LLM articles
                      written from a reference minus that reference, per rater;
                      the three-rater mean (4 dimensions and their mean) forms a
                      separate family of 5.
  distance_by_model   4 dimensions x 6 LLMs on three-rater means; the mean of the
                      four dimensions per LLM forms a separate family of 6.
  distance_so_vs_sip  4 dimensions x 3 raters: per reference, the mean over the six
                      LLMs of Skeleton-Plus-SIP minus Skeleton-Only; the three-rater
                      mean forms a separate family of 5.
Human-vs-LLM families are computed for Skeleton-Only and Skeleton-Plus-SIP separately.

Each row reports the paired t test (scipy.stats.ttest_rel) and the Wilcoxon
signed-rank test (scipy.stats.wilcoxon, zero_method="wilcox") on the 90 differences,
d_z (mean difference over the SD of the differences), Cohen's d with the pooled SD
of the two groups, and 95% percentile bootstrap intervals for the mean difference
and d_z from 10,000 resamples of reference articles (seed 20261128; one shared set
of resample indices). The column original_p gives the test that treats articles as
independent: Welch's t of 90 LLM against 90 human articles (emotion families),
Welch's t of 540 LLM against 90 human articles per rater (distance_by_rater), and
the Wilcoxon signed-rank test over 540 model-article pairs (distance_so_vs_sip).
CSV values retain full floating-point precision; summary values are rounded.

Outputs in results/robustness/paired_tests/ (or --output-dir):
  emotion_dynamics.csv, emotion_class.csv, distance_by_rater.csv,
  distance_by_model.csv, distance_so_vs_sip.csv, summary.md, _provenance.json.
Output model keys: gpt54, opus47, sonnet46, gemini31, deepseek, qwen3max.

Run: python3 -B scripts/robustness/paired_tests.py
"""

import argparse
import csv
import hashlib
import json
import platform
import warnings
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import scipy
from scipy.stats import false_discovery_control, ttest_ind, ttest_rel, wilcoxon


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "results/robustness/paired_tests"
ARC_LLM = "results/emotion_dynamics/cross_method/article_metrics/K8_full_corpus/emotion_dynamics_article_level_K8.csv"
ARC_HUMAN = "results/emotion_dynamics/cross_method/article_metrics/K8_human_corpus/emotion_dynamics_article_level_K8.csv"
HEADLINE = "results/emotion_dynamics/llm_judge/by_source_headline_K8.csv"
EKMAN = "results/emotion_dynamics/llm_judge/consensus_ekman7_K8.csv"
RATERS = ("gpt54", "sonnet46", "deepseek_v4_pro")
RATER_FILES = {rater: "results/distance_evaluation/scores/%s_dimensions.csv" % rater for rater in RATERS}
SAVED_ED = "results/emotion_dynamics/condition_comparisons/human_vs_llm_SO_only.csv"
SAVED_DISTANCE = "results/distance_evaluation/condition_comparisons/human_vs_llm_SO_only.csv"
SAVED_SIP = "results/distance_evaluation/condition_comparisons/SO_vs_SIP_paired.csv"
INPUTS = (ARC_LLM, ARC_HUMAN, HEADLINE, EKMAN) + tuple(RATER_FILES[r] for r in RATERS) + (
    SAVED_ED, SAVED_DISTANCE, SAVED_SIP)

MODELS = ("gpt54", "opus47", "sonnet46", "gemini31", "deepseek", "qwen3max")
ARC_KEYS = {"gpt54": "gpt54", "opus47": "opus47", "sonnet46": "sonnet46",
            "gemini31pro": "gemini31", "deepseek_v3_2": "deepseek", "qwen3_max": "qwen3max"}
DISTANCE_KEYS = {"gpt54": "gpt54", "opus47": "opus47", "sonnet46": "sonnet46",
                 "gemini31": "gemini31", "deepseekchat": "deepseek", "qwen3max": "qwen3max"}
CONDITIONS = ("skeleton_only", "skeleton_plus_sip")
ARC_METRICS = ("variability_V", "variability_A", "variability_D",
               "peak_position_V", "peak_position_A", "peak_position_D")
METRICS = ("emotional_entropy",) + ARC_METRICS
EKMAN7 = ("anger", "disgust", "fear", "joy", "sadness", "surprise", "neutral")
DIMENSIONS = ("D1_positioning", "D2_abstraction", "D3_temporal", "D4_framing")
RATER_MEAN = "three_rater_mean"
OVERALL = "mean_of_dimensions"
SEED = 20261128
N_RESAMPLES = 10000
ALPHA = 0.05


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(relative_path, required, expected_rows=None):
    with (ROOT / relative_path).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        require(set(required) <= set(reader.fieldnames or ()), "Missing columns: " + relative_path)
        rows = list(reader)
    if expected_rows is not None:
        require(len(rows) == expected_rows, "Unexpected row count: " + relative_path)
    return rows


def load_inputs():
    human_rows = read_csv(ARC_HUMAN, ("article_id", "source") + ARC_METRICS, 90)
    ids = sorted(row["article_id"] for row in human_rows)
    require(len(set(ids)) == 90, "Expected 90 reference articles")
    index = {article: i for i, article in enumerate(ids)}
    model_index = {model: i for i, model in enumerate(MODELS)}

    def block():
        return np.full((6, 90), np.nan)

    human, llm = {}, {condition: {} for condition in CONDITIONS}
    for measure in METRICS + EKMAN7:
        human[measure] = np.full(90, np.nan)
        for condition in CONDITIONS:
            llm[condition][measure] = block()

    for row in human_rows:
        require(row["source"] == "human", "Unexpected source in " + ARC_HUMAN)
        for metric in ARC_METRICS:
            human[metric][index[row["article_id"]]] = float(row[metric])
    for row in read_csv(ARC_LLM, ("article_id", "source", "condition") + ARC_METRICS, 1080):
        model = ARC_KEYS[row["source"]]
        for metric in ARC_METRICS:
            llm[row["condition"]][metric][model_index[model], index[row["article_id"]]] = float(row[metric])

    for row in read_csv(HEADLINE, ("article_uid", "source", "condition", "emotional_entropy"), 1170):
        article = row["article_uid"].split("__")[-1]
        value = float(row["emotional_entropy"])
        if row["source"] == "human":
            human["emotional_entropy"][index[article]] = value
        else:
            llm[row["condition"]]["emotional_entropy"][model_index[row["source"]], index[article]] = value

    sums, counts = {}, {}
    for row in read_csv(EKMAN, ("article_uid", "source", "condition", "original_article_id") + EKMAN7, 9360):
        key = (row["source"], row["condition"], row["original_article_id"])
        sums[key] = sums.get(key, np.zeros(7)) + np.array([float(row[c]) for c in EKMAN7])
        counts[key] = counts.get(key, 0) + 1
    require(len(sums) == 1170 and set(counts.values()) == {8}, "Expected eight segments per article")
    for (source, condition, article), total in sums.items():
        for k, category in enumerate(EKMAN7):
            if source == "human":
                human[category][index[article]] = total[k] / 8
            else:
                llm[condition][category][model_index[source], index[article]] = total[k] / 8

    distance_human = {rater: {d: np.full(90, np.nan) for d in DIMENSIONS} for rater in RATERS}
    distance_llm = {rater: {c: {d: block() for d in DIMENSIONS} for c in CONDITIONS} for rater in RATERS}
    for rater in RATERS:
        for row in read_csv(RATER_FILES[rater], ("event_id", "source", "model", "condition", "judge")
                            + DIMENSIONS, 1170):
            require(row["judge"] == rater, "Unexpected rater in " + RATER_FILES[rater])
            for dimension in DIMENSIONS:
                value = float(row[dimension])
                if row["source"] == "human":
                    distance_human[rater][dimension][index[row["event_id"]]] = value
                else:
                    distance_llm[rater][row["condition"]][dimension][
                        model_index[DISTANCE_KEYS[row["model"]]], index[row["event_id"]]] = value

    arrays = list(human.values()) + [a for c in CONDITIONS for a in llm[c].values()]
    for rater in RATERS:
        arrays += list(distance_human[rater].values())
        arrays += [a for c in CONDITIONS for a in distance_llm[rater][c].values()]
    require(all(np.isfinite(a).all() for a in arrays), "Missing or non-finite article values")
    return ids, human, llm, distance_human, distance_llm


class Tester:
    """Paired statistics with one shared set of bootstrap resamples."""

    def __init__(self):
        rng = np.random.RandomState(SEED)
        self.indices = rng.randint(0, 90, size=(N_RESAMPLES, 90))
        self.messages = set()

    def paired(self, a, b):
        a, b = np.asarray(a, float), np.asarray(b, float)
        d = a - b
        sd = d.std(ddof=1)
        require(sd > 0, "Constant paired differences")
        t = ttest_rel(a, b)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            w = wilcoxon(d, zero_method="wilcox", alternative="two-sided")
        self.messages.update(str(item.message) for item in caught)
        pooled = np.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2)
        resampled = d[self.indices]
        means = resampled.mean(axis=1)
        dz = means / resampled.std(axis=1, ddof=1)
        require(np.isfinite(dz).all(), "Non-finite bootstrap effect size")
        low, high = np.percentile(means, [2.5, 97.5], method="linear")
        dz_low, dz_high = np.percentile(dz, [2.5, 97.5], method="linear")
        return {"n_pairs": len(d), "mean_first": float(a.mean()), "mean_second": float(b.mean()),
                "mean_diff": float(d.mean()), "ci_low": float(low), "ci_high": float(high),
                "cohens_d": float((a.mean() - b.mean()) / pooled),
                "dz": float(d.mean() / sd), "dz_ci_low": float(dz_low), "dz_ci_high": float(dz_high),
                "n_positive": int((d > 0).sum()), "n_negative": int((d < 0).sum()),
                "t": float(t.statistic), "df": len(d) - 1, "p_t": float(t.pvalue),
                "wilcoxon_w": float(w.statistic), "p_w": float(w.pvalue)}


def add_q(rows, keys=("p_t", "p_w", "original_p")):
    """Benjamini-Hochberg within the family formed by these rows."""
    for key in keys:
        values = [row[key] for row in rows]
        if any(value == "" for value in values):
            for row in rows:
                row[key.replace("p_", "q_").replace("_p", "_q")] = ""
            continue
        adjusted = false_discovery_control(np.array(values, float), method="bh")
        for row, q in zip(rows, adjusted):
            row[key.replace("p_", "q_").replace("_p", "_q")] = float(q)
    return rows


def emotion_rows(tester, human, llm, measures, family):
    rows = []
    for condition in CONDITIONS:
        block = []
        for m, model in enumerate(MODELS):
            for measure in measures:
                a, b = llm[condition][measure][m], human[measure]
                row = {"family": family, "condition": condition, "model": model, "measure": measure}
                row.update(tester.paired(a, b))
                row["original_test"] = "Welch t, 90 LLM vs 90 human articles"
                row["original_p"] = float(ttest_ind(a, b, equal_var=False).pvalue)
                block.append(row)
        rows.extend(add_q(block))
    return rows


def rater_mean(values):
    return np.mean([values[rater] for rater in RATERS], axis=0)


def distance_rater_rows(tester, distance_human, distance_llm):
    rows = []
    for condition in CONDITIONS:
        block = []
        for rater in RATERS:
            for dimension in DIMENSIONS:
                scores = distance_llm[rater][condition][dimension]
                b = distance_human[rater][dimension]
                row = {"family": "distance_by_rater", "condition": condition, "rater": rater,
                       "measure": dimension}
                row.update(tester.paired(scores.mean(axis=0), b))
                row["original_test"] = "Welch t, 540 LLM vs 90 human articles"
                row["original_p"] = float(ttest_ind(scores.ravel(), b, equal_var=False).pvalue)
                block.append(row)
        rows.extend(add_q(block))
        block = []
        per_dimension = []
        for dimension in DIMENSIONS + (OVERALL,):
            if dimension == OVERALL:
                a = np.mean([x[0] for x in per_dimension], axis=0)
                b = np.mean([x[1] for x in per_dimension], axis=0)
            else:
                a = rater_mean({r: distance_llm[r][condition][dimension].mean(axis=0) for r in RATERS})
                b = rater_mean({r: distance_human[r][dimension] for r in RATERS})
                per_dimension.append((a, b))
            row = {"family": "distance_by_rater", "condition": condition, "rater": RATER_MEAN,
                   "measure": dimension}
            row.update(tester.paired(a, b))
            row.update({"original_test": "", "original_p": ""})
            block.append(row)
        rows.extend(add_q(block))
    return rows


def distance_model_rows(tester, distance_human, distance_llm):
    rows = []
    for condition in CONDITIONS:
        dimension_block, overall_block = [], []
        for m, model in enumerate(MODELS):
            pairs = []
            for dimension in DIMENSIONS:
                a = rater_mean({r: distance_llm[r][condition][dimension][m] for r in RATERS})
                b = rater_mean({r: distance_human[r][dimension] for r in RATERS})
                pairs.append((a, b))
                row = {"family": "distance_by_model", "condition": condition, "model": model,
                       "measure": dimension}
                row.update(tester.paired(a, b))
                row.update({"original_test": "", "original_p": ""})
                dimension_block.append(row)
            row = {"family": "distance_by_model", "condition": condition, "model": model, "measure": OVERALL}
            row.update(tester.paired(np.mean([p[0] for p in pairs], axis=0),
                                     np.mean([p[1] for p in pairs], axis=0)))
            row.update({"original_test": "", "original_p": ""})
            overall_block.append(row)
        rows.extend(add_q(dimension_block))
        rows.extend(add_q(overall_block))
    return rows


def distance_sip_rows(tester, distance_llm):
    rows, block = [], []
    for rater in RATERS:
        for dimension in DIMENSIONS:
            so = distance_llm[rater]["skeleton_only"][dimension]
            sip = distance_llm[rater]["skeleton_plus_sip"][dimension]
            row = {"family": "distance_so_vs_sip", "condition": "skeleton_plus_sip minus skeleton_only",
                   "rater": rater, "measure": dimension}
            row.update(tester.paired(sip.mean(axis=0), so.mean(axis=0)))
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                original = wilcoxon((sip - so).ravel(), zero_method="wilcox", alternative="two-sided")
            row["original_test"] = "Wilcoxon signed-rank, 540 model-article pairs"
            row["original_p"] = float(original.pvalue)
            block.append(row)
    rows.extend(add_q(block))
    block, pairs = [], []
    for dimension in DIMENSIONS + (OVERALL,):
        if dimension == OVERALL:
            a = np.mean([p[0] for p in pairs], axis=0)
            b = np.mean([p[1] for p in pairs], axis=0)
        else:
            a = rater_mean({r: distance_llm[r]["skeleton_plus_sip"][dimension].mean(axis=0) for r in RATERS})
            b = rater_mean({r: distance_llm[r]["skeleton_only"][dimension].mean(axis=0) for r in RATERS})
            pairs.append((a, b))
        row = {"family": "distance_so_vs_sip", "condition": "skeleton_plus_sip minus skeleton_only",
               "rater": RATER_MEAN, "measure": dimension}
        row.update(tester.paired(a, b))
        row.update({"original_test": "", "original_p": ""})
        block.append(row)
    rows.extend(add_q(block))
    return rows


def verify_against_saved(emotion, classes, by_rater, sip):
    """The tests that treat articles as independent must reproduce the saved p values."""
    saved_keys = {v: k for k, v in ARC_KEYS.items()}
    worst = 0.0
    saved = {(row["llm"], row["metric"]): float(row["raw_p"])
             for row in read_csv(SAVED_ED, ("llm", "metric", "raw_p"), 102)}
    for row in emotion + classes:
        if row["condition"] != "skeleton_only":
            continue
        metric = row["measure"] if row["family"] == "emotion_dynamics" else "ekman_" + row["measure"]
        worst = max(worst, abs(saved[(saved_keys[row["model"]], metric)] - row["original_p"]))
    saved = {(row["judge"], row["dimension"]): float(row["raw_p"])
             for row in read_csv(SAVED_DISTANCE, ("judge", "dimension", "raw_p"))}
    for row in by_rater:
        if row["condition"] == "skeleton_only" and row["rater"] in RATERS:
            worst = max(worst, abs(saved[(row["rater"], row["measure"])] - row["original_p"]))
    require(worst < 1e-9, "Welch p values differ from the saved comparisons")
    saved = {(row["judge"], row["dimension"]): float(row["raw_p"])
             for row in read_csv(SAVED_SIP, ("judge", "dimension", "raw_p"))}
    relative = 0.0
    for row in sip:
        if row["rater"] in RATERS:
            reference = saved[(row["rater"], row["measure"])]
            relative = max(relative, abs(reference - row["original_p"]) / max(reference, 1e-300))
    require(relative < 1e-6, "Wilcoxon p values differ from the saved SO-vs-SIP comparisons")
    return worst, relative


def significant(rows, key):
    return sum(1 for row in rows if row[key] != "" and row[key] < ALPHA)


def summary_text(emotion, classes, by_rater, by_model, sip):
    label = {"gpt54": "GPT-5.4", "opus47": "Opus 4.7", "sonnet46": "Sonnet 4.6",
             "gemini31": "Gemini 3.1 Pro", "deepseek": "DeepSeek-V3.2", "qwen3max": "Qwen3-Max"}
    lines = ["# Contrasts with the reference article as the unit", "",
             "Each contrast is computed on per-reference differences (n = 90). q values are "
             "Benjamini-Hochberg adjusted within the family and condition; a contrast is counted as "
             "significant at q < 0.05. d_z is the mean difference over the SD of the differences; d is "
             "Cohen's d with the pooled SD. The original test treats articles as independent (see the "
             "script docstring). Intervals in the CSV files are 95% percentile bootstrap intervals from "
             "10,000 resamples of reference articles (seed 20261128).", ""]
    for condition in CONDITIONS:
        rows = [r for r in emotion if r["condition"] == condition]
        lines.extend(("## Emotion dynamics, human vs. LLM, %s" % condition, "",
                      "Significant contrasts of 42: paired t %d, Wilcoxon %d, original Welch t %d." % (
                          significant(rows, "q_t"), significant(rows, "q_w"), significant(rows, "original_q")),
                      "", "| Metric | Human mean | " + " | ".join(label[m] for m in MODELS) + " | Significant (paired t / original) |",
                      "|---|---:|" + "---:|" * 6 + "---:|"))
        for measure in METRICS:
            cells, sub = [], [r for r in rows if r["measure"] == measure]
            for model in MODELS:
                r = next(x for x in sub if x["model"] == model)
                cells.append("%.3f (d %+.2f, d_z %+.2f, q %.3f%s)" % (
                    r["mean_first"], r["cohens_d"], r["dz"], r["q_t"], "*" if r["q_t"] < ALPHA else ""))
            lines.append("| %s | %.3f | %s | %d / %d |" % (measure, sub[0]["mean_second"], " | ".join(cells),
                                                           significant(sub, "q_t"), significant(sub, "original_q")))
        lines.extend(("", "Significant contrasts by LLM (paired t / original): " + ", ".join(
            "%s %d / %d" % (label[m], significant([r for r in rows if r["model"] == m], "q_t"),
                            significant([r for r in rows if r["model"] == m], "original_q")) for m in MODELS) + ".", ""))
        rows = [r for r in classes if r["condition"] == condition]
        lines.extend(("## Category means, human vs. LLM, %s" % condition, "",
                      "Significant contrasts of 42: paired t %d, Wilcoxon %d, original Welch t %d." % (
                          significant(rows, "q_t"), significant(rows, "q_w"), significant(rows, "original_q")),
                      "", "| Category | Human mean | " + " | ".join(label[m] for m in MODELS) + " |",
                      "|---|---:|" + "---:|" * 6))
        for measure in EKMAN7:
            sub = [r for r in rows if r["measure"] == measure]
            cells = []
            for model in MODELS:
                r = next(x for x in sub if x["model"] == model)
                cells.append("%.3f (q %.3f%s)" % (r["mean_first"], r["q_t"], "*" if r["q_t"] < ALPHA else ""))
            lines.append("| %s | %.3f | %s |" % (measure, sub[0]["mean_second"], " | ".join(cells)))
        lines.append("")
        rows = [r for r in by_rater if r["condition"] == condition]
        lines.extend(("## Reader distance, human vs. LLM (six-LLM mean per reference), %s" % condition, "",
                      "| Rater | " + " | ".join(DIMENSIONS + (OVERALL,)) + " |", "|---|" + "---:|" * 5))
        for rater in RATERS + (RATER_MEAN,):
            cells = []
            for measure in DIMENSIONS + (OVERALL,):
                found = [r for r in rows if r["rater"] == rater and r["measure"] == measure]
                cells.append("--" if not found else "%+.2f (d_z %.2f, q %.2g%s)" % (
                    found[0]["mean_diff"], found[0]["dz"], found[0]["q_t"],
                    "*" if found[0]["q_t"] < ALPHA else ""))
            lines.append("| %s | %s |" % (rater, " | ".join(cells)))
        rows = [r for r in by_model if r["condition"] == condition]
        lines.extend(("", "## Reader distance, human vs. each LLM (three-rater mean), %s" % condition, "",
                      "| LLM | " + " | ".join(DIMENSIONS + (OVERALL,)) + " |", "|---|" + "---:|" * 5))
        for model in MODELS:
            cells = []
            for measure in DIMENSIONS + (OVERALL,):
                r = next(x for x in rows if x["model"] == model and x["measure"] == measure)
                cells.append("%+.2f (d %.2f, d_z %.2f, q %.2g%s)" % (
                    r["mean_diff"], r["cohens_d"], r["dz"], r["q_t"], "*" if r["q_t"] < ALPHA else ""))
            lines.append("| %s | %s |" % (label[model], " | ".join(cells)))
        lines.append("")
    lines.extend(("## Reader distance, Skeleton-Plus-SIP minus Skeleton-Only (six-LLM mean per reference)", "",
                  "| Rater | " + " | ".join(DIMENSIONS + (OVERALL,)) + " |", "|---|" + "---:|" * 5))
    for rater in RATERS + (RATER_MEAN,):
        cells = []
        for measure in DIMENSIONS + (OVERALL,):
            found = [r for r in sip if r["rater"] == rater and r["measure"] == measure]
            cells.append("--" if not found else "%+.2f (d_z %.2f, q %.2g%s)" % (
                found[0]["mean_diff"], found[0]["dz"], found[0]["q_t"], "*" if found[0]["q_t"] < ALPHA else ""))
        lines.append("| %s | %s |" % (rater, " | ".join(cells)))
    per_rater = [r for r in sip if r["rater"] in RATERS]
    lines.extend(("", "Per-rater contrasts significant of 12: paired t %d, Wilcoxon %d, original %d." % (
        significant(per_rater, "q_t"), significant(per_rater, "q_w"), significant(per_rater, "original_q")), ""))
    return "\n".join(lines)


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT,
                        help="Output directory; inputs remain the official repository files")
    args = parser.parse_args()
    started = datetime.now(timezone.utc)
    script = Path(__file__).resolve()
    input_hashes = {path: sha256(ROOT / path) for path in INPUTS}
    script_hash = sha256(script)

    ids, human, llm, distance_human, distance_llm = load_inputs()
    tester = Tester()
    emotion = emotion_rows(tester, human, llm, METRICS, "emotion_dynamics")
    classes = emotion_rows(tester, human, llm, EKMAN7, "emotion_class")
    by_rater = distance_rater_rows(tester, distance_human, distance_llm)
    by_model = distance_model_rows(tester, distance_human, distance_llm)
    sip = distance_sip_rows(tester, distance_llm)
    require((len(emotion), len(classes), len(by_rater), len(by_model), len(sip)) == (84, 84, 34, 60, 17),
            "Unexpected output row counts")
    welch_gap, wilcoxon_gap = verify_against_saved(emotion, classes, by_rater, sip)
    summary = summary_text(emotion, classes, by_rater, by_model, sip)
    require(input_hashes == {path: sha256(ROOT / path) for path in INPUTS},
            "An input changed while the analysis was running")
    require(script_hash == sha256(script), "The script changed while running")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.output_dir / "emotion_dynamics.csv", emotion)
    write_csv(args.output_dir / "emotion_class.csv", classes)
    write_csv(args.output_dir / "distance_by_rater.csv", by_rater)
    write_csv(args.output_dir / "distance_by_model.csv", by_model)
    write_csv(args.output_dir / "distance_so_vs_sip.csv", sip)
    (args.output_dir / "summary.md").write_text(summary, encoding="utf-8")
    provenance = {
        "inputs": [{"path": path, "sha256": value} for path, value in input_hashes.items()],
        "script": {"path": script.relative_to(ROOT).as_posix(), "sha256": script_hash},
        "started_at_utc": started.isoformat(),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "unit": "reference article (n = 90); differences are first minus second (LLM minus human, "
                "or Skeleton-Plus-SIP minus Skeleton-Only)",
        "tests": "scipy.stats.ttest_rel; scipy.stats.wilcoxon(zero_method='wilcox', two-sided, default method)",
        "effect_sizes": "d_z = mean difference / SD of differences; Cohen's d with pooled SD of the two groups",
        "multiple_comparisons": "scipy.stats.false_discovery_control(method='bh') within family and condition",
        "bootstrap": "percentile 95% interval; linear 2.5th/97.5th percentiles; reference articles "
                     "resampled with replacement; one shared index matrix",
        "seed": SEED, "n_resamples": N_RESAMPLES,
        "random_generator": "numpy.random.RandomState (MT19937)",
        "verification": {"max_abs_difference_welch_p_vs_saved": welch_gap,
                         "max_relative_difference_wilcoxon_p_vs_saved": wilcoxon_gap},
        "wilcoxon_messages": sorted(tester.messages),
        "models": list(MODELS), "raters": list(RATERS), "conditions": list(CONDITIONS),
        "reference_count": len(ids),
        "environment": {"python": platform.python_version(), "numpy": np.__version__,
                        "scipy": scipy.__version__, "platform": platform.platform()},
    }
    (args.output_dir / "_provenance.json").write_text(
        json.dumps(provenance, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("Wrote 84 emotion-dynamics rows, 84 category rows, 34 distance-by-rater rows, "
          "60 distance-by-model rows and 17 SO-vs-SIP rows; 10000 article resamples.")


if __name__ == "__main__":
    main()
