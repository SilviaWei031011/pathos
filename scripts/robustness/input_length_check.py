#!/usr/bin/env python3
"""Compare the length of the generation input with the length of the article written from it.

Read-only inputs (paths relative to the repository root):
  data/extractions/event_skeletons/{final_id}.json and
  data/extractions/shared_information_packages/{final_id}.json: the structured inputs;
  scripts/generation/run_generation.py: render_skeleton and render_sip, the functions
    that turned the structured inputs into prompt text (their definitions are loaded
    from the source file, so no API client is imported);
  data/human_articles/sources.csv: final_id and human word_count;
  results/generation_evaluation/aggregates/paragraph_structure.csv: generated word_count;
  results/distance_evaluation/scores/distance_scores_final.csv: three-rater mean
    D1_positioning, D2_abstraction, D3_temporal and D4_framing, on 1--5.

Definitions. Input words are whitespace-token counts of the rendered input as it
entered the prompt, field labels included and the fixed instruction text excluded:
the rendered Event Skeleton under skeleton_only, the rendered Skeleton plus the
rendered SIP under skeleton_plus_sip. Expansion is generated words divided by input
words. A gap is the generated article's score minus the score of its human reference.

Part 1 describes input length, generated length and expansion by model and condition.
Part 2 asks whether distance scores vary with the amount of input. For each model and
condition, and for the six-model mean of each reference article, it reports Spearman
correlations of the score and of the gap with input words and with expansion
(scipy.stats.spearmanr, default two-sided p value, n = 90 reference articles), each
with a 95% percentile bootstrap interval from 10,000 resamples of reference articles
(seed 20261127; one shared set of resample indices). The human scores are correlated
with the same input-word counts as a reference row. Part 3 splits the 90 reference
articles into thirds by input words (30 each, ties broken by final_id) and reports the
mean human score, six-model mean score and gap in each third.
CSV values retain full floating-point precision; summary values are rounded.

Outputs in results/robustness/input_length/ (or --output-dir):
  reference_inputs.csv, generation_table.csv, length_summary.csv,
  input_correlations.csv, input_terciles.csv, summary.md,
  _provenance.json (input and script hashes, UTC time, environment and method).
The paragraph-structure key deepseek maps explicitly to the saved score key
deepseekchat; all output model keys follow the saved distance scores.

Run: python3 -B scripts/robustness/input_length_check.py
"""

import argparse
import ast
import csv
import hashlib
import json
import platform
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import scipy
from scipy.stats import rankdata, spearmanr


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "results/robustness/input_length"
SKELETON_DIR = "data/extractions/event_skeletons"
SIP_DIR = "data/extractions/shared_information_packages"
RENDERER = "scripts/generation/run_generation.py"
SOURCES = "data/human_articles/sources.csv"
PARAGRAPHS = "results/generation_evaluation/aggregates/paragraph_structure.csv"
SCORES = "results/distance_evaluation/scores/distance_scores_final.csv"
MODELS = ("deepseekchat", "gemini31", "gpt54", "opus47", "qwen3max", "sonnet46")
POOLED = "all_models"
CONDITIONS = ("skeleton_only", "skeleton_plus_sip")
DIMENSIONS = ("D1_positioning", "D2_abstraction", "D3_temporal", "D4_framing")
PREDICTORS = ("input_words", "expansion")
PARAGRAPH_MODEL_ALIASES = {"deepseek": "deepseekchat"}
RENDER_FUNCTIONS = ("_bullet_list", "_dict_entry", "render_skeleton", "render_sip")
TERCILES = ("shortest_input", "middle_input", "longest_input")
SEED = 20261127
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


def positive_int(value):
    count = int(value)
    require(count > 0, "Word counts must be positive integers")
    return count


def load_renderers():
    """Load the prompt-rendering functions from the generation script's source."""
    path = ROOT / RENDERER
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    nodes = [node for node in tree.body
             if isinstance(node, ast.FunctionDef) and node.name in RENDER_FUNCTIONS]
    require({node.name for node in nodes} == set(RENDER_FUNCTIONS),
            "Renderer definitions changed in " + RENDERER)
    namespace = {"Any": Any, "Dict": Dict, "List": List}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), namespace)
    return namespace["render_skeleton"], namespace["render_sip"]


