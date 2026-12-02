#!/usr/bin/env python3
"""Verbatim overlap between Skeleton-Only articles and their reference articles, by
publication year of the reference.

Read-only inputs (paths relative to the repository root):
  data/human_articles/sources.csv: publication date of each of the 90 references;
  data/human_articles/texts/{id}.txt: the reference articles;
  data/extractions/event_skeletons/{id}.json: the Event Skeletons;
  scripts/generation/run_generation.py: render_skeleton, loaded from the source so that
    the Skeleton is rendered as in the generation prompt;
  data/generations/skeleton_only/{model}/{id}.txt: the 540 Skeleton-Only articles.

A Skeleton-Only article is written from the facts of the event, and the Skeleton
carries almost none of the reference article's wording. Wording that a generated
article shares with its reference and that is not in the rendered Skeleton therefore
did not come from the input. Words are lower-cased alphanumeric tokens. For n = 5 and
n = 8 the script takes the word n-grams of a generated article that also occur in its
reference, and among them those that do not occur in the rendered Skeleton, and
reports for every article
  - the share of its words that lie inside a shared n-gram;
  - the share that lie inside a shared n-gram absent from the Skeleton;
  - the longest run of consecutive words covered by shared n-grams absent from the
    Skeleton.
References are grouped by publication year, before 2025 and 2025 or later. The three
quantities are summarized by model and group and by reference, and the longest runs of
each group at n = 8 are listed with their text.
CSV values retain full floating-point precision; summary values are rounded.

Outputs in results/robustness/reference_overlap/ (or --output-dir):
  article_level.csv, by_model.csv, by_reference.csv, longest_runs.csv, summary.md,
  _provenance.json.
Output model keys: gpt54, opus47, sonnet46, gemini31, deepseek, qwen3max.

Run: python3 -B scripts/robustness/reference_overlap.py
"""

import argparse
import ast
import csv
import hashlib
import json
import platform
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "results/robustness/reference_overlap"
SOURCES = "data/human_articles/sources.csv"
REFERENCES = "data/human_articles/texts"
SKELETONS = "data/extractions/event_skeletons"
GENERATIONS = "data/generations/skeleton_only"
RENDERER = "scripts/generation/run_generation.py"
MODELS = ("gpt54", "opus47", "sonnet46", "gemini31", "deepseek", "qwen3max")
GROUPS = ("before_2025", "2025_or_later")
SIZES = (5, 8)
LISTED_SIZE = 8
LISTED_RUNS = 10
WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
YEAR = re.compile(r"\b(?:19|20)\d{2}\b")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_hash(relative_path, pattern):
    """One digest over the relative names and contents of the files under a directory."""
    digest = hashlib.sha256()
    base = ROOT / relative_path
    files = sorted(base.glob(pattern))
    for path in files:
        digest.update((path.relative_to(base).as_posix() + ":" + sha256(path) + "\n").encode("utf-8"))
    return {"path": relative_path, "files": len(files), "sha256": digest.hexdigest()}


def hash_inputs():
    return {"files": {path: sha256(ROOT / path) for path in (SOURCES, RENDERER)},
            "directories": [tree_hash(REFERENCES, "*.txt"), tree_hash(SKELETONS, "*.json"),
                            tree_hash(GENERATIONS, "*/*.txt")]}


def load_renderer():
    """Load render_skeleton from the generation script's source."""
    path = ROOT / RENDERER
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "render_skeleton"]
    require(len(nodes) == 1, "render_skeleton not found in " + RENDERER)
    namespace = {"Any": Any, "Dict": Dict, "List": List}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), namespace)
    return namespace["render_skeleton"]


def words(text):
    return WORD.findall(text.lower().replace("’", "'"))


def ngrams(tokens, n):
    return {tuple(tokens[i:i + n]) for i in range(len(tokens) - n + 1)}


