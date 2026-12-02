#!/usr/bin/env python3
"""Human-LLM differences within each outlet, with the reference article as the unit.

Read-only inputs (paths relative to the repository root):
  data/human_articles/sources.csv: outlet of each of the 90 reference articles;
  results/emotion_dynamics/cross_method/article_metrics/K8_full_corpus/ and
    K8_human_corpus/emotion_dynamics_article_level_K8.csv: variability and peak
    position of valence, arousal and dominance per article;
  results/emotion_dynamics/llm_judge/by_source_headline_K8.csv: dominant-emotion
    entropy per article;
  results/distance_evaluation/scores/distance_scores_final.csv: three-rater means of
    the four distance dimensions per article;
  results/robustness/by_outlet/by_outlet_means.csv: saved outlet means of the human
    articles, used only to verify the values read here.

The reference articles come from four outlets. For each of the three outlets with
more than twenty articles (AP, BBC, The Guardian), each of the eleven metrics and
each LLM, the script compares the Skeleton-Only articles written from that outlet's
reference articles with those reference articles themselves: mean of the LLM
articles, mean of the reference articles, mean per-reference difference with a 95%
percentile bootstrap interval (10,000 resamples of the outlet's reference articles,
seed 20261128, one set of resample indices per outlet), d_z and the paired t test.
Benjamini-Hochberg correction is applied over the six LLMs within an outlet and
metric. The LLM's mean over all 90 reference articles is given alongside, so that an
outlet's human mean can be read against the LLM articles written from the same
events and against the LLM's corpus mean.
CSV values retain full floating-point precision; summary values are rounded.

Outputs in results/robustness/paired_by_outlet/ (or --output-dir):
  outlet_checks.csv, summary.md, _provenance.json.
Output model keys: gpt54, opus47, sonnet46, gemini31, deepseek, qwen3max.

Run: python3 -B scripts/robustness/paired_by_outlet.py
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
from scipy.stats import false_discovery_control, ttest_rel


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "results/robustness/paired_by_outlet"
SOURCES = "data/human_articles/sources.csv"
ARC_LLM = "results/emotion_dynamics/cross_method/article_metrics/K8_full_corpus/emotion_dynamics_article_level_K8.csv"
ARC_HUMAN = "results/emotion_dynamics/cross_method/article_metrics/K8_human_corpus/emotion_dynamics_article_level_K8.csv"
HEADLINE = "results/emotion_dynamics/llm_judge/by_source_headline_K8.csv"
DISTANCE = "results/distance_evaluation/scores/distance_scores_final.csv"
SAVED = "results/robustness/by_outlet/by_outlet_means.csv"
INPUTS = (SOURCES, ARC_LLM, ARC_HUMAN, HEADLINE, DISTANCE, SAVED)
MODELS = ("gpt54", "opus47", "sonnet46", "gemini31", "deepseek", "qwen3max")
ARC_KEYS = {"gpt54": "gpt54", "opus47": "opus47", "sonnet46": "sonnet46",
            "gemini31pro": "gemini31", "deepseek_v3_2": "deepseek", "qwen3_max": "qwen3max"}
DISTANCE_KEYS = {"gpt54": "gpt54", "opus47": "opus47", "sonnet46": "sonnet46", "gemini31": "gemini31",
                 "deepseekchat": "deepseek", "qwen3max": "qwen3max", "human": "human"}
OUTLETS = ("AP", "BBC", "The Guardian")
OUTLET_SIZES = {"AP": 37, "BBC": 26, "The Guardian": 22, "Reuters": 5}
ARC_METRICS = ("peak_position_V", "peak_position_A", "peak_position_D",
               "variability_V", "variability_A", "variability_D")
DIMENSIONS = ("D1_positioning", "D2_abstraction", "D3_temporal", "D4_framing")
METRICS = ("emotional_entropy",) + ARC_METRICS + DIMENSIONS
CONDITION = "skeleton_only"
SEED = 20261128
N_RESAMPLES = 10000
ALPHA = 0.05


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(relative_path, required, expected_rows):
    with (ROOT / relative_path).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        require(set(required) <= set(reader.fieldnames or ()), "Missing columns: " + relative_path)
        rows = list(reader)
    require(len(rows) == expected_rows, "Unexpected row count: " + relative_path)
    return rows


def load():
    """Return outlet of each reference and values[source][metric] as arrays over references."""
    outlet = {row["final_id"]: row["outlet"] for row in read_csv(SOURCES, ("final_id", "outlet"), 90)}
    ids = sorted(outlet)
    require(len(ids) == 90, "Expected 90 reference articles")
    sizes = {name: sum(o == name for o in outlet.values()) for name in OUTLET_SIZES}
    require(sizes == OUTLET_SIZES and sum(sizes.values()) == 90, "Unexpected outlet sizes")
    index = {article: i for i, article in enumerate(ids)}
    values = {source: {m: np.full(90, np.nan) for m in METRICS} for source in ("human",) + MODELS}

    for row in read_csv(ARC_HUMAN, ("article_id", "source") + ARC_METRICS, 90):
        for metric in ARC_METRICS:
            values["human"][metric][index[row["article_id"]]] = float(row[metric])
    for row in read_csv(ARC_LLM, ("article_id", "source", "condition") + ARC_METRICS, 1080):
        if row["condition"] == CONDITION:
            for metric in ARC_METRICS:
                values[ARC_KEYS[row["source"]]][metric][index[row["article_id"]]] = float(row[metric])
    for row in read_csv(HEADLINE, ("article_uid", "source", "condition", "emotional_entropy"), 1170):
        if row["source"] == "human" or row["condition"] == CONDITION:
            values[row["source"]]["emotional_entropy"][index[row["article_uid"].split("__")[-1]]] = float(
                row["emotional_entropy"])
    for row in read_csv(DISTANCE, ("event_id", "model", "condition") + DIMENSIONS, 1170):
        source = DISTANCE_KEYS[row["model"]]
        if source == "human" or row["condition"] == CONDITION:
            for dimension in DIMENSIONS:
                values[source][dimension][index[row["event_id"]]] = float(row[dimension])
    require(all(np.isfinite(a).all() for block in values.values() for a in block.values()),
            "Missing or non-finite article values")
    return ids, outlet, values


def verify_against_saved(ids, outlet, values):
    """Outlet means of the human articles must equal the saved outlet means."""
    worst, checked = 0.0, 0
    for row in read_csv(SAVED, ("group", "n", "metric", "mean"), 44):
        if row["group"] in OUTLETS and row["metric"] in METRICS:
            members = np.array([outlet[a] == row["group"] for a in ids])
            require(int(row["n"]) == int(members.sum()), "Outlet size differs from " + SAVED)
            worst = max(worst, abs(float(values["human"][row["metric"]][members].mean()) - float(row["mean"])))
            checked += 1
    require(checked == len(OUTLETS) * len(METRICS), "Saved outlet means do not cover every outlet and metric")
    require(worst < 1e-9, "Outlet means of the human articles differ from " + SAVED)
    return worst, checked


def summary_text(rows):
    label = {"gpt54": "GPT-5.4", "opus47": "Opus 4.7", "sonnet46": "Sonnet 4.6",
             "gemini31": "Gemini 3.1 Pro", "deepseek": "DeepSeek-V3.2", "qwen3max": "Qwen3-Max"}
    lines = ["# Human-LLM differences within each outlet", "",
             "Skeleton-Only. Cells give the mean of the LLM articles written from the outlet's reference "
             "articles, with the mean per-reference difference from those reference articles in parentheses; "
             "* marks q < 0.05 over the six LLMs of an outlet and metric. Definitions are in the script "
             "docstring.", ""]
    for metric in METRICS:
        lines.extend(("## %s" % metric, "",
                      "| Outlet | References | Human | " + " | ".join(label[m] for m in MODELS) + " | Significant |",
                      "|---|---:|---:|" + "---:|" * 7))
        for name in OUTLETS:
            block = [r for r in rows if r["outlet"] == name and r["metric"] == metric]
            cells = ["%.3f (%+.3f%s)" % (r["mean_llm"], r["mean_diff"],
                                         "*" if r["q_t"] != "" and r["q_t"] < ALPHA else "") for r in block]
            lines.append("| %s | %d | %.3f | %s | %d / 6 |" % (
                name, block[0]["n_pairs"], block[0]["mean_human"], " | ".join(cells),
                sum(r["q_t"] != "" and r["q_t"] < ALPHA for r in block)))
        corpus = [r for r in rows if r["outlet"] == OUTLETS[0] and r["metric"] == metric]
        lines.append("| All 90 references | 90 | %.3f | %s | |" % (
            corpus[0]["mean_human_all_references"],
            " | ".join("%.3f" % r["mean_llm_all_references"] for r in corpus)))
        lines.append("")
    return "\n".join(lines)


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    args = parser.parse_args()
    started = datetime.now(timezone.utc)
    script = Path(__file__).resolve()
    script_hash = sha256(script)
    input_hashes = {path: sha256(ROOT / path) for path in INPUTS}

    ids, outlet, values = load()
    saved_gap, saved_checked = verify_against_saved(ids, outlet, values)
    rng = np.random.RandomState(SEED)
    rows = []
    for name in OUTLETS:
        members = np.array([outlet[a] == name for a in ids])
        n = int(members.sum())
        indices = rng.randint(0, n, size=(N_RESAMPLES, n))
        for metric in METRICS:
            human = values["human"][metric][members]
            block = []
            for model in MODELS:
                llm = values[model][metric][members]
                d = llm - human
                low, high = np.percentile(d[indices].mean(axis=1), [2.5, 97.5], method="linear")
                row = {"outlet": name, "metric": metric, "model": model, "n_pairs": n,
                       "mean_llm": float(llm.mean()), "mean_human": float(human.mean()),
                       "mean_diff": float(d.mean()), "ci_low": float(low), "ci_high": float(high),
                       "mean_llm_all_references": float(values[model][metric].mean()),
                       "mean_human_all_references": float(values["human"][metric].mean())}
                sd = d.std(ddof=1)
                if sd == 0:
                    row.update({"dz": "", "t": "", "p_t": ""})
                else:
                    test = ttest_rel(llm, human)
                    row.update({"dz": float(d.mean() / sd), "t": float(test.statistic), "p_t": float(test.pvalue)})
                block.append(row)
            valid = [row for row in block if row["p_t"] != ""]
            for row in block:
                row["q_t"] = ""
            if valid:
                adjusted = false_discovery_control(np.array([row["p_t"] for row in valid], float), method="bh")
                for row, q in zip(valid, adjusted):
                    row["q_t"] = float(q)
            rows.extend(block)

    require(len(rows) == len(OUTLETS) * len(METRICS) * len(MODELS), "Unexpected output row count")
    summary = summary_text(rows)
    require(input_hashes == {path: sha256(ROOT / path) for path in INPUTS},
            "An input changed while the analysis was running")
    require(script_hash == sha256(script), "The script changed while running")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.output_dir / "outlet_checks.csv", rows)
    (args.output_dir / "summary.md").write_text(summary, encoding="utf-8")
    provenance = {
        "inputs": [{"path": path, "sha256": value} for path, value in input_hashes.items()],
        "script": {"path": script.relative_to(ROOT).as_posix(), "sha256": script_hash},
        "started_at_utc": started.isoformat(),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "verification": {"max_abs_difference_outlet_human_means_vs_saved": saved_gap,
                         "outlet_metric_means_checked": saved_checked},
        "outlets": {name: OUTLET_SIZES[name] for name in OUTLETS},
        "outlet_not_tested": {"Reuters": OUTLET_SIZES["Reuters"]},
        "condition": CONDITION, "metrics": list(METRICS),
        "tests": "scipy.stats.ttest_rel on the outlet's reference articles; "
                 "scipy.stats.false_discovery_control(method='bh') over the six LLMs of an outlet and metric",
        "bootstrap": "percentile 95% interval of the mean difference; the outlet's reference articles "
                     "resampled with replacement; one index matrix per outlet, drawn in the order AP, BBC, "
                     "The Guardian from one generator",
        "seed": SEED, "n_resamples": N_RESAMPLES,
        "random_generator": "numpy.random.RandomState (MT19937)",
        "models": list(MODELS), "reference_count": len(ids),
        "environment": {"python": platform.python_version(), "numpy": np.__version__,
                        "scipy": scipy.__version__, "platform": platform.platform()},
    }
    (args.output_dir / "_provenance.json").write_text(
        json.dumps(provenance, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("Wrote %d outlet checks; 10000 resamples per outlet." % len(rows))


if __name__ == "__main__":
    main()
