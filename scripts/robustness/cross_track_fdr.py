#!/usr/bin/env python3
"""Cross-track correlations per source, with and without correction for multiple
comparisons.

Read-only input (path relative to the repository root):
  results/cross_track_correlation.csv: Spearman correlations between emotion-dynamics
    metrics and reader-distance dimensions over the 90 articles of each source.

For the human corpus and for each LLM under Skeleton-Only, the script takes the 28
correlations between the seven emotion-dynamics metrics (three peak positions, three
variabilities, dominant-emotion entropy) and the four distance dimensions, 196 in all,
with their saved p values. For each source it reports
  - the number of correlations with p < 0.05;
  - the number with q < 0.05 after Benjamini-Hochberg correction over the 28
    correlations of that source;
  - the number with q < 0.05 after Benjamini-Hochberg correction over all 196;
  - the largest and the mean absolute correlation.
Every correlation is listed with both q values. The uncorrected counts are checked
against the counts reported with the full correlation table.
CSV values retain full floating-point precision; summary values are rounded.

Outputs in results/robustness/cross_track_fdr/ (or --output-dir):
  counts_by_source.csv, correlations.csv, summary.md, _provenance.json.
Output source keys: human, gpt54, opus47, sonnet46, gemini31, deepseek, qwen3max.

Run: python3 -B scripts/robustness/cross_track_fdr.py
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
from scipy.stats import false_discovery_control


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "results/robustness/cross_track_fdr"
CORRELATIONS = "results/cross_track_correlation.csv"
SOURCES = {"human": "human", "gpt54": "gpt54", "opus47": "opus47", "sonnet46": "sonnet46",
           "gemini31pro": "gemini31", "deepseek_v3_2": "deepseek", "qwen3_max": "qwen3max"}
CONDITIONS = {"human": "original"}
METRICS = ("peak_position_V", "peak_position_A", "peak_position_D", "variability_V", "variability_A",
           "variability_D", "emotional_entropy")
DIMENSIONS = ("D1_positioning", "D2_abstraction", "D3_temporal", "D4_framing")
REPORTED_UNCORRECTED = {"human": 3, "gpt54": 8, "opus47": 7, "sonnet46": 7, "gemini31": 4,
                        "deepseek": 4, "qwen3max": 8}
ALPHA = 0.05


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load():
    with (ROOT / CORRELATIONS).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"source", "condition", "emotion_metric", "distance_dimension", "n", "spearman_r", "spearman_p"}
        require(required <= set(reader.fieldnames or ()), "Missing columns: " + CORRELATIONS)
        saved = list(reader)
    rows = []
    for source, key in SOURCES.items():
        condition = CONDITIONS.get(source, "skeleton_only")
        for metric in METRICS:
            for dimension in DIMENSIONS:
                match = [r for r in saved if (r["source"], r["condition"], r["emotion_metric"],
                                              r["distance_dimension"]) == (source, condition, metric, dimension)]
                require(len(match) == 1 and int(match[0]["n"]) == 90, "Missing or duplicated correlation: %s %s %s"
                        % (source, metric, dimension))
                rows.append({"source": key, "emotion_metric": metric, "distance_dimension": dimension,
                             "rho": float(match[0]["spearman_r"]), "p": float(match[0]["spearman_p"])})
    require(len(rows) == 196, "Expected 196 correlations")
    return rows


def summary_text(counts, rows):
    label = {"human": "Human", "gpt54": "GPT-5.4", "opus47": "Opus 4.7", "sonnet46": "Sonnet 4.6",
             "gemini31": "Gemini 3.1 Pro", "deepseek": "DeepSeek-V3.2", "qwen3max": "Qwen3-Max"}
    lines = ["# Cross-track correlations per source", "",
             "Spearman correlations between the seven emotion-dynamics metrics and the four distance dimensions "
             "over the 90 articles of a source (Skeleton-Only for the LLMs), 28 per source.", "",
             "| Source | p < 0.05 | q < 0.05 within the source | q < 0.05 over all 196 | Largest abs. rho | "
             "Mean abs. rho |", "|---|---:|---:|---:|---:|---:|"]
    for row in counts:
        lines.append("| %s | %d | %d | %d | %.2f | %.2f |" % (
            label[row["source"]], row["n_p_below_0.05"], row["n_q_within_source_below_0.05"],
            row["n_q_all_sources_below_0.05"], row["max_abs_rho"], row["mean_abs_rho"]))
    lines.extend(("", "## Correlations with q < 0.05 within the source", "",
                  "| Source | Emotion-dynamics metric | Distance dimension | rho | p | q within the source | "
                  "q over all 196 |", "|---|---|---|---:|---:|---:|---:|"))
    for row in rows:
        if row["q_within_source"] < ALPHA:
            lines.append("| %s | %s | %s | %.2f | %.2g | %.2g | %.2g |" % (
                label[row["source"]], row["emotion_metric"], row["distance_dimension"], row["rho"], row["p"],
                row["q_within_source"], row["q_all_sources"]))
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
    input_hash = sha256(ROOT / CORRELATIONS)

    rows = load()
    overall = false_discovery_control(np.array([row["p"] for row in rows]), method="bh")
    for row, q in zip(rows, overall):
        row["q_all_sources"] = float(q)
    counts = []
    for source in SOURCES.values():
        block = [row for row in rows if row["source"] == source]
        within = false_discovery_control(np.array([row["p"] for row in block]), method="bh")
        for row, q in zip(block, within):
            row["q_within_source"] = float(q)
        magnitudes = np.abs([row["rho"] for row in block])
        counts.append({"source": source, "n_correlations": len(block),
                       "n_p_below_0.05": sum(row["p"] < ALPHA for row in block),
                       "n_q_within_source_below_0.05": sum(row["q_within_source"] < ALPHA for row in block),
                       "n_q_all_sources_below_0.05": sum(row["q_all_sources"] < ALPHA for row in block),
                       "max_abs_rho": float(magnitudes.max()), "mean_abs_rho": float(magnitudes.mean())})
    require({row["source"]: row["n_p_below_0.05"] for row in counts} == REPORTED_UNCORRECTED,
            "Uncorrected counts differ from the reported counts")
    ordered = [{key: row[key] for key in ("source", "emotion_metric", "distance_dimension", "rho", "p",
                                          "q_within_source", "q_all_sources")} for row in rows]
    summary = summary_text(counts, ordered)
    require(input_hash == sha256(ROOT / CORRELATIONS), "The input changed while the analysis was running")
    require(script_hash == sha256(script), "The script changed while running")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.output_dir / "counts_by_source.csv", counts)
    write_csv(args.output_dir / "correlations.csv", ordered)
    (args.output_dir / "summary.md").write_text(summary, encoding="utf-8")
    provenance = {
        "inputs": [{"path": CORRELATIONS, "sha256": input_hash}],
        "script": {"path": script.relative_to(ROOT).as_posix(), "sha256": script_hash},
        "started_at_utc": started.isoformat(),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "human corpus and each LLM under Skeleton-Only; seven emotion-dynamics metrics by four "
                 "distance dimensions; saved Spearman correlations and p values",
        "correction": "scipy.stats.false_discovery_control(method='bh') over the 28 correlations of a source, "
                      "and over all 196",
        "verification": {"uncorrected_counts_equal_reported": True,
                         "reported_uncorrected_counts": REPORTED_UNCORRECTED},
        "environment": {"python": platform.python_version(), "numpy": np.__version__,
                        "scipy": scipy.__version__, "platform": platform.platform()},
    }
    (args.output_dir / "_provenance.json").write_text(
        json.dumps(provenance, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("Wrote 7 source rows and 196 correlations.")


if __name__ == "__main__":
    main()
