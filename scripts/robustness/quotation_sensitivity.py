#!/usr/bin/env python3
"""Check how the model ordering on reader distance relates to direct quotations.

Read-only inputs (paths relative to the repository root):
  results/robustness/quote_audit/generated_quote_fragments.csv: one row per quoted
    passage of 25 characters or more in a generated article (quote_audit.py);
  results/distance_evaluation/scores/{rater}_items_median.csv for the three raters:
    item scores Q1--Q12 per article;
  results/distance_evaluation/scores/distance_scores_final.csv: three-rater mean
    D1--D4, used only to verify the dimension scores recomputed from the items;
  results/generation_evaluation/aggregates/paragraph_structure.csv: generated word_count.

Dimension scores follow the scale's coding (items 2, 4, 7 and 11 are reverse-coded):
D1 = mean(Q1, 6-Q2, Q3), D2 = mean(6-Q4, Q5, Q6), D3 = mean(6-Q7, Q8, Q9),
D4 = mean(Q10, 6-Q11, Q12); each is averaged over the three raters. Higher = farther.

Part 1 (quotations). Quoted passages per generated article, by model and condition.

Part 2 (item drop). Q2 asks whether events are presented through identifiable
individuals and Q7 names direct quotes. D1 is recomputed without Q2 and D3 without Q7,
and the six models are ranked on the reduced scores (rank 1 = closest to the reader).

Part 3 (covariate). For each condition and dimension the article score is regressed on
generation-model and reference-article fixed effects plus a quotation covariate
(ordinary least squares; 6 models x 90 reference articles). The covariate is the number
of quoted passages, with log(1 + number) and passages per 1,000 words as alternatives.
The adjusted model mean is the model's mean score minus slope x the model's mean
covariate, i.e. the fitted mean at zero quotation. Model means, adjusted means, the
slope and all pairwise differences carry 95% percentile bootstrap intervals from
10,000 resamples of reference articles (seed 20261128; a resampled reference article
brings its six generated articles; one shared set of resample indices).

Part 4 (within model). Spearman correlation between the number of quoted passages and
each dimension score across the 90 articles of one model (scipy.stats.spearmanr).

CSV values retain full floating-point precision; summary values are rounded.

Outputs in results/robustness/quotation_sensitivity/ (or --output-dir):
  quotation_by_model.csv, model_means.csv, pairwise_differences.csv, slopes.csv,
  within_model.csv, summary.md, _provenance.json.
The quote-audit and paragraph-structure key deepseek maps explicitly to the saved score
key deepseekchat; all output model keys follow the saved distance scores.

Run: python3 -B scripts/robustness/quotation_sensitivity.py
"""

import argparse
import csv
import hashlib
import json
import platform
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import scipy
from scipy.stats import spearmanr


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "results/robustness/quotation_sensitivity"
FRAGMENTS = "results/robustness/quote_audit/generated_quote_fragments.csv"
SCORES = "results/distance_evaluation/scores/distance_scores_final.csv"
PARAGRAPHS = "results/generation_evaluation/aggregates/paragraph_structure.csv"
RATERS = ("gpt54", "sonnet46", "deepseek_v4_pro")
ITEMS = {rater: "results/distance_evaluation/scores/%s_items_median.csv" % rater for rater in RATERS}
INPUTS = (FRAGMENTS, SCORES, PARAGRAPHS) + tuple(ITEMS[rater] for rater in RATERS)
MODELS = ("gpt54", "gemini31", "sonnet46", "opus47", "deepseekchat", "qwen3max")
MODEL_ALIASES = {"deepseek": "deepseekchat"}
CONDITIONS = ("skeleton_only", "skeleton_plus_sip")
DIMENSIONS = ("D1_positioning", "D2_abstraction", "D3_temporal", "D4_framing")
REDUCED = ("D1_without_Q2", "D3_without_Q7")
MEASURES = ("D1_positioning", "D1_without_Q2", "D2_abstraction", "D3_temporal",
            "D3_without_Q7", "D4_framing")
COVARIATES = ("count", "log1p_count", "per_1000_words")
SEED = 20261128
N_RESAMPLES = 10000
CHUNK = 1000


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(relative_path, required, expected_rows=None):
    with (ROOT / relative_path).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        require(set(required) <= set(reader.fieldnames or ()),
                "Missing columns: " + relative_path)
        rows = list(reader)
    if expected_rows is not None:
        require(len(rows) == expected_rows, "Unexpected row count: " + relative_path)
    return rows