def load_references():
    """Return per reference: publication year, reference words and rendered-Skeleton words."""
    render_skeleton = load_renderer()
    with (ROOT / SOURCES).open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    require(len(rows) == 90 and {"final_id", "publication_date"} <= set(rows[0]), "Unexpected " + SOURCES)
    references = {}
    for row in rows:
        article = row["final_id"]
        match = YEAR.search(row["publication_date"])
        require(match is not None, "No publication year for " + article)
        skeleton = json.loads((ROOT / SKELETONS / (article + ".json")).read_text(encoding="utf-8"))
        references[article] = {
            "year": int(match.group(0)),
            "reference": words((ROOT / REFERENCES / (article + ".txt")).read_text(encoding="utf-8")),
            "skeleton": words(render_skeleton(skeleton))}
    require(len(references) == 90, "Duplicate reference ids in " + SOURCES)
    require(sum(r["year"] < 2025 for r in references.values()) == 7, "Expected seven references before 2025")
    return references


def overlap(article_words, reference_grams, skeleton_grams, n):
    """Shares of words inside shared n-grams, and the longest run absent from the Skeleton."""
    shared, outside = set(), set()
    for i in range(len(article_words) - n + 1):
        gram = tuple(article_words[i:i + n])
        if gram in reference_grams:
            shared.update(range(i, i + n))
            if gram not in skeleton_grams:
                outside.update(range(i, i + n))
    longest, start, run_start, previous = 0, None, None, None
    for i in sorted(outside):
        if previous is None or i != previous + 1:
            run_start = i
        if i - run_start + 1 > longest:
            longest, start = i - run_start + 1, run_start
        previous = i
    text = " ".join(article_words[start:start + longest]) if longest else ""
    total = len(article_words)
    return len(shared) / total, len(outside) / total, longest, text


def summarize(rows, n):
    shared = np.array([row["share_shared_%d" % n] for row in rows])
    outside = np.array([row["share_shared_not_in_skeleton_%d" % n] for row in rows])
    runs = np.array([row["longest_run_%d" % n] for row in rows])
    return {"n_articles": len(rows), "n": n,
            "share_shared_mean": float(shared.mean()),
            "share_shared_not_in_skeleton_mean": float(outside.mean()),
            "share_shared_not_in_skeleton_median": float(np.median(outside)),
            "share_shared_not_in_skeleton_max": float(outside.max()),
            "longest_run_mean": float(runs.mean()), "longest_run_max": int(runs.max())}


