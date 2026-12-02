#!/usr/bin/env python3
"""Compute per-classifier BERT dominant-emotion entropy from saved K=8 scores.

Read-only inputs:
  results/emotion_dynamics/bert_inference/K8_full_corpus/
    emotion_dynamics_segment_level_K8.csv (1,080 generated articles);
  results/emotion_dynamics/bert_inference/K8_human_corpus/
    emotion_dynamics_segment_level_K8.csv (90 human articles);
  results/emotion_dynamics/llm_judge/cross_method_by_source.csv (reference).

Directly reuse load_bert_segments, DEMSZKY_MAP, EKMAN7_DIMS,
apply_demszky_mapping and shannon_entropy_argmax from the main-study
scripts/emotion_dynamics/llm_judge/cross_method_robustness.py module.
For each classifier, sum the 28 saved probabilities within the seven mapped
categories. Compute base-2 Shannon entropy of the eight segment argmax labels
per article, then average article entropies within source x condition.
The combined vector is the mean of the two seven-dimensional vectors before
argmax and entropy, using the main-study apply_demszky_mapping function.

Outputs (full-precision CSV and three-decimal report) in the new directory
results/robustness/bert_per_classifier/ or --output-dir:
  per_classifier_entropy_by_source.csv; report.md.
Stop before writing if coverage, finiteness, the <1e-6 reference comparison,
or the six-model Skeleton-Only direction check fails. Existing outputs are
never overwritten. This script uses saved probabilities only, with no model
inference, API calls, or credential access.

Run: python3 -B scripts/robustness/bert_per_classifier.py
"""

import argparse
import hashlib
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd

from scripts.emotion_dynamics.llm_judge import cross_method_robustness as original
from scripts.emotion_dynamics.llm_judge.cross_method_robustness import (
    BERT_FULL, BERT_HUMAN, CELL_ORDER, DEMSZKY_MAP, EKMAN7_DIMS, EXPECTED_N,
    apply_demszky_mapping, load_bert_segments, shannon_entropy_argmax,
)