def measures_from_items(row):
    q = [None] + [float(row["Q%d" % i]) for i in range(1, 13)]
    require(all(1 <= value <= 5 for value in q[1:]), "Item scores must lie within 1--5")
    return {
        "D1_positioning": (q[1] + (6 - q[2]) + q[3]) / 3,
        "D1_without_Q2": (q[1] + q[3]) / 2,
        "D2_abstraction": ((6 - q[4]) + q[5] + q[6]) / 3,
        "D3_temporal": ((6 - q[7]) + q[8] + q[9]) / 3,
        "D3_without_Q7": (q[8] + q[9]) / 2,
        "D4_framing": (q[10] + (6 - q[11]) + q[12]) / 3,
    }


def load_inputs():
    saved = read_csv(SCORES, ("event_id", "model", "condition", "source") + DIMENSIONS, 1170)
    ids = sorted(row["event_id"] for row in saved if row["source"] == "human")
    require(len(ids) == 90 and len(set(ids)) == 90, "Expected 90 human reference articles")
    index = {article: i for i, article in enumerate(ids)}
    model_index = {model: i for i, model in enumerate(MODELS)}

    human = {measure: np.zeros((len(RATERS), 90)) for measure in MEASURES}
    llm = {condition: {measure: np.zeros((len(RATERS), 6, 90)) for measure in MEASURES}
           for condition in CONDITIONS}
    for r, rater in enumerate(RATERS):
        rows = read_csv(ITEMS[rater], ("event_id", "source", "model", "condition", "judge")
                        + tuple("Q%d" % i for i in range(1, 13)), 1170)
        seen = set()
        for row in rows:
            require(row["judge"] == rater, "Unexpected rater in " + ITEMS[rater])
            values = measures_from_items(row)
            if row["source"] == "human":
                key = ("human", row["event_id"])
                for measure in MEASURES:
                    human[measure][r, index[row["event_id"]]] = values[measure]
            else:
                require(row["source"] == "llm" and row["model"] in model_index
                        and row["condition"] in CONDITIONS, "Unexpected generated row")
                key = (row["model"], row["condition"], row["event_id"])
                for measure in MEASURES:
                    llm[row["condition"]][measure][r, model_index[row["model"]],
                                                   index[row["event_id"]]] = values[measure]
            require(key not in seen, "Duplicate item row: " + str(key))
            seen.add(key)
        require(len(seen) == 1170, "Item coverage differs for " + rater)
    human = {measure: values.mean(axis=0) for measure, values in human.items()}
    llm = {condition: {measure: values.mean(axis=0) for measure, values in block.items()}
           for condition, block in llm.items()}

    # The dimension scores recomputed from the items must equal the saved scores.
    worst = 0.0
    for row in saved:
        for dimension in DIMENSIONS:
            if row["source"] == "human":
                value = human[dimension][index[row["event_id"]]]
            else:
                value = llm[row["condition"]][dimension][model_index[row["model"]],
                                                         index[row["event_id"]]]
            worst = max(worst, abs(value - float(row[dimension])))
    require(worst < 1e-9, "Recomputed dimension scores differ from distance_scores_final.csv")

    counts = {condition: np.zeros((6, 90)) for condition in CONDITIONS}
    for row in read_csv(FRAGMENTS, ("model", "condition", "final_id", "raw_length")):
        model = MODEL_ALIASES.get(row["model"], row["model"])
        require(model in model_index and row["condition"] in CONDITIONS
                and row["final_id"] in index, "Unexpected quote-fragment row")
        require(int(row["raw_length"]) >= 25, "Quoted passages must have 25 characters or more")
        counts[row["condition"]][model_index[model], index[row["final_id"]]] += 1

    words = {condition: np.zeros((6, 90)) for condition in CONDITIONS}
    for row in read_csv(PARAGRAPHS, ("article_id", "source_kind", "model", "condition",
                                     "word_count"), 1170):
        if row["source_kind"] == "human":
            continue
        model = MODEL_ALIASES.get(row["model"], row["model"])
        words[row["condition"]][model_index[model], index[row["article_id"]]] = int(row["word_count"])
    require(all((values > 0).all() for values in words.values()), "Missing generated word counts")
    return ids, human, llm, counts, words, worst


def covariate_values(name, counts, words):
    if name == "count":
        return counts
    if name == "log1p_count":
        return np.log1p(counts)
    return counts / words * 1000.0