def summary_text(by_model, runs):
    label = {"all_models": "All six models", "gpt54": "GPT-5.4", "opus47": "Opus 4.7", "sonnet46": "Sonnet 4.6",
             "gemini31": "Gemini 3.1 Pro", "deepseek": "DeepSeek-V3.2", "qwen3max": "Qwen3-Max"}
    name = {"before_2025": "before 2025 (7 references)", "2025_or_later": "2025 or later (83 references)"}
    lines = ["# Verbatim overlap between Skeleton-Only articles and their reference articles", "",
             "Shares are shares of an article's words that lie inside word n-grams shared with its reference. "
             "Definitions are in the script docstring.", ""]
    for n in SIZES:
        lines.extend(("## n = %d" % n, "",
                      "| Model | References | Shared, mean | Shared and absent from the Skeleton, mean | Median | "
                      "Max | Longest run absent from the Skeleton, mean | Max |",
                      "|---|---|---:|---:|---:|---:|---:|---:|"))
        for row in by_model:
            if row["n"] == n:
                lines.append("| %s | %s | %.4f | %.4f | %.4f | %.4f | %.1f | %d |" % (
                    label[row["model"]], name[row["group"]], row["share_shared_mean"],
                    row["share_shared_not_in_skeleton_mean"], row["share_shared_not_in_skeleton_median"],
                    row["share_shared_not_in_skeleton_max"], row["longest_run_mean"], row["longest_run_max"]))
        lines.append("")
    lines.extend(("## Longest runs shared with the reference and absent from the Skeleton (n = %d)" % LISTED_SIZE, "",
                  "| References | Words | Reference | Year | Model | Text |", "|---|---:|---|---:|---|---|"))
    for row in runs:
        lines.append("| %s | %d | %s | %d | %s | %s |" % (
            name[row["group"]], row["n_words"], row["article_id"], row["publication_year"],
            label[row["model"]], row["text"]))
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
    input_hashes = hash_inputs()
    require([d["files"] for d in input_hashes["directories"]] == [90, 90, 540], "Unexpected input file counts")

    references = load_references()
    ids = sorted(references)
    articles, listed = [], []
    for article in ids:
        reference = references[article]
        group = GROUPS[0] if reference["year"] < 2025 else GROUPS[1]
        grams = {n: (ngrams(reference["reference"], n), ngrams(reference["skeleton"], n)) for n in SIZES}
        for model in MODELS:
            text = (ROOT / GENERATIONS / model / (article + ".txt")).read_text(encoding="utf-8")
            tokens = words(text)
            require(len(tokens) >= 100, "Unexpectedly short article: %s %s" % (model, article))
            row = {"model": model, "article_id": article, "publication_year": reference["year"],
                   "group": group, "n_words": len(tokens)}
            for n in SIZES:
                shared, outside, longest, run_text = overlap(tokens, grams[n][0], grams[n][1], n)
                row.update({"share_shared_%d" % n: shared, "share_shared_not_in_skeleton_%d" % n: outside,
                            "longest_run_%d" % n: longest})
                if n == LISTED_SIZE and longest:
                    listed.append({"group": group, "n_words": longest, "article_id": article,
                                   "publication_year": reference["year"], "model": model, "text": run_text})
            articles.append(row)

    by_model = []
    for n in SIZES:
        for model in MODELS + ("all_models",):
            for group in GROUPS:
                rows = [r for r in articles if r["group"] == group and model in (r["model"], "all_models")]
                by_model.append(dict({"model": model, "group": group}, **summarize(rows, n)))
    by_reference = []
    for article in ids:
        rows = [r for r in articles if r["article_id"] == article]
        row = {"article_id": article, "publication_year": rows[0]["publication_year"], "group": rows[0]["group"]}
        for n in SIZES:
            row.update({"share_shared_%d_mean" % n: float(np.mean([r["share_shared_%d" % n] for r in rows])),
                        "share_shared_not_in_skeleton_%d_mean" % n:
                            float(np.mean([r["share_shared_not_in_skeleton_%d" % n] for r in rows])),
                        "longest_run_%d_max" % n: max(r["longest_run_%d" % n] for r in rows)})
        by_reference.append(row)
    runs = []
    for group in GROUPS:
        ordered = sorted((r for r in listed if r["group"] == group),
                         key=lambda r: (-r["n_words"], r["article_id"], MODELS.index(r["model"])))
        runs.extend(dict(r, rank=i + 1) for i, r in enumerate(ordered[:LISTED_RUNS]))

    require((len(articles), len(by_model), len(by_reference), len(runs)) == (540, 28, 90, 2 * LISTED_RUNS),
            "Unexpected output row counts")
    summary = summary_text(by_model, runs)
    require(input_hashes == hash_inputs(), "An input changed while the analysis was running")
    require(script_hash == sha256(script), "The script changed while running")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.output_dir / "article_level.csv", articles)
    write_csv(args.output_dir / "by_model.csv", by_model)
    write_csv(args.output_dir / "by_reference.csv", by_reference)
    write_csv(args.output_dir / "longest_runs.csv", runs)
    (args.output_dir / "summary.md").write_text(summary, encoding="utf-8")
    provenance = {
        "inputs": [{"path": path, "sha256": value} for path, value in input_hashes["files"].items()],
        "input_directories": input_hashes["directories"],
        "script": {"path": script.relative_to(ROOT).as_posix(), "sha256": script_hash},
        "started_at_utc": started.isoformat(),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "words": "lower-cased alphanumeric tokens, with an apostrophe suffix kept as part of the word",
        "ngram_sizes": list(SIZES),
        "rule": "a word of a generated article is covered when it lies inside a word n-gram that also occurs "
                "in the reference article; it is covered outside the input when that n-gram does not occur in "
                "the rendered Skeleton; a run is a maximal sequence of consecutive words covered outside the input",
        "groups": {"before_2025": sorted(a for a in ids if references[a]["year"] < 2025),
                   "2025_or_later": sum(references[a]["year"] >= 2025 for a in ids)},
        "listed_runs": "the %d longest runs of each group at n = %d, ordered by length, reference and model"
                       % (LISTED_RUNS, LISTED_SIZE),
        "models": list(MODELS), "condition": "skeleton_only", "reference_count": len(ids),
        "environment": {"python": platform.python_version(), "numpy": np.__version__,
                        "platform": platform.platform()},
    }
    (args.output_dir / "_provenance.json").write_text(
        json.dumps(provenance, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("Wrote 540 article rows, 28 model rows, 90 reference rows and 20 run rows.")


if __name__ == "__main__":
    main()