REFERENCE = ROOT / "results/emotion_dynamics/llm_judge/cross_method_by_source.csv"
OUTPUT = ROOT / "results/robustness/bert_per_classifier"
ENTROPY_COLUMNS = ("entropy_roberta", "entropy_deberta", "entropy_bert_mean")
CSV_COLUMNS = ["source", "condition", "n_articles", *ENTROPY_COLUMNS,
               "entropy_bert_mean_reference", "abs_diff"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def calculate():
    segments = load_bert_segments()
    require(len(segments) == EXPECTED_N == 9360, "Expected 9,360 K=8 segments")
    require(segments.segment_uid.is_unique, "Duplicate segment identity")
    require((segments.K == 8).all(), "Expected K=8 throughout")
    keys = ["source", "condition", "article_id", "segment_idx"]
    require(not segments[keys].isna().any().any(), "Missing article or segment identity")
    require(set(zip(segments.source, segments.condition)) == set(CELL_ORDER),
            "Unexpected source/condition coverage")
    ids = set(segments.loc[segments.source == "human", "article_id"])
    require(len(ids) == 90, "Expected 90 human reference IDs")
    for cell, frame in segments.groupby(["source", "condition"], sort=False):
        require(len(frame) == 720 and set(frame.article_id) == ids,
                "Article coverage differs: " + str(cell))
    sizes = segments.groupby(["source", "condition", "article_id"]).size()
    require(len(sizes) == 1170 and (sizes == 8).all(), "Expected 1,170 articles with eight segments each")

    labels = [label for dim in EKMAN7_DIMS for label in DEMSZKY_MAP[dim]]
    require(len(labels) == len(set(labels)) == 28, "The imported mapping must partition 28 categories")
    mapped = {}
    for classifier in ("roberta", "deberta"):
        columns = [f"{classifier}_{label}" for label in labels]
        require(set(columns) <= set(segments.columns), "Missing classifier probabilities: " + classifier)
        values = segments[columns].to_numpy()
        require(np.isfinite(values).all() and ((values >= 0) & (values <= 1)).all(),
                "Classifier probabilities must be finite and within [0,1]: " + classifier)
        mapped[classifier] = pd.DataFrame({
            dim: segments[[f"{classifier}_{label}" for label in DEMSZKY_MAP[dim]]].sum(axis=1)
            for dim in EKMAN7_DIMS
        }, index=segments.index)
    mapped["bert_mean"] = apply_demszky_mapping(segments)[[f"bert_{dim}" for dim in EKMAN7_DIMS]]
    require(np.array_equal(mapped["bert_mean"].to_numpy(),
                           (mapped["roberta"].to_numpy() + mapped["deberta"].to_numpy()) / 2.0),
            "Combined vectors differ from the main-study mapping")

    articles = []
    for (source, condition, article_id), frame in segments.groupby(
            ["source", "condition", "article_id"], sort=True):
        frame = frame.sort_values("segment_idx")
        require(frame.segment_idx.tolist() == list(range(1, 9)),
                "Segment indices differ: " + str((source, condition, article_id)))
        row = {"source": source, "condition": condition, "article_id": article_id}
        for classifier, vectors in mapped.items():
            row["entropy_" + classifier] = shannon_entropy_argmax(vectors.loc[frame.index].to_numpy(), 7)
        articles.append(row)
    article_frame = pd.DataFrame(articles)
    require(np.isfinite(article_frame[list(ENTROPY_COLUMNS)].to_numpy()).all(), "Nonfinite article entropy")
    groups = article_frame.groupby(["source", "condition"], sort=False)
    result = groups.size().rename("n_articles").to_frame().join(groups[list(ENTROPY_COLUMNS)].mean())
    result = result.loc[CELL_ORDER].reset_index()

    reference = pd.read_csv(REFERENCE)
    require({"source", "condition", "n_articles", "bert_entropy"} <= set(reference.columns),
            "Missing reference columns")
    require(len(reference) == 13 and not reference.duplicated(["source", "condition"]).any() and
            set(zip(reference.source, reference.condition)) == set(CELL_ORDER), "Reference coverage differs")
    reference = reference.set_index(["source", "condition"]).loc[CELL_ORDER].reset_index()
    require((reference.n_articles == 90).all() and (result.n_articles == 90).all(), "Expected 90 articles per cell")
    require(np.isfinite(reference.bert_entropy).all(), "Nonfinite reference entropy")
    result["entropy_bert_mean_reference"] = reference.bert_entropy.to_numpy()
    result["abs_diff"] = (result.entropy_bert_mean - result.entropy_bert_mean_reference).abs()
    require((result.abs_diff < 1e-6).all(), "BERT mean/reference absolute difference must be <1e-6")
    human = result[result.source == "human"].iloc[0]
    so = result[result.condition == "skeleton_only"]
    require(len(so) == 6, "Expected six generated Skeleton-Only sources")
    for classifier in ("roberta", "deberta"):
        column = "entropy_" + classifier
        require((so[column] < human[column]).all(),
                "Direction check failed: not all six SO sources are below human for " + classifier)
    return result[CSV_COLUMNS]


def render_report(result, inputs, source_hash, script_hash, revision, started, finished, elapsed):
    selected = result[(result.source == "human") | (result.condition == "skeleton_only")]
    lines = ["# Per-classifier BERT dominant-emotion entropy", "",
             "The saved K=8 probabilities cover 1,080 generated articles and 90 human articles "
             "(9,360 segments; 90 articles in each of 13 source × condition cells). "
             "Demszky 28→7 sums, segment argmax, and base-2 Shannon entropy follow the imported "
             "main-study functions. Each cell is the mean of its article entropies; the BERT mean "
             "averages the two classifiers' seven-dimensional vectors before argmax and entropy.", "",
             "## Human and Skeleton-Only results", "",
             "| source | condition | n_articles | RoBERTa | DeBERTa | BERT mean |",
             "| --- | --- | ---: | ---: | ---: | ---: |"]
    for row in selected.itertuples(index=False):
        lines.append(f"| {row.source} | {row.condition} | {row.n_articles} | "
                     f"{row.entropy_roberta:.3f} | {row.entropy_deberta:.3f} | {row.entropy_bert_mean:.3f} |")
    lines += ["", "RoBERTa: all six Skeleton-Only model means are below the human mean (6/6). "
              "DeBERTa: all six Skeleton-Only model means are below the human mean (6/6).", "",
              f"All 13 BERT mean values match the six-decimal reference within 1e-6 "
              f"(maximum absolute difference: {result.abs_diff.max():.17g}). "
              "The CSV retains full floating-point precision.", "",
              "## Sources and execution", "", "| Input file | SHA-256 |", "| --- | --- |"]
    for path, fingerprint in inputs.items():
        lines.append(f"| `{path.relative_to(ROOT)}` | `{fingerprint}` |")
    lines += ["", f"Shared source: `{Path(original.__file__).relative_to(ROOT)}`; SHA-256 `{source_hash}`.", "",
              "Direct imports: `load_bert_segments`, `DEMSZKY_MAP`, `EKMAN7_DIMS`, "
              "`apply_demszky_mapping`, `shannon_entropy_argmax` (with original input paths and cell order).", "",
              f"Script: `{Path(__file__).relative_to(ROOT)}`; SHA-256 `{script_hash}`.", "",
              f"Input repository commit (HEAD at execution): `{revision}`.", "",
              f"Run start (UTC): `{started}`; finish (UTC): `{finished}`; elapsed: {elapsed:.3f} seconds.", "",
              f"Environment: Python {platform.python_version()}, NumPy {np.__version__}, pandas {pd.__version__}.", ""]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT, help="New output directory; must not exist")
    args = parser.parse_args(argv)
    destination = args.output_dir.resolve()
    require(not destination.exists(), "Refusing to overwrite an existing output directory: " + str(destination))
    started = datetime.now(timezone.utc).isoformat()
    start = perf_counter()
    inputs = {path: sha256(path) for path in (BERT_FULL, BERT_HUMAN, REFERENCE)}
    source_path, script_path = Path(original.__file__), Path(__file__).resolve()
    source_hash, script_hash = sha256(source_path), sha256(script_path)
    revision = subprocess.check_output(["git", "--no-optional-locks", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    result = calculate()
    for path, fingerprint in {**inputs, source_path: source_hash, script_path: script_hash}.items():
        require(sha256(path) == fingerprint, "Source changed during calculation: " + str(path))
    finished = datetime.now(timezone.utc).isoformat()
    report = render_report(result, inputs, source_hash, script_hash, revision, started, finished, perf_counter() - start)
    csv_data = result.to_csv(index=False, lineterminator="\n")
    destination.mkdir(parents=True, exist_ok=False)
    for name, data in (("per_classifier_entropy_by_source.csv", csv_data), ("report.md", report)):
        with (destination / name).open("x", encoding="utf-8", newline="") as stream:
            stream.write(data)
    print(f"Wrote 13 cells from 1,170 articles; maximum reference difference {result.abs_diff.max():.17g}; "
          "RoBERTa and DeBERTa SO direction checks both pass (6/6).")


if __name__ == "__main__":
    main()
