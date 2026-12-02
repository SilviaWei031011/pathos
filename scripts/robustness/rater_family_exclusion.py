#!/usr/bin/env python3
"""Human-LLM comparisons with each model scored only by raters outside its own
model family.

Read-only inputs (paths relative to the repository root):
  results/distance_evaluation/scores/combined_dimensions.csv: the four distance
    dimensions of each of the 1,170 articles under each of the three raters;
  results/distance_evaluation/scores/distance_scores_final.csv: saved three-rater
    means, used only to verify the scores read here;
  results/emotion_dynamics/llm_judge/{rater}_ekman7_K8.csv and {rater}_vad_K8.csv:
    category scores and arousal of each of the 9,360 segments under each rater;
  results/emotion_dynamics/llm_judge/by_source_headline_K8.csv and
  results/emotion_dynamics/cross_method/article_metrics/K8_{full,human}_corpus/
    emotion_dynamics_article_level_K8.csv: saved entropy and arousal peak position,
    used only to verify the three-rater values recomputed here.

Two raters are also evaluated models and the third shares a family with one. The
family rater of GPT-5.4 is GPT-5.4, of Claude Opus 4.7 and Claude Sonnet 4.6 it is
Claude Sonnet 4.6, and of DeepSeek-V3.2 it is DeepSeek V4 Pro; Gemini 3.1 Pro and
Qwen3-Max have none. Every comparison is made twice, with all three raters and with
the raters outside the model's family, and the human article is always scored by the
same raters as the LLM article it is compared with.

Distance: the mean over the rater set of each dimension, and the mean of the four
dimensions. Emotion dynamics: rater scores are summed over the rater set, the dominant
category of a segment is the category with the highest sum and the arousal peak is the
first segment with the highest sum; the measures are dominant-emotion entropy (bits),
arousal peak position (k/8) and whether the peak is in the last two segments. Sums are
taken on the integer scale of the two-decimal rater scores.

Each LLM is compared with the human corpus on per-reference differences (n = 90):
paired t test, d_z, and a 95% percentile bootstrap interval of the mean difference from
10,000 resamples of reference articles (seed 20261128; one shared set of resample
indices). Benjamini-Hochberg correction is applied over the six LLMs within a measure,
condition and rater set, and the six LLMs are ranked by mean difference. For the four
models with a family rater, the difference from human under that rater alone is also
compared with the difference under the other two raters.
CSV values retain full floating-point precision; summary values are rounded.

Outputs in results/robustness/rater_family_exclusion/ (or --output-dir):
  distance_checks.csv, emotion_checks.csv, own_family_rater.csv, summary.md,
  _provenance.json.
Output model keys: gpt54, opus47, sonnet46, gemini31, deepseek, qwen3max.

Run: python3 -B scripts/robustness/rater_family_exclusion.py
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
OUTPUT = ROOT / "results/robustness/rater_family_exclusion"
DISTANCE = "results/distance_evaluation/scores/combined_dimensions.csv"
DISTANCE_FINAL = "results/distance_evaluation/scores/distance_scores_final.csv"
JUDGE_DIR = "results/emotion_dynamics/llm_judge"
HEADLINE = JUDGE_DIR + "/by_source_headline_K8.csv"
ARC_LLM = "results/emotion_dynamics/cross_method/article_metrics/K8_full_corpus/emotion_dynamics_article_level_K8.csv"
ARC_HUMAN = "results/emotion_dynamics/cross_method/article_metrics/K8_human_corpus/emotion_dynamics_article_level_K8.csv"
RATERS = ("gpt54", "sonnet46", "deepseek_v4_pro")
RATER_FILES = tuple("%s/%s_%s_K8.csv" % (JUDGE_DIR, rater, kind) for rater in RATERS for kind in ("ekman7", "vad"))
INPUTS = (DISTANCE, DISTANCE_FINAL, HEADLINE, ARC_LLM, ARC_HUMAN) + RATER_FILES
MODELS = ("gpt54", "opus47", "sonnet46", "gemini31", "deepseek", "qwen3max")
DISTANCE_KEYS = {"gpt54": "gpt54", "opus47": "opus47", "sonnet46": "sonnet46", "gemini31": "gemini31",
                 "deepseekchat": "deepseek", "qwen3max": "qwen3max", "human": "human"}
ARC_KEYS = {"gpt54": "gpt54", "opus47": "opus47", "sonnet46": "sonnet46",
            "gemini31pro": "gemini31", "deepseek_v3_2": "deepseek", "qwen3_max": "qwen3max"}
FAMILY_RATER = {"gpt54": "gpt54", "opus47": "sonnet46", "sonnet46": "sonnet46", "deepseek": "deepseek_v4_pro"}
CONDITIONS = ("skeleton_only", "skeleton_plus_sip")
DIMENSIONS = ("D1_positioning", "D2_abstraction", "D3_temporal", "D4_framing")
DISTANCE_MEASURES = DIMENSIONS + ("mean_of_four",)
EKMAN7 = ("anger", "disgust", "fear", "joy", "sadness", "surprise", "neutral")
EMOTION_MEASURES = ("entropy", "peak_position", "peak_in_last_two_segments")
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


def hundredths(value):
    """A two-decimal rater score as an integer number of hundredths."""
    scaled = float(value) * 100
    require(abs(scaled - round(scaled)) < 1e-6, "Rater scores are expected to have two decimals")
    return int(round(scaled))


def rater_sets(model):
    family = FAMILY_RATER.get(model)
    outside = tuple(r for r in RATERS if r != family)
    return {"all_raters": RATERS, "outside_family": outside}


def load_distance():
    """Return scores[(source, condition, reference)][rater] = four dimension scores."""
    scores = {}
    for row in read_csv(DISTANCE, ("event_id", "model", "condition", "judge") + DIMENSIONS, 3510):
        source = DISTANCE_KEYS[row["model"]]
        key = (source, "" if source == "human" else row["condition"], row["event_id"])
        require(row["judge"] in RATERS, "Unknown rater in " + DISTANCE)
        scores.setdefault(key, {})[row["judge"]] = np.array([float(row[d]) for d in DIMENSIONS])
    require(len(scores) == 1170 and all(len(v) == 3 for v in scores.values()), "Expected three raters per article")
    worst = 0.0
    for row in read_csv(DISTANCE_FINAL, ("event_id", "model", "condition") + DIMENSIONS, 1170):
        source = DISTANCE_KEYS[row["model"]]
        key = (source, "" if source == "human" else row["condition"], row["event_id"])
        mean = np.mean([scores[key][r] for r in RATERS], axis=0)
        worst = max(worst, float(np.abs(mean - np.array([float(row[d]) for d in DIMENSIONS])).max()))
    require(worst < 1e-9, "Three-rater distance means differ from distance_scores_final.csv")
    return scores, worst


def load_emotion():
    """Return per rater and article the integer category scores (8 x 7) and arousal (8)."""
    categories, arousal = {r: {} for r in RATERS}, {r: {} for r in RATERS}
    for rater in RATERS:
        path = "%s/%s_ekman7_K8.csv" % (JUDGE_DIR, rater)
        for row in read_csv(path, ("source", "condition", "original_article_id", "segment_idx") + EKMAN7, 9360):
            key = (row["source"], "" if row["source"] == "human" else row["condition"], row["original_article_id"])
            categories[rater].setdefault(key, np.zeros((8, 7), dtype=np.int64))[int(row["segment_idx"]) - 1] = [
                hundredths(row[c]) for c in EKMAN7]
        path = "%s/%s_vad_K8.csv" % (JUDGE_DIR, rater)
        for row in read_csv(path, ("source", "condition", "original_article_id", "segment_idx", "arousal"), 9360):
            key = (row["source"], "" if row["source"] == "human" else row["condition"], row["original_article_id"])
            arousal[rater].setdefault(key, np.zeros(8, dtype=np.int64))[int(row["segment_idx"]) - 1] = hundredths(
                row["arousal"])
        require(len(categories[rater]) == 1170 and set(categories[rater]) == set(arousal[rater]),
                "Expected 1,170 articles per rater")
    return categories, arousal


def entropy_bits(labels):
    counts = np.bincount(labels, minlength=7).astype(float)
    p = counts[counts > 0] / counts.sum()
    return float(-(p * np.log2(p)).sum()) + 0.0


def emotion_values(categories, arousal, key, raters):
    labels = sum(categories[r][key] for r in raters).argmax(axis=1)
    peak = int(sum(arousal[r][key] for r in raters).argmax())
    return {"entropy": entropy_bits(labels), "peak_position": (peak + 1) / 8.0,
            "peak_in_last_two_segments": float(peak >= 6)}


def distance_values(scores, key, raters):
    mean = np.mean([scores[key][r] for r in raters], axis=0)
    out = {d: float(mean[i]) for i, d in enumerate(DIMENSIONS)}
    out["mean_of_four"] = float(mean.mean())
    return out


def verify_emotion(ids, categories, arousal):
    """Three-rater entropy and arousal peak position must equal the saved article values."""
    worst_entropy, worst_peak = 0.0, 0.0
    for row in read_csv(HEADLINE, ("article_uid", "source", "condition", "emotional_entropy"), 1170):
        source = row["source"]
        key = (source, "" if source == "human" else row["condition"], row["article_uid"].split("__")[-1])
        value = emotion_values(categories, arousal, key, RATERS)["entropy"]
        worst_entropy = max(worst_entropy, abs(value - float(row["emotional_entropy"])))
    for path, n in ((ARC_HUMAN, 90), (ARC_LLM, 1080)):
        for row in read_csv(path, ("article_id", "source", "condition", "peak_position_A"), n):
            source = "human" if row["source"] == "human" else ARC_KEYS[row["source"]]
            key = (source, "" if source == "human" else row["condition"], row["article_id"])
            value = emotion_values(categories, arousal, key, RATERS)["peak_position"]
            worst_peak = max(worst_peak, abs(value - float(row["peak_position_A"])))
    require(set(k[2] for k in categories[RATERS[0]]) == set(ids), "Tracks cover different references")
    require(worst_entropy < 1e-6, "Three-rater entropy differs from by_source_headline_K8.csv")
    require(worst_peak < 1e-9, "Three-rater arousal peak position differs from the saved article metrics")
    return worst_entropy, worst_peak


class Tester:
    def __init__(self):
        rng = np.random.RandomState(SEED)
        self.indices = rng.randint(0, 90, size=(N_RESAMPLES, 90))

    def difference(self, d):
        """Mean, interval and one-sample test of a vector of per-reference differences."""
        low, high = np.percentile(d[self.indices].mean(axis=1), [2.5, 97.5], method="linear")
        out = {"n_pairs": len(d), "mean_diff": float(d.mean()), "ci_low": float(low), "ci_high": float(high)}
        sd = d.std(ddof=1)
        if sd == 0:
            out.update({"dz": "", "t": "", "p_t": ""})
            return out
        test = ttest_rel(d, np.zeros_like(d))
        out.update({"dz": float(d.mean() / sd), "t": float(test.statistic), "p_t": float(test.pvalue)})
        return out


def add_q_and_rank(rows):
    valid = [row for row in rows if row["p_t"] != ""]
    for row in rows:
        row["q_t"] = ""
    if valid:
        adjusted = false_discovery_control(np.array([row["p_t"] for row in valid], float), method="bh")
        for row, q in zip(valid, adjusted):
            row["q_t"] = float(q)
    order = sorted(range(len(rows)), key=lambda i: (-rows[i]["mean_diff"], i))
    for rank, i in enumerate(order, start=1):
        rows[i]["rank_by_mean_diff"] = rank
    return rows


def check_rows(tester, ids, values_of, measures):
    """values_of(key, raters) -> dict of measures; returns the comparison rows."""
    rows = []
    for condition in CONDITIONS:
        for set_name in ("all_raters", "outside_family"):
            for measure in measures:
                block = []
                for model in MODELS:
                    raters = rater_sets(model)[set_name]
                    llm = np.array([values_of((model, condition, a), raters)[measure] for a in ids])
                    human = np.array([values_of(("human", "", a), raters)[measure] for a in ids])
                    row = {"condition": condition, "rater_set": set_name, "measure": measure, "model": model,
                           "raters": "+".join(raters), "mean_llm": float(llm.mean()), "mean_human": float(human.mean())}
                    row.update(tester.difference(llm - human))
                    block.append(row)
                rows.extend(add_q_and_rank(block))
    return rows


def own_rater_rows(tester, ids, track_values):
    """Difference from human under the family rater alone, against the other two raters."""
    rows = []
    for condition in CONDITIONS:
        for track, values_of, measures in track_values:
            for measure in measures:
                for model in MODELS:
                    family = FAMILY_RATER.get(model)
                    if family is None:
                        continue
                    others = tuple(r for r in RATERS if r != family)
                    gaps = {}
                    for name, raters in (("own", (family,)), ("others", others)):
                        llm = np.array([values_of((model, condition, a), raters)[measure] for a in ids])
                        human = np.array([values_of(("human", "", a), raters)[measure] for a in ids])
                        gaps[name] = llm - human
                    row = {"condition": condition, "track": track, "measure": measure, "model": model,
                           "family_rater": family, "diff_under_family_rater": float(gaps["own"].mean()),
                           "diff_under_other_raters": float(gaps["others"].mean())}
                    test = tester.difference(gaps["own"] - gaps["others"])
                    row.update({"family_minus_others": test["mean_diff"], "ci_low": test["ci_low"],
                                "ci_high": test["ci_high"], "t": test["t"], "p_t": test["p_t"]})
                    rows.append(row)
    return rows


def summary_text(distance, emotion, own):
    label = {"gpt54": "GPT-5.4", "opus47": "Opus 4.7", "sonnet46": "Sonnet 4.6",
             "gemini31": "Gemini 3.1 Pro", "deepseek": "DeepSeek-V3.2", "qwen3max": "Qwen3-Max"}
    lines = ["# Human-LLM comparisons with raters outside the model's family", "",
             "Cells give the mean per-reference difference, LLM minus human, with the rank among the six LLMs "
             "in parentheses (1 = largest difference); * marks q < 0.05. The human article is scored by the "
             "same raters as the LLM article. Gemini 3.1 Pro and Qwen3-Max have no family rater, so their two "
             "rows are identical. Definitions are in the script docstring.", ""]
    for condition in CONDITIONS:
        lines.extend(("## %s" % condition, ""))
        for title, rows, measures in (("Reader distance", distance, DISTANCE_MEASURES),
                                      ("Emotion dynamics", emotion, EMOTION_MEASURES)):
            lines.extend(("### %s" % title, "",
                          "| Measure | Raters | " + " | ".join(label[m] for m in MODELS) + " | Significant |",
                          "|---|---|" + "---:|" * 7))
            for measure in measures:
                for set_name in ("all_raters", "outside_family"):
                    block = [r for r in rows if (r["condition"], r["rater_set"], r["measure"])
                             == (condition, set_name, measure)]
                    cells = ["%+.3f%s (%d)" % (r["mean_diff"], "*" if r["q_t"] != "" and r["q_t"] < ALPHA else "",
                                               r["rank_by_mean_diff"]) for r in block]
                    lines.append("| %s | %s | %s | %d / 6 |" % (
                        measure, set_name, " | ".join(cells),
                        sum(r["q_t"] != "" and r["q_t"] < ALPHA for r in block)))
            lines.append("")
        lines.extend(("### Family rater alone against the other two raters", "",
                      "Difference from human under the family rater minus the difference under the other two "
                      "raters, with its 95% interval.", "",
                      "| Measure | " + " | ".join(label[m] for m in MODELS if m in FAMILY_RATER) + " |",
                      "|---|" + "---:|" * len(FAMILY_RATER)))
        for measure in DISTANCE_MEASURES + EMOTION_MEASURES:
            block = [r for r in own if r["condition"] == condition and r["measure"] == measure]
            lines.append("| %s | %s |" % (measure, " | ".join(
                "%+.3f [%+.3f, %+.3f]" % (r["family_minus_others"], r["ci_low"], r["ci_high"]) for r in block)))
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

    scores, distance_gap = load_distance()
    categories, arousal = load_emotion()
    ids = sorted({key[2] for key in scores})
    require(len(ids) == 90, "Expected 90 references")
    entropy_gap, peak_gap = verify_emotion(ids, categories, arousal)

    distance_cache, emotion_cache = {}, {}

    def distance_of(key, raters):
        if (key, raters) not in distance_cache:
            distance_cache[(key, raters)] = distance_values(scores, key, raters)
        return distance_cache[(key, raters)]

    def emotion_of(key, raters):
        if (key, raters) not in emotion_cache:
            emotion_cache[(key, raters)] = emotion_values(categories, arousal, key, raters)
        return emotion_cache[(key, raters)]

    tester = Tester()
    distance = check_rows(tester, ids, distance_of, DISTANCE_MEASURES)
    emotion = check_rows(tester, ids, emotion_of, EMOTION_MEASURES)
    own = own_rater_rows(tester, ids, (("distance", distance_of, DISTANCE_MEASURES),
                                       ("emotion_dynamics", emotion_of, EMOTION_MEASURES)))
    require((len(distance), len(emotion), len(own)) == (120, 72, 64), "Unexpected output row counts")
    summary = summary_text(distance, emotion, own)
    require(input_hashes == {path: sha256(ROOT / path) for path in INPUTS},
            "An input changed while the analysis was running")
    require(script_hash == sha256(script), "The script changed while running")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.output_dir / "distance_checks.csv", distance)
    write_csv(args.output_dir / "emotion_checks.csv", emotion)
    write_csv(args.output_dir / "own_family_rater.csv", own)
    (args.output_dir / "summary.md").write_text(summary, encoding="utf-8")
    provenance = {
        "inputs": [{"path": path, "sha256": value} for path, value in input_hashes.items()],
        "script": {"path": script.relative_to(ROOT).as_posix(), "sha256": script_hash},
        "started_at_utc": started.isoformat(),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "verification": {"max_abs_difference_distance_vs_saved": distance_gap,
                         "max_abs_difference_entropy_vs_saved": entropy_gap,
                         "max_abs_difference_arousal_peak_position_vs_saved": peak_gap},
        "raters": list(RATERS),
        "family_rater": FAMILY_RATER,
        "rater_sets": {model: {name: list(raters) for name, raters in rater_sets(model).items()}
                       for model in MODELS},
        "rule": "the human article is scored by the same rater set as the LLM article it is compared with; "
                "rater scores are summed over the rater set on the integer scale of hundredths; the dominant "
                "category and the arousal peak take the first maximum",
        "tests": "scipy.stats.ttest_rel of per-reference differences against zero; "
                 "scipy.stats.false_discovery_control(method='bh') over the six LLMs of a measure, condition "
                 "and rater set",
        "bootstrap": "percentile 95% interval of the mean difference; reference articles resampled with "
                     "replacement; one shared index matrix",
        "seed": SEED, "n_resamples": N_RESAMPLES,
        "random_generator": "numpy.random.RandomState (MT19937)",
        "models": list(MODELS), "conditions": list(CONDITIONS), "reference_count": len(ids),
        "environment": {"python": platform.python_version(), "numpy": np.__version__,
                        "scipy": scipy.__version__, "platform": platform.platform()},
    }
    (args.output_dir / "_provenance.json").write_text(
        json.dumps(provenance, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("Wrote 120 distance checks, 72 emotion checks and 64 family-rater rows; 10000 article resamples.")


if __name__ == "__main__":
    main()