def load_inputs():
    sources = read_csv(SOURCES, ("final_id", "word_count"), 90)
    human_words = {row["final_id"]: positive_int(row["word_count"]) for row in sources}
    require(len(human_words) == 90, "Duplicate reference IDs")
    ids = sorted(human_words)
    for folder in (SKELETON_DIR, SIP_DIR):
        found = sorted(path.stem for path in (ROOT / folder).glob("*.json"))
        require(found == ids, "Extraction files do not match sources.csv: " + folder)
    render_skeleton, render_sip = load_renderers()
    skeleton_words, sip_words = [], []
    for article in ids:
        skeleton = json.loads((ROOT / SKELETON_DIR / (article + ".json")).read_text(encoding="utf-8"))
        sip = json.loads((ROOT / SIP_DIR / (article + ".json")).read_text(encoding="utf-8"))
        require(skeleton.get("event_id") == article and sip.get("event_id") == article,
                "event_id differs from the file name: " + article)
        skeleton_words.append(len(render_skeleton(skeleton).split()))
        sip_words.append(len(render_sip(sip).split()))
    skeleton_words = np.array(skeleton_words, dtype=int)
    sip_words = np.array(sip_words, dtype=int)
    require((skeleton_words > 0).all() and (sip_words > 0).all(), "Empty rendered input")
    input_words = {"skeleton_only": skeleton_words,
                   "skeleton_plus_sip": skeleton_words + sip_words}

    expected = {(article, model, condition) for article in ids
                for model in MODELS for condition in CONDITIONS}
    paragraphs = read_csv(PARAGRAPHS,
                          ("article_id", "source_kind", "model", "condition", "word_count"), 1170)
    generated = {}
    for row in paragraphs:
        if row["source_kind"] == "human":
            continue
        require(row["source_kind"] == "generation", "Unexpected paragraph source kind")
        model = PARAGRAPH_MODEL_ALIASES.get(row["model"], row["model"])
        key = (row["article_id"], model, row["condition"])
        require(key not in generated, "Duplicate generated word-count key: " + str(key))
        generated[key] = positive_int(row["word_count"])
    require(set(generated) == expected, "Generated word-count coverage differs")

    scores = read_csv(SCORES, ("event_id", "model", "condition", "source") + DIMENSIONS, 1170)
    human_scores, generated_scores = {}, {}
    for row in scores:
        values = np.array([float(row[dimension]) for dimension in DIMENSIONS])
        require(np.isfinite(values).all() and ((values >= 1) & (values <= 5)).all(),
                "Distance scores must be finite and within 1--5")
        if row["source"] == "human":
            require(row["event_id"] not in human_scores, "Duplicate human score ID")
            human_scores[row["event_id"]] = values
        else:
            require(row["source"] == "llm", "Unexpected distance source")
            key = (row["event_id"], row["model"], row["condition"])
            require(key not in generated_scores, "Duplicate generated score key: " + str(key))
            generated_scores[key] = values
    require(set(human_scores) == set(ids), "Human score IDs differ from sources.csv")
    require(set(generated_scores) == expected, "Generated score coverage differs")

    human = np.array([human_scores[article] for article in ids])
    words, llm = {}, {}
    for model in MODELS:
        for condition in CONDITIONS:
            words[(model, condition)] = np.array(
                [generated[(article, model, condition)] for article in ids], dtype=int)
            llm[(model, condition)] = np.array(
                [generated_scores[(article, model, condition)] for article in ids])
    reference_words = np.array([human_words[article] for article in ids], dtype=int)
    return ids, reference_words, skeleton_words, sip_words, input_words, words, llm, human


def describe(values):
    values = np.asarray(values, dtype=float)
    return {"median": float(np.median(values)), "mean": float(values.mean()),
            "min": float(values.min()), "max": float(values.max())}


def length_summary(reference_words, input_words, words):
    rows = []
    for condition in CONDITIONS:
        inputs = input_words[condition]
        for model in MODELS + (POOLED,):
            if model == POOLED:
                x = np.concatenate([inputs for _ in MODELS])
                y = np.concatenate([words[(m, condition)] for m in MODELS])
            else:
                x, y = inputs, words[(model, condition)]
            row = {"model": model, "condition": condition, "n_generated": len(y)}
            for name, values in (("input_words", x), ("generated_words", y), ("expansion", y / x)):
                row.update({name + "_" + key: value for key, value in describe(values).items()})
            row["n_input_longer_than_generated"] = int((x > y).sum())
            row["n_generated_longer_than_input"] = int((y > x).sum())
            row["n_references_input_longer_than_human_article"] = int((inputs > reference_words).sum())
            rows.append(row)
    return rows