def fixed_effects(y, x):
    """Two-way fixed-effects slope and adjusted model means; arrays are (..., 6, 90)."""
    def within(a):
        return (a - a.mean(axis=-1, keepdims=True) - a.mean(axis=-2, keepdims=True)
                + a.mean(axis=(-2, -1), keepdims=True))
    xw, yw = within(x), within(y)
    slope = (xw * yw).sum(axis=(-2, -1)) / (xw ** 2).sum(axis=(-2, -1))
    adjusted = y.mean(axis=-1) - slope[..., None] * x.mean(axis=-1)
    return slope, adjusted


def percentile_interval(distribution):
    require(np.isfinite(distribution).all(), "Non-finite bootstrap result")
    low, high = np.percentile(distribution, [2.5, 97.5], axis=0, method="linear")
    return low, high


def ranks(values):
    order = sorted(range(len(values)), key=lambda i: (values[i], i))
    out = [0] * len(values)
    for position, i in enumerate(order):
        out[i] = position + 1
    return out


def analyse(human, llm, counts, words):
    rng = np.random.RandomState(SEED)
    indices = rng.randint(0, 90, size=(N_RESAMPLES, 90))
    means, pairs, slopes = [], [], []

    def emit(condition, measure, adjustment, point, boot, slope_point=None, slope_boot=None):
        low, high = percentile_interval(boot)
        order = ranks(list(point))
        for m, model in enumerate(MODELS):
            means.append({"condition": condition, "measure": measure, "adjustment": adjustment,
                          "model": model, "mean": float(point[m]), "ci_low": float(low[m]),
                          "ci_high": float(high[m]), "rank_closest_first": order[m],
                          "human_mean": float(human[measure].mean())})
        for a in range(6):
            for b in range(a + 1, 6):
                d_low, d_high = percentile_interval(boot[:, a] - boot[:, b])
                pairs.append({"condition": condition, "measure": measure, "adjustment": adjustment,
                              "model_a": MODELS[a], "model_b": MODELS[b],
                              "difference_a_minus_b": float(point[a] - point[b]),
                              "ci_low": float(d_low), "ci_high": float(d_high)})
        if slope_point is not None:
            s_low, s_high = percentile_interval(slope_boot)
            slopes.append({"condition": condition, "dimension": measure, "covariate": adjustment,
                           "slope": float(slope_point), "ci_low": float(s_low),
                           "ci_high": float(s_high)})

    for condition in CONDITIONS:
        for measure in MEASURES:
            y = llm[condition][measure]
            boot = np.concatenate([y[:, indices[i:i + CHUNK]].mean(axis=2).T
                                   for i in range(0, N_RESAMPLES, CHUNK)])
            emit(condition, measure, "none", y.mean(axis=1), boot)
        for name in COVARIATES:
            x = covariate_values(name, counts[condition], words[condition])
            for dimension in DIMENSIONS:
                y = llm[condition][dimension]
                slope, adjusted = fixed_effects(y, x)
                slope_boot, adjusted_boot = [], []
                for i in range(0, N_RESAMPLES, CHUNK):
                    chunk = indices[i:i + CHUNK]
                    s, a = fixed_effects(np.swapaxes(y[:, chunk], 0, 1),
                                         np.swapaxes(x[:, chunk], 0, 1))
                    slope_boot.append(s)
                    adjusted_boot.append(a)
                emit(condition, dimension, name, adjusted, np.concatenate(adjusted_boot),
                     slope, np.concatenate(slope_boot))
    return means, pairs, slopes


def quotation_rows(counts, words):
    rows = []
    for condition in CONDITIONS:
        for m, model in enumerate(MODELS):
            c, w = counts[condition][m], words[condition][m]
            rows.append({"condition": condition, "model": model, "n_articles": 90,
                         "articles_with_quotation": int((c > 0).sum()),
                         "share_with_quotation": float((c > 0).mean()),
                         "quoted_passages": int(c.sum()),
                         "mean_per_article": float(c.mean()),
                         "median_per_article": float(np.median(c)),
                         "max_per_article": int(c.max()),
                         "mean_per_1000_words": float((c / w * 1000.0).mean())})
    return rows


def within_model_rows(llm, counts):
    rows = []
    for condition in CONDITIONS:
        for m, model in enumerate(MODELS):
            x = counts[condition][m]
            for dimension in DIMENSIONS:
                y = llm[condition][dimension][m]
                row = {"condition": condition, "model": model, "dimension": dimension, "n": 90,
                       "articles_with_quotation": int((x > 0).sum()), "rho": "", "p": ""}
                if np.unique(x).size > 1:
                    rho, p_value = spearmanr(x, y)
                    require(np.isfinite([rho, p_value]).all(), "Non-finite Spearman result")
                    row.update({"rho": float(rho), "p": float(p_value)})
                rows.append(row)
    return rows


