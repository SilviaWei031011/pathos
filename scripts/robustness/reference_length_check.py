#!/usr/bin/env python3
"""Check reference-article length against interpretive framing without API calls.

Read-only inputs (paths relative to the repository root):
  data/human_articles/sources.csv: final_id and human word_count;
  results/generation_evaluation/aggregates/paragraph_structure.csv: generated
    word_count, joined by article_id, model and condition (human rows ignored);
  results/distance_evaluation/scores/distance_scores_final.csv: saved three-rater
    mean D1_positioning, D2_abstraction, D3_temporal and D4_framing, on 1--5.

Short references have fewer than 800 words; the specified eight-ID set is
asserted. For each of six models and two conditions, compute D4, D4 minus the
paired human score, and generated/human word-count ratios. Group differences
are short minus other references. Percentile 95% bootstrap intervals use
10,000 independent within-group article resamples (8 and 82), seed 20260926.
Pooled estimates first average the six models within each reference article;
the article is also the resampling unit, keeping its six generations together.
The same resample indices are used for all metrics, models and conditions.
Correlations use scipy.stats.spearmanr with its default two-sided p value.
CSV values retain full floating-point precision; summary values use six decimals.

Outputs in results/robustness/reference_length/ (or --output-dir):
  article_table.csv, group_summary.csv, correlations.csv, summary.md,
  _provenance.json (input/script hashes, UTC time, environment and method).
The paragraph-structure key deepseek maps explicitly to the saved score key
deepseekchat; all output model keys follow the saved distance scores.

Run: python3 -B scripts/robustness/reference_length_check.py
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
OUTPUT = ROOT / "results/robustness/reference_length"
INPUTS = (
    "data/human_articles/sources.csv",
    "results/generation_evaluation/aggregates/paragraph_structure.csv",
    "results/distance_evaluation/scores/distance_scores_final.csv",
)
MODELS = ("deepseekchat", "gemini31", "gpt54", "opus47", "qwen3max", "sonnet46")
CONDITIONS = ("skeleton_only", "skeleton_plus_sip")
DIMENSIONS = ("D1_positioning", "D2_abstraction", "D3_temporal", "D4_framing")
METRICS = ("llm_D4", "D4_gap", "word_ratio")
SHORT_IDS = frozenset((
    "CLJ_010", "DAA_005", "EBF_007", "EBF_010", "ENV_001", "ENV_010",
    "SAT_003", "SAT_010",
))
PARAGRAPH_MODEL_ALIASES = {"deepseek": "deepseekchat"}
SEED = 20260926
N_RESAMPLES = 10000


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(relative_path, required, expected_rows):
    with (ROOT / relative_path).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        require(set(required) <= set(reader.fieldnames or ()),
                "Missing columns: " + relative_path)
        rows = list(reader)
    require(len(rows) == expected_rows, "Unexpected row count: " + relative_path)
    return rows


def word_count(value):
    count = int(value)
    require(count > 0, "Word counts must be positive integers")
    return count


def load_inputs():
    sources = read_csv(INPUTS[0], ("final_id", "word_count"), 90)
    human_words = {row["final_id"]: word_count(row["word_count"]) for row in sources}
    require(len(human_words) == 90, "Duplicate reference IDs")
    require({key for key, words in human_words.items() if words < 800} == SHORT_IDS,
            "Short-reference IDs differ from the specified eight articles")
    require(human_words.get("HEA_007") == 803, "HEA_007 must have 803 words")
    ids = sorted(human_words)
    expected = {(article, model, condition) for article in ids
                for model in MODELS for condition in CONDITIONS}
    paragraphs = read_csv(INPUTS[1],
                          ("article_id", "source_kind", "model", "condition", "word_count"),
                          1170)
    generated_words, paragraph_humans = {}, []
    for row in paragraphs:
        if row["source_kind"] == "human":
            paragraph_humans.append(row["article_id"])
            continue
        require(row["source_kind"] == "generation", "Unexpected paragraph source kind")
        model = PARAGRAPH_MODEL_ALIASES.get(row["model"], row["model"])
        key = (row["article_id"], model, row["condition"])
        require(key not in generated_words, "Duplicate generated word-count key: " + str(key))
        generated_words[key] = word_count(row["word_count"])
    require(len(paragraph_humans) == 90 and set(paragraph_humans) == set(ids),
            "Paragraph human IDs do not match sources.csv")
    require(set(generated_words) == expected, "Generated word-count coverage differs")
    scores = read_csv(INPUTS[2], ("event_id", "model", "condition", "source") + DIMENSIONS,
                      1170)
    human_scores, generated_scores = {}, {}
    for row in scores:
        values = np.array([float(row[dimension]) for dimension in DIMENSIONS])
        require(np.isfinite(values).all() and ((values >= 1) & (values <= 5)).all(),
                "Distance scores must be finite and within 1--5")
        if row["source"] == "human":
            require(row["model"] == "human" and row["condition"] == "na",
                    "Unexpected human model or condition")
            key = row["event_id"]
            require(key not in human_scores, "Duplicate human score ID: " + key)
            human_scores[key] = values
        else:
            require(row["source"] == "llm", "Unexpected distance source")
            key = (row["event_id"], row["model"], row["condition"])
            require(key not in generated_scores, "Duplicate generated score key: " + str(key))
            generated_scores[key] = values
    require(set(human_scores) == set(ids), "Human score IDs differ from sources.csv")
    require(set(generated_scores) == expected, "Generated score coverage differs")
    words = np.array([human_words[article] for article in ids], dtype=int)
    human = np.array([human_scores[article] for article in ids])
    arrays, articles = {}, []
    for model in MODELS:
        for condition in CONDITIONS:
            d4 = np.array([generated_scores[(article, model, condition)][3] for article in ids])
            counts = np.array([generated_words[(article, model, condition)] for article in ids])
            arrays[(model, condition)] = np.column_stack((d4, d4 - human[:, 3], counts / words))
    for i, article in enumerate(ids):
        row = {"final_id": article, "human_words": int(words[i]), "short": int(words[i] < 800)}
        row.update({"human_" + dimension: float(human[i, j])
                    for j, dimension in enumerate(DIMENSIONS)})
        for model in MODELS:
            for condition in CONDITIONS:
                prefix = model + "__" + condition + "__"
                values = arrays[(model, condition)][i]
                row.update({prefix + "generated_words": generated_words[(article, model, condition)],
                            prefix + "word_ratio": float(values[2]),
                            prefix + "D4": float(values[0]),
                            prefix + "D4_gap": float(values[1])})
        articles.append(row)
    return ids, words, human, arrays, articles


def summarize_groups(words, human, arrays):
    short = words < 800
    rng = np.random.RandomState(SEED)
    # Resample reference articles independently within each length group.
    short_indices = rng.randint(0, 8, size=(N_RESAMPLES, 8))
    other_indices = rng.randint(0, 82, size=(N_RESAMPLES, 82))
    groups = list(arrays.items())
    for condition in CONDITIONS:
        pooled = np.mean([arrays[(model, condition)] for model in MODELS], axis=0)
        groups.append((("all_models", condition), pooled))
    rows = []
    for (model, condition), values in groups:
        a, b = values[short], values[~short]
        distribution = a[short_indices].mean(axis=1) - b[other_indices].mean(axis=1)
        intervals = np.percentile(distribution, [2.5, 97.5], axis=0, method="linear")
        require(np.isfinite(distribution).all(), "Non-finite bootstrap result")
        row = {"model": model, "condition": condition, "n_short": len(a),
               "n_other": len(b), "models_per_article": 6 if model == "all_models" else 1,
               "human_D4_short_mean": float(human[short, 3].mean()),
               "human_D4_other_mean": float(human[~short, 3].mean())}
        for j, metric in enumerate(METRICS):
            short_mean, other_mean = float(a[:, j].mean()), float(b[:, j].mean())
            row.update({metric + "_short_mean": short_mean, metric + "_other_mean": other_mean,
                        metric + "_short_minus_other": short_mean - other_mean,
                        metric + "_ci_low": float(intervals[0, j]),
                        metric + "_ci_high": float(intervals[1, j])})
        rows.append(row)
    return rows


def correlations(words, human, arrays):
    rows = []

    def add(model, condition, outcome, predictor, y, x):
        rho, p_value = spearmanr(y, x)
        require(np.isfinite([rho, p_value]).all(), "Non-finite Spearman result")
        rows.append({"model": model, "condition": condition, "outcome": outcome,
                     "predictor": predictor, "n": len(x), "rho": float(rho), "p": float(p_value)})

    for (model, condition), values in arrays.items():
        add(model, condition, "llm_D4", "human_words", values[:, 0], words)
        add(model, condition, "llm_D4", "word_ratio", values[:, 0], values[:, 2])
        add(model, condition, "D4_gap", "human_words", values[:, 1], words)
    add("human", "na", "human_D4", "human_words", human[:, 3], words)
    return rows


def summary_text(groups, correlations_rows):
    human_short = groups[0]["human_D4_short_mean"]
    human_other = groups[0]["human_D4_other_mean"]
    lines = ["# Reference-article length and interpretive framing", "",
             "Short references have fewer than 800 words in sources.csv (8 short, 82 other), "
             "and their saved human D4 means are %.6f and %.6f, respectively. "
             "Generated word counts come from paragraph_structure.csv and all D1--D4 scores "
             "from distance_scores_final.csv; D4 gaps are generated minus paired human scores, "
             "word ratios are generated/human, and pooled rows average six models within each article. "
             "Differences are short minus other references, with 95%% percentile intervals from "
             "10,000 independent within-group article resamples (8 and 82; seed 20260926), "
             "keeping all six models together in pooled resamples; Spearman correlations and "
             "two-sided p values use scipy.stats.spearmanr on 90 articles."
             % (human_short, human_other), "",
             "| Model | Condition | D4 short / other | Difference [95% CI] | "
             "D4 gap short / other | Difference [95% CI] | Word ratio short / other | Difference [95% CI] |",
             "|---|---|---:|---:|---:|---:|---:|---:|"]
    for row in groups:
        cells = [row["model"], row["condition"]]
        for metric in METRICS:
            cells.extend(("%.6f / %.6f" % (row[metric + "_short_mean"], row[metric + "_other_mean"]),
                          "%+.6f [%+.6f, %+.6f]" % (row[metric + "_short_minus_other"],
                                                     row[metric + "_ci_low"], row[metric + "_ci_high"])))
        lines.append("| " + " | ".join(cells) + " |")
    lines.extend(("", "| Model | Condition | D4 vs human words: rho (p) | "
                  "D4 vs word ratio: rho (p) | D4 gap vs human words: rho (p) |",
                  "|---|---|---:|---:|---:|"))
    lookup = {(row["model"], row["condition"], row["outcome"], row["predictor"]): row
              for row in correlations_rows}
    for model in MODELS:
        for condition in CONDITIONS:
            cells = [model, condition]
            for outcome, predictor in (("llm_D4", "human_words"), ("llm_D4", "word_ratio"),
                                       ("D4_gap", "human_words")):
                row = lookup[(model, condition, outcome, predictor)]
                cells.append("%+.6f (%.6f)" % (row["rho"], row["p"]))
            lines.append("| " + " | ".join(cells) + " |")
    row = correlations_rows[-1]
    lines.append("| human | na | %+.6f (%.6f) | -- | -- |" % (row["rho"], row["p"]))
    pooled = [row for row in groups if row["model"] == "all_models"]
    so = next(row for row in pooled if row["condition"] == "skeleton_only")
    so_gap = so["D4_gap_short_minus_other"]
    so_low, so_high = so["D4_gap_ci_low"], so["D4_gap_ci_high"]
    words_rhos = [row["rho"] for row in correlations_rows
                  if row["outcome"] == "llm_D4" and row["predictor"] == "human_words"]
    lines.extend(("", "The pooled Skeleton-Only D4 gap differs by %+.6f [95%% CI %+.6f, %+.6f] "
                  "between short and other references, while within-model D4--reference-length "
                  "correlations range from %+.6f to %+.6f; this observational check does not "
                  "identify a causal effect of reference length."
                  % (so_gap, so_low, so_high, min(words_rhos), max(words_rhos)), ""))
    return "\n".join(lines)


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT,
                        help="Output directory; inputs remain the official repository files")
    args = parser.parse_args()
    started = datetime.now(timezone.utc)
    input_hashes = {path: sha256(ROOT / path) for path in INPUTS}
    script = Path(__file__).resolve()
    script_hash = sha256(script)
    ids, words, human, arrays, articles = load_inputs()
    groups = summarize_groups(words, human, arrays)
    correlation_rows = correlations(words, human, arrays)
    require((len(articles), len(groups), len(correlation_rows)) == (90, 14, 37),
            "Unexpected output row counts")
    summary = summary_text(groups, correlation_rows)
    require(input_hashes == {path: sha256(ROOT / path) for path in INPUTS},
            "An input changed while the check was running")
    require(script_hash == sha256(script), "The script changed while running")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.output_dir / "article_table.csv", articles)
    write_csv(args.output_dir / "group_summary.csv", groups)
    write_csv(args.output_dir / "correlations.csv", correlation_rows)
    (args.output_dir / "summary.md").write_text(summary, encoding="utf-8")
    provenance = {
        "inputs": [{"path": path, "sha256": value} for path, value in input_hashes.items()],
        "script": {"path": script.relative_to(ROOT).as_posix(), "sha256": script_hash},
        "started_at_utc": started.isoformat(),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "seed": SEED, "n_resamples": N_RESAMPLES, "confidence_level": 0.95,
        "method": "percentile bootstrap; linear 2.5th/97.5th percentiles; short minus other",
        "resampling": "independent within-group article resampling, fixed sizes 8 and 82; "
                      "shared indices across metrics/models/conditions; pooled six-model article means",
        "random_generator": "numpy.random.RandomState (MT19937)",
        "correlation": "scipy.stats.spearmanr, default two-sided p value; no rounding of inputs",
        "short_definition": "human word_count < 800", "short_ids": sorted(SHORT_IDS),
        "models": list(MODELS), "conditions": list(CONDITIONS),
        "paragraph_model_aliases": PARAGRAPH_MODEL_ALIASES,
        "reference_count": len(ids), "generated_article_count": len(ids) * 12,
        "environment": {"python": platform.python_version(), "numpy": np.__version__,
                        "scipy": scipy.__version__, "platform": platform.platform()},
    }
    (args.output_dir / "_provenance.json").write_text(
        json.dumps(provenance, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("Wrote 90 article rows, 14 group rows and 37 correlations; 10000 article resamples.")


if __name__ == "__main__":
    main()