def rowwise_spearman(x, y):
    """Spearman correlation of each row of x with the same row of y."""
    rx = rankdata(x, axis=1)
    ry = rankdata(y, axis=1)
    rx = rx - rx.mean(axis=1, keepdims=True)
    ry = ry - ry.mean(axis=1, keepdims=True)
    return (rx * ry).sum(axis=1) / np.sqrt((rx ** 2).sum(axis=1) * (ry ** 2).sum(axis=1))


def correlation_rows(input_words, words, llm, human):
    rng = np.random.RandomState(SEED)
    indices = rng.randint(0, 90, size=(N_RESAMPLES, 90))
    rows = []

    def add(model, condition, predictor, outcome, dimension, x, y):
        rho, p_value = spearmanr(y, x)
        distribution = rowwise_spearman(x[indices], y[indices])
        require(np.isfinite([rho, p_value]).all() and np.isfinite(distribution).all(),
                "Non-finite Spearman result")
        low, high = np.percentile(distribution, [2.5, 97.5], method="linear")
        rows.append({"model": model, "condition": condition, "predictor": predictor,
                     "outcome": outcome, "dimension": dimension, "n": len(x),
                     "rho": float(rho), "p": float(p_value),
                     "ci_low": float(low), "ci_high": float(high)})

    for condition in CONDITIONS:
        inputs = input_words[condition].astype(float)
        pooled_scores = np.mean([llm[(model, condition)] for model in MODELS], axis=0)
        pooled_expansion = np.mean([words[(model, condition)] / inputs for model in MODELS], axis=0)
        for j, dimension in enumerate(DIMENSIONS):
            add("human", condition, "input_words", "human_score", dimension, inputs, human[:, j])
        for model in MODELS + (POOLED,):
            if model == POOLED:
                scores, expansion = pooled_scores, pooled_expansion
            else:
                scores = llm[(model, condition)]
                expansion = words[(model, condition)] / inputs
            for predictor, x in (("input_words", inputs), ("expansion", expansion)):
                for j, dimension in enumerate(DIMENSIONS):
                    add(model, condition, predictor, "llm_score", dimension, x, scores[:, j])
                    add(model, condition, predictor, "gap", dimension, x, scores[:, j] - human[:, j])
    return rows


def tercile_rows(ids, input_words, words, llm, human):
    rows = []
    for condition in CONDITIONS:
        inputs = input_words[condition]
        order = sorted(range(90), key=lambda i: (inputs[i], ids[i]))
        pooled_scores = np.mean([llm[(model, condition)] for model in MODELS], axis=0)
        pooled_expansion = np.mean([words[(model, condition)] / inputs for model in MODELS], axis=0)
        for k, name in enumerate(TERCILES):
            members = np.array(order[30 * k:30 * (k + 1)])
            row = {"condition": condition, "tercile": name, "n_references": len(members),
                   "input_words_min": int(inputs[members].min()),
                   "input_words_max": int(inputs[members].max()),
                   "input_words_mean": float(inputs[members].mean()),
                   "expansion_mean": float(pooled_expansion[members].mean())}
            for j, dimension in enumerate(DIMENSIONS):
                human_mean = float(human[members, j].mean())
                llm_mean = float(pooled_scores[members, j].mean())
                row.update({dimension + "_human": human_mean, dimension + "_llm": llm_mean,
                            dimension + "_gap": llm_mean - human_mean})
            rows.append(row)
    return rows