def summary_text(quotations, means, pairs, slopes, within):
    label = {"gpt54": "GPT-5.4", "gemini31": "Gemini 3.1 Pro", "sonnet46": "Sonnet 4.6",
             "opus47": "Opus 4.7", "deepseekchat": "DeepSeek-V3.2", "qwen3max": "Qwen3-Max"}

    def mean_row(condition, measure, adjustment, model):
        return next(row for row in means
                    if (row["condition"], row["measure"], row["adjustment"], row["model"])
                    == (condition, measure, adjustment, model))

    lines = ["# Direct quotations and the model ordering on reader distance", "",
             "Quoted passages are passages of 25 characters or more inside quotation marks "
             "(generated_quote_fragments.csv). Scores are three-rater means on 1--5, higher = farther; "
             "rank 1 is the model closest to the reader. Intervals are 95% percentile bootstrap "
             "intervals from 10,000 resamples of reference articles (seed 20261128). Adjusted means are "
             "fitted means at zero quotation from a regression with generation-model and "
             "reference-article fixed effects and a quotation covariate.", ""]
    for condition in CONDITIONS:
        lines.extend(("## %s" % condition, "", "### Quoted passages per article", "",
                      "| Model | Articles with a quotation | Mean per article | Median | Max | "
                      "Mean per 1,000 words |", "|---|---:|---:|---:|---:|---:|"))
        for row in quotations:
            if row["condition"] == condition:
                lines.append("| %s | %d / 90 (%.0f%%) | %.2f | %.1f | %d | %.2f |" % (
                    label[row["model"]], row["articles_with_quotation"],
                    100 * row["share_with_quotation"], row["mean_per_article"],
                    row["median_per_article"], row["max_per_article"], row["mean_per_1000_words"]))
        lines.extend(("", "### Model means, with and without the items that mention individuals "
                      "(Q2) and direct quotes (Q7)", "",
                      "| Model | D1 | D1 without Q2 | D3 | D3 without Q7 | D2 | D4 |",
                      "|---|---:|---:|---:|---:|---:|---:|"))
        shown = ("D1_positioning", "D1_without_Q2", "D3_temporal", "D3_without_Q7",
                 "D2_abstraction", "D4_framing")
        for model in MODELS:
            cells = []
            for measure in shown:
                row = mean_row(condition, measure, "none", model)
                cells.append("%.2f (%d)" % (row["mean"], row["rank_closest_first"]))
            lines.append("| %s | %s |" % (label[model], " | ".join(cells)))
        lines.append("| Human | %s |" % " | ".join(
            "%.2f" % mean_row(condition, measure, "none", MODELS[0])["human_mean"] for measure in shown))
        lines.extend(("", "Cells give the mean and, in parentheses, the rank among the six models.", ""))
        for name, title in (("count", "number of quoted passages"),
                            ("log1p_count", "log(1 + number of quoted passages)"),
                            ("per_1000_words", "quoted passages per 1,000 words")):
            lines.extend(("### Adjusted means at zero quotation; covariate: %s" % title, "",
                          "| Model | D1 | D2 | D3 | D4 |", "|---|---:|---:|---:|---:|"))
            for model in MODELS:
                cells = []
                for dimension in DIMENSIONS:
                    row = mean_row(condition, dimension, name, model)
                    cells.append("%.2f [%.2f, %.2f] (%d)" % (row["mean"], row["ci_low"],
                                                            row["ci_high"], row["rank_closest_first"]))
                lines.append("| %s | %s |" % (label[model], " | ".join(cells)))
            cells = []
            for dimension in DIMENSIONS:
                row = next(s for s in slopes if (s["condition"], s["dimension"], s["covariate"])
                           == (condition, dimension, name))
                cells.append("%+.4f [%+.4f, %+.4f]" % (row["slope"], row["ci_low"], row["ci_high"]))
            lines.extend(("| Slope | %s |" % " | ".join(cells), ""))
        lines.extend(("### Differences from Qwen3-Max (other model minus Qwen3-Max)", "",
                      "| Model | Measure | Unadjusted | Adjusted for number of quoted passages |",
                      "|---|---|---:|---:|"))
        for model in MODELS[:-1]:
            for dimension in DIMENSIONS:
                cells = []
                for adjustment in ("none", "count"):
                    row = next(p for p in pairs
                               if (p["condition"], p["measure"], p["adjustment"], p["model_a"],
                                   p["model_b"]) == (condition, dimension, adjustment, model, "qwen3max"))
                    cells.append("%+.2f [%+.2f, %+.2f]" % (row["difference_a_minus_b"],
                                                          row["ci_low"], row["ci_high"]))
                lines.append("| %s | %s | %s |" % (label[model], dimension, " | ".join(cells)))
        lines.extend(("", "### Within-model Spearman correlation of quoted passages with the score", "",
                      "| Model | D1 | D2 | D3 | D4 |", "|---|---:|---:|---:|---:|"))
        for model in MODELS:
            cells = []
            for dimension in DIMENSIONS:
                row = next(w for w in within if (w["condition"], w["model"], w["dimension"])
                           == (condition, model, dimension))
                cells.append("--" if row["rho"] == "" else "%+.2f (p = %.3f)" % (row["rho"], row["p"]))
            lines.append("| %s | %s |" % (label[model], " | ".join(cells)))
        lines.append("")
    lines.extend(("The adjustment is a linear extrapolation to zero quotation and is observational: "
                  "it describes how the ordering relates to quotation and does not identify what the "
                  "scores would be had the models written without quotations.", ""))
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

    ids, human, llm, counts, words, worst = load_inputs()
    require(int(counts["skeleton_only"].sum()) == 1458,
            "Skeleton-Only quoted passages differ from the quote audit total of 1,458")
    quotations = quotation_rows(counts, words)
    means, pairs, slopes = analyse(human, llm, counts, words)
    within = within_model_rows(llm, counts)
    require((len(quotations), len(means), len(pairs), len(slopes), len(within))
            == (12, 216, 540, 24, 48), "Unexpected output row counts")
    summary = summary_text(quotations, means, pairs, slopes, within)
    require(input_hashes == {path: sha256(ROOT / path) for path in INPUTS},
            "An input changed while the check was running")
    require(script_hash == sha256(script), "The script changed while running")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.output_dir / "quotation_by_model.csv", quotations)
    write_csv(args.output_dir / "model_means.csv", means)
    write_csv(args.output_dir / "pairwise_differences.csv", pairs)
    write_csv(args.output_dir / "slopes.csv", slopes)
    write_csv(args.output_dir / "within_model.csv", within)
    (args.output_dir / "summary.md").write_text(summary, encoding="utf-8")
    provenance = {
        "inputs": [{"path": path, "sha256": value} for path, value in input_hashes.items()],
        "script": {"path": script.relative_to(ROOT).as_posix(), "sha256": script_hash},
        "started_at_utc": started.isoformat(),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "dimension_coding": "D1 = mean(Q1, 6-Q2, Q3); D2 = mean(6-Q4, Q5, Q6); "
                            "D3 = mean(6-Q7, Q8, Q9); D4 = mean(Q10, 6-Q11, Q12); three-rater mean",
        "recomputed_vs_saved_max_abs_difference": worst,
        "reduced_scores": "D1_without_Q2 = mean(Q1, Q3); D3_without_Q7 = mean(Q8, Q9)",
        "quoted_passage": "passage of 25 characters or more inside quotation marks, from quote_audit.py",
        "regression": "ordinary least squares with generation-model and reference-article fixed "
                      "effects and one quotation covariate; 6 models x 90 reference articles per condition",
        "adjusted_mean": "model mean score minus slope x model mean covariate (fitted mean at zero quotation)",
        "covariates": list(COVARIATES),
        "bootstrap": "percentile 95% interval; linear 2.5th/97.5th percentiles; reference articles "
                     "resampled with replacement together with their six generated articles; one "
                     "shared index matrix",
        "seed": SEED, "n_resamples": N_RESAMPLES,
        "random_generator": "numpy.random.RandomState (MT19937)",
        "within_model": "scipy.stats.spearmanr, default two-sided p value; n = 90 articles",
        "rank": "1 = lowest mean among the six models (closest to the reader)",
        "models": list(MODELS), "conditions": list(CONDITIONS), "model_aliases": MODEL_ALIASES,
        "reference_count": len(ids),
        "environment": {"python": platform.python_version(), "numpy": np.__version__,
                        "scipy": scipy.__version__, "platform": platform.platform()},
    }
    (args.output_dir / "_provenance.json").write_text(
        json.dumps(provenance, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("Wrote 12 quotation rows, 216 model means, 540 pairwise differences, 24 slopes "
          "and 48 within-model correlations; 10000 article resamples.")


if __name__ == "__main__":
    main()