def summary_text(lengths, correlations, terciles):
    def length(model, condition):
        return next(row for row in lengths
                    if row["model"] == model and row["condition"] == condition)

    def correlation(model, condition, predictor, outcome, dimension):
        return next(row for row in correlations
                    if (row["model"], row["condition"], row["predictor"], row["outcome"],
                        row["dimension"]) == (model, condition, predictor, outcome, dimension))

    lines = ["# Input length and generated length", "",
             "Input words are whitespace-token counts of the rendered input as it entered the prompt "
             "(field labels included, fixed instruction text excluded): the Event Skeleton under "
             "Skeleton-Only, the Skeleton plus the SIP under Skeleton-Plus-SIP. Expansion is generated "
             "words divided by input words. Gaps are generated minus paired human scores. Correlations "
             "are Spearman over the 90 reference articles (scipy.stats.spearmanr, two-sided p), with 95% "
             "percentile bootstrap intervals from 10,000 resamples of reference articles (seed 20261127). "
             "Rows for all_models use the six-model mean of each reference article in the correlation and "
             "tercile tables, and all 540 generated articles of a condition in the length table.", "",
             "## Length", "",
             "| Model | Condition | Input words: median (min--max) | Generated words: median (min--max) | "
             "Expansion: median (min--max) | Input longer than article | Article longer than input |",
             "|---|---|---:|---:|---:|---:|---:|"]
    for condition in CONDITIONS:
        for model in MODELS + (POOLED,):
            row = length(model, condition)
            lines.append("| %s | %s | %.1f (%d--%d) | %.1f (%d--%d) | %.2f (%.2f--%.2f) | %d / %d | %d / %d |" % (
                model, condition, row["input_words_median"], row["input_words_min"], row["input_words_max"],
                row["generated_words_median"], row["generated_words_min"], row["generated_words_max"],
                row["expansion_median"], row["expansion_min"], row["expansion_max"],
                row["n_input_longer_than_generated"], row["n_generated"],
                row["n_generated_longer_than_input"], row["n_generated"]))
    so, sip = length(POOLED, "skeleton_only"), length(POOLED, "skeleton_plus_sip")
    lines.extend(("", "The rendered Skeleton-Plus-SIP input is longer than the human reference article "
                  "for %d of 90 reference articles, and the rendered Skeleton for %d of 90."
                  % (sip["n_references_input_longer_than_human_article"],
                     so["n_references_input_longer_than_human_article"]), ""))
    for predictor, title in (("input_words", "input words"), ("expansion", "expansion")):
        lines.extend(("## Distance scores against %s (six-model mean per reference article)" % title, "",
                      "| Condition | Outcome | D1 positioning | D2 abstraction | D3 temporal | D4 framing |",
                      "|---|---|---:|---:|---:|---:|"))
        for condition in CONDITIONS:
            outcomes = [(POOLED, "llm_score"), (POOLED, "gap")]
            if predictor == "input_words":
                outcomes.insert(0, ("human", "human_score"))
            for model, outcome in outcomes:
                cells = []
                for dimension in DIMENSIONS:
                    row = correlation(model, condition, predictor, outcome, dimension)
                    cells.append("%+.3f [%+.3f, %+.3f], p = %.4f"
                                 % (row["rho"], row["ci_low"], row["ci_high"], row["p"]))
                lines.append("| %s | %s | %s |" % (condition, outcome, " | ".join(cells)))
        lines.append("")
    lines.extend(("## Gap against input words, by model", "",
                  "| Model | Condition | D1 positioning | D2 abstraction | D3 temporal | D4 framing |",
                  "|---|---|---:|---:|---:|---:|"))
    for condition in CONDITIONS:
        for model in MODELS:
            cells = []
            for dimension in DIMENSIONS:
                row = correlation(model, condition, "input_words", "gap", dimension)
                cells.append("%+.3f (p = %.4f)" % (row["rho"], row["p"]))
            lines.append("| %s | %s | %s |" % (model, condition, " | ".join(cells)))
    lines.extend(("", "## Thirds of the reference articles by input words", "",
                  "| Condition | Third | Input words: mean (min--max) | Expansion | "
                  "D1 human / LLM / gap | D2 human / LLM / gap | D3 human / LLM / gap | D4 human / LLM / gap |",
                  "|---|---|---:|---:|---:|---:|---:|---:|"))
    for row in terciles:
        cells = ["%.2f / %.2f / %+.2f" % (row[d + "_human"], row[d + "_llm"], row[d + "_gap"])
                 for d in DIMENSIONS]
        lines.append("| %s | %s | %.0f (%d--%d) | %.2f | %s |" % (
            row["condition"], row["tercile"], row["input_words_mean"], row["input_words_min"],
            row["input_words_max"], row["expansion_mean"], " | ".join(cells)))
    lines.extend(("", "These are observational comparisons across reference articles; they do not "
                  "identify a causal effect of input length.", ""))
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

    def hash_inputs():
        files = [ROOT / RENDERER, ROOT / SOURCES, ROOT / PARAGRAPHS, ROOT / SCORES]
        hashes = {path.relative_to(ROOT).as_posix(): sha256(path) for path in files}
        for folder in (SKELETON_DIR, SIP_DIR):
            digest = hashlib.sha256()
            paths = sorted((ROOT / folder).glob("*.json"))
            for path in paths:
                digest.update(path.name.encode("utf-8") + b"\0" + sha256(path).encode("ascii") + b"\n")
            hashes[folder + "/*.json (%d files, hash of sorted name and sha256 pairs)" % len(paths)] = \
                digest.hexdigest()
        return hashes

    input_hashes, script_hash = hash_inputs(), sha256(script)
    ids, reference_words, skeleton_words, sip_words, input_words, words, llm, human = load_inputs()

    references = [{"final_id": article, "human_words": int(reference_words[i]),
                   "skeleton_words": int(skeleton_words[i]), "sip_words": int(sip_words[i]),
                   "skeleton_plus_sip_words": int(skeleton_words[i] + sip_words[i])}
                  for i, article in enumerate(ids)]
    generations = []
    for condition in CONDITIONS:
        for model in MODELS:
            for i, article in enumerate(ids):
                count = int(words[(model, condition)][i])
                inputs = int(input_words[condition][i])
                row = {"final_id": article, "model": model, "condition": condition,
                       "input_words": inputs, "generated_words": count, "expansion": count / inputs}
                for j, dimension in enumerate(DIMENSIONS):
                    score = float(llm[(model, condition)][i, j])
                    row[dimension] = score
                    row[dimension + "_gap"] = score - float(human[i, j])
                generations.append(row)
    lengths = length_summary(reference_words, input_words, words)
    correlations = correlation_rows(input_words, words, llm, human)
    terciles = tercile_rows(ids, input_words, words, llm, human)
    require((len(references), len(generations), len(lengths), len(correlations), len(terciles))
            == (90, 1080, 14, 232, 6), "Unexpected output row counts")
    summary = summary_text(lengths, correlations, terciles)
    require(input_hashes == hash_inputs(), "An input changed while the check was running")
    require(script_hash == sha256(script), "The script changed while running")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.output_dir / "reference_inputs.csv", references)
    write_csv(args.output_dir / "generation_table.csv", generations)
    write_csv(args.output_dir / "length_summary.csv", lengths)
    write_csv(args.output_dir / "input_correlations.csv", correlations)
    write_csv(args.output_dir / "input_terciles.csv", terciles)
    (args.output_dir / "summary.md").write_text(summary, encoding="utf-8")
    provenance = {
        "inputs": [{"path": path, "sha256": value} for path, value in input_hashes.items()],
        "script": {"path": script.relative_to(ROOT).as_posix(), "sha256": script_hash},
        "started_at_utc": started.isoformat(),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "word_count": "whitespace tokens of the rendered input (render_skeleton, render_sip); "
                      "field labels included, fixed instruction text excluded",
        "expansion": "generated word_count / input words",
        "gap": "generated score minus paired human score",
        "correlation": "scipy.stats.spearmanr, default two-sided p value; n = 90 reference articles",
        "bootstrap": "percentile 95% interval; linear 2.5th/97.5th percentiles; reference articles "
                     "resampled with replacement; one shared index matrix for all correlations",
        "seed": SEED, "n_resamples": N_RESAMPLES,
        "random_generator": "numpy.random.RandomState (MT19937)",
        "pooled_rows": "six-model mean per reference article (correlations, terciles); "
                       "all 540 generated articles per condition (length summary)",
        "terciles": "reference articles sorted by input words, ties by final_id; 30 per third",
        "models": list(MODELS), "conditions": list(CONDITIONS),
        "paragraph_model_aliases": PARAGRAPH_MODEL_ALIASES,
        "reference_count": len(ids), "generated_article_count": len(generations),
        "environment": {"python": platform.python_version(), "numpy": np.__version__,
                        "scipy": scipy.__version__, "platform": platform.platform()},
    }
    (args.output_dir / "_provenance.json").write_text(
        json.dumps(provenance, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("Wrote 90 reference rows, 1080 generation rows, 14 length rows, "
          "232 correlations and 6 tercile rows; 10000 article resamples.")


if __name__ == "__main__":
    main()
