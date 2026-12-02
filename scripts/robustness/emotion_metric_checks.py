#!/usr/bin/env python3
"""Checks on dominant-emotion entropy and arousal peak position.

Read-only inputs (paths relative to the repository root):
  results/emotion_dynamics/llm_judge/consensus_ekman7_K8.csv: consensus scores of the
    seven categories for each of the 9,360 segments;
  results/emotion_dynamics/llm_judge/consensus_vad_K8.csv: consensus arousal per segment;
  results/emotion_dynamics/llm_judge/by_source_headline_K8.csv and
  results/emotion_dynamics/cross_method/article_metrics/K8_{full,human}_corpus/
    emotion_dynamics_article_level_K8.csv: saved entropy and arousal peak position,
    used only to verify that the values recomputed here are the same.

Part A (dominant-emotion entropy). The dominant category of a segment is the category
with the highest consensus score, and entropy is the Shannon entropy (bits) of the
eight dominant categories of an article. The script reports
  - the distribution of dominant categories per source;
  - the margin between the two highest category scores of a segment, with the share
    of segments below 0.02, 0.05 and 0.10;
  - entropy recomputed after every segment whose margin is below a threshold takes the
    most frequent dominant category among the article's segments at or above the
    threshold (the article's most frequent category if none is), so that a label that
    rests on a small margin cannot add a category;
  - the number of distinct dominant categories, the number of distinct categories other
    than neutral, the number of neutral-dominant segments, and the entropy of the
    non-neutral dominant categories of an article (0 when it has none).

Part B (arousal peak position). The peak is the first segment with the highest
consensus arousal. The script reports
  - the mean arousal of each segment and the share of articles peaking in each segment
    per source, with a chi-square test of each peak distribution against uniform;
  - whether the peak falls in the first segment, the first two or the last two segments;
  - peak prominence (the highest segment minus the mean of the other seven);
  - the slope of arousal on segment index (ordinary least squares, per segment),
    computed in integer arithmetic from the four-decimal scores so that equal slopes
    are exactly equal;
  - the arousal-weighted centre of mass of segment position, with raw arousal as the
    weight and with arousal above the article minimum as the weight (positions k/8).

Every measure is compared between each LLM and the human corpus on per-reference
differences (n = 90): paired t test, Wilcoxon signed-rank test (zero_method="wilcox"),
d_z, and a 95% percentile bootstrap interval of the mean difference from 10,000
resamples of reference articles (seed 20261128; one shared set of resample indices).
Benjamini-Hochberg correction is applied over the six LLMs within a measure and
condition. Both generation conditions are reported.
CSV values retain full floating-point precision; summary values are rounded.

Outputs in results/robustness/emotion_metric_checks/ (or --output-dir):
  dominant_labels.csv, label_margins.csv, entropy_checks.csv, arousal_by_segment.csv,
  peak_distribution.csv, arousal_checks.csv, summary.md, _provenance.json.
Output model keys: gpt54, opus47, sonnet46, gemini31, deepseek, qwen3max.

Run: python3 -B scripts/robustness/emotion_metric_checks.py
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
from scipy.stats import chisquare, false_discovery_control, ttest_rel, wilcoxon


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "results/robustness/emotion_metric_checks"
EKMAN = "results/emotion_dynamics/llm_judge/consensus_ekman7_K8.csv"
VAD = "results/emotion_dynamics/llm_judge/consensus_vad_K8.csv"
HEADLINE = "results/emotion_dynamics/llm_judge/by_source_headline_K8.csv"
ARC_LLM = "results/emotion_dynamics/cross_method/article_metrics/K8_full_corpus/emotion_dynamics_article_level_K8.csv"
ARC_HUMAN = "results/emotion_dynamics/cross_method/article_metrics/K8_human_corpus/emotion_dynamics_article_level_K8.csv"
INPUTS = (EKMAN, VAD, HEADLINE, ARC_LLM, ARC_HUMAN)
MODELS = ("gpt54", "opus47", "sonnet46", "gemini31", "deepseek", "qwen3max")
ARC_KEYS = {"gpt54": "gpt54", "opus47": "opus47", "sonnet46": "sonnet46",
            "gemini31pro": "gemini31", "deepseek_v3_2": "deepseek", "qwen3_max": "qwen3max"}
CONDITIONS = ("skeleton_only", "skeleton_plus_sip")
EKMAN7 = ("anger", "disgust", "fear", "joy", "sadness", "surprise", "neutral")
NEUTRAL = EKMAN7.index("neutral")
THRESHOLDS = (0.02, 0.05, 0.10)
ENTROPY_MEASURES = ("entropy",) + tuple("entropy_margin_%.2f" % t for t in THRESHOLDS) + (
    "distinct_categories", "distinct_nonneutral_categories", "neutral_segments", "entropy_nonneutral")
AROUSAL_MEASURES = ("peak_position", "peak_in_first_segment", "peak_in_first_two_segments",
                    "peak_in_last_two_segments", "peak_prominence", "slope", "centre_of_mass",
                    "centre_of_mass_above_minimum")
POSITIONS = np.arange(1, 9, dtype=float)
SLOPE_WEIGHTS = np.arange(-7, 8, 2)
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


def entropy_bits(labels):
    if len(labels) == 0:
        return 0.0
    counts = np.bincount(labels, minlength=7).astype(float)
    p = counts[counts > 0] / counts.sum()
    return float(-(p * np.log2(p)).sum()) + 0.0


def load_segments():
    """Return per-article arrays: category scores (8 x 7) and arousal (8)."""
    scores, arousal = {}, {}
    for row in read_csv(EKMAN, ("source", "condition", "original_article_id", "segment_idx") + EKMAN7, 9360):
        key = (row["source"], row["condition"] if row["source"] != "human" else "", row["original_article_id"])
        scores.setdefault(key, np.full((8, 7), np.nan))[int(row["segment_idx"]) - 1] = [
            float(row[c]) for c in EKMAN7]
    for row in read_csv(VAD, ("source", "condition", "original_article_id", "segment_idx", "arousal"), 9360):
        key = (row["source"], row["condition"] if row["source"] != "human" else "", row["original_article_id"])
        arousal.setdefault(key, np.full(8, np.nan))[int(row["segment_idx"]) - 1] = float(row["arousal"])
    require(len(scores) == 1170 and set(scores) == set(arousal), "Expected 1,170 articles in both files")
    require(all(np.isfinite(a).all() for a in scores.values()) and
            all(np.isfinite(a).all() for a in arousal.values()), "Missing segment values")
    return scores, arousal


def entropy_measures(block):
    labels = block.argmax(axis=1)
    ordered = np.sort(block, axis=1)
    margin = ordered[:, -1] - ordered[:, -2]
    out = {"entropy": entropy_bits(labels)}
    for threshold in THRESHOLDS:
        confident = labels[margin >= threshold]
        mode = np.bincount(confident if len(confident) else labels, minlength=7).argmax()
        out["entropy_margin_%.2f" % threshold] = entropy_bits(np.where(margin >= threshold, labels, mode))
    out["distinct_categories"] = float(len(set(labels.tolist())))
    out["distinct_nonneutral_categories"] = float(len(set(labels.tolist()) - {NEUTRAL}))
    out["neutral_segments"] = float((labels == NEUTRAL).sum())
    out["entropy_nonneutral"] = entropy_bits(labels[labels != NEUTRAL])
    return out, labels, margin


def slope(a):
    """OLS slope on segment index 1..8: sum((2k - 9) * a_k) / 84, with a_k in units of 0.0001."""
    scaled = np.rint(a * 10000).astype(np.int64)
    require(np.abs(a * 10000 - scaled).max() < 1e-6, "Arousal scores are expected to have four decimals")
    return int((SLOPE_WEIGHTS * scaled).sum()) / 840000.0


def arousal_measures(a):
    peak = int(a.argmax())
    weights = a - a.min()
    return {"peak_position": (peak + 1) / 8.0,
            "peak_in_first_segment": float(peak == 0),
            "peak_in_first_two_segments": float(peak <= 1),
            "peak_in_last_two_segments": float(peak >= 6),
            "peak_prominence": float(a.max() - np.delete(a, peak).mean()),
            "slope": slope(a),
            "centre_of_mass": float((POSITIONS * a).sum() / a.sum() / 8.0),
            "centre_of_mass_above_minimum": float((POSITIONS * weights).sum() / weights.sum() / 8.0)
            if weights.sum() > 0 else float(POSITIONS.mean() / 8.0)}, peak


def verify_against_saved(ids, values):
    """Recomputed entropy and arousal peak position must equal the saved article values."""
    index = {article: i for i, article in enumerate(ids)}
    worst_entropy, worst_peak = 0.0, 0.0
    for row in read_csv(HEADLINE, ("article_uid", "source", "condition", "emotional_entropy"), 1170):
        source = row["source"]
        key = (source, "" if source == "human" else row["condition"])
        i = index[row["article_uid"].split("__")[-1]]
        worst_entropy = max(worst_entropy, abs(values[key]["entropy"][i] - float(row["emotional_entropy"])))
    for path, n in ((ARC_HUMAN, 90), (ARC_LLM, 1080)):
        for row in read_csv(path, ("article_id", "source", "condition", "peak_position_A"), n):
            source = "human" if row["source"] == "human" else ARC_KEYS[row["source"]]
            key = (source, "" if source == "human" else row["condition"])
            worst_peak = max(worst_peak, abs(values[key]["peak_position"][index[row["article_id"]]]
                                             - float(row["peak_position_A"])))
    require(worst_entropy < 1e-6, "Recomputed entropy differs from by_source_headline_K8.csv")
    require(worst_peak < 1e-9, "Recomputed arousal peak position differs from the saved article metrics")
    return worst_entropy, worst_peak


class Tester:
    def __init__(self):
        rng = np.random.RandomState(SEED)
        self.indices = rng.randint(0, 90, size=(N_RESAMPLES, 90))

    def paired(self, a, b):
        d = a - b
        sd = d.std(ddof=1)
        out = {"n_pairs": len(d), "mean_llm": float(a.mean()), "mean_human": float(b.mean()),
               "mean_diff": float(d.mean())}
        low, high = np.percentile(d[self.indices].mean(axis=1), [2.5, 97.5], method="linear")
        out.update({"ci_low": float(low), "ci_high": float(high),
                    "n_positive": int((d > 0).sum()), "n_negative": int((d < 0).sum())})
        if sd == 0:
            out.update({"dz": "", "t": "", "p_t": "", "p_w": ""})
            return out
        t = ttest_rel(a, b)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            w = wilcoxon(d, zero_method="wilcox", alternative="two-sided")
        out.update({"dz": float(d.mean() / sd), "t": float(t.statistic), "p_t": float(t.pvalue),
                    "p_w": float(w.pvalue)})
        return out


def add_q(rows):
    for key, target in (("p_t", "q_t"), ("p_w", "q_w")):
        valid = [row for row in rows if row[key] != ""]
        for row in rows:
            row[target] = ""
        if valid:
            adjusted = false_discovery_control(np.array([row[key] for row in valid], float), method="bh")
            for row, q in zip(valid, adjusted):
                row[target] = float(q)
    return rows


def check_rows(tester, values, measures):
    rows = []
    for condition in CONDITIONS:
        for measure in measures:
            block = []
            for model in MODELS:
                row = {"condition": condition, "measure": measure, "model": model}
                row.update(tester.paired(values[(model, condition)][measure], values[("human", "")][measure]))
                block.append(row)
            rows.extend(add_q(block))
    return rows


def summary_text(labels, margins, entropy, segments, peaks, arousal):
    label = {"human": "Human", "gpt54": "GPT-5.4", "opus47": "Opus 4.7", "sonnet46": "Sonnet 4.6",
             "gemini31": "Gemini 3.1 Pro", "deepseek": "DeepSeek-V3.2", "qwen3max": "Qwen3-Max"}
    lines = ["# Checks on dominant-emotion entropy and arousal peak position", "",
             "Each LLM is compared with the human corpus on per-reference differences (n = 90). Cells of "
             "the comparison tables give the LLM mean, d_z and the Benjamini-Hochberg q of the paired t "
             "test over the six LLMs of a measure; * marks q < 0.05. Definitions are in the script "
             "docstring.", ""]
    for condition in CONDITIONS:
        scope = lambda rows: [r for r in rows if r["condition"] in (condition, "")]
        lines.extend(("## %s" % condition, "", "### Dominant categories (share of segments)", "",
                      "| Source | " + " | ".join(EKMAN7) + " |", "|---|" + "---:|" * 7))
        for row in scope(labels):
            lines.append("| %s | %s |" % (label[row["source"]], " | ".join("%.3f" % row[c] for c in EKMAN7)))
        lines.extend(("", "### Margin between the two highest category scores of a segment", "",
                      "| Source | Median | Below 0.02 | Below 0.05 | Below 0.10 |", "|---|---:|---:|---:|---:|"))
        for row in scope(margins):
            lines.append("| %s | %.3f | %.3f | %.3f | %.3f |" % (
                label[row["source"]], row["median_margin"], row["share_below_0.02"],
                row["share_below_0.05"], row["share_below_0.10"]))
        for title, rows, measures in (("Entropy checks", entropy, ENTROPY_MEASURES),
                                      ("Arousal checks", arousal, AROUSAL_MEASURES)):
            lines.extend(("", "### %s" % title, "",
                          "| Measure | Human | " + " | ".join(label[m] for m in MODELS) + " | Significant |",
                          "|---|---:|" + "---:|" * 6 + "---:|"))
            for measure in measures:
                sub = [r for r in rows if r["condition"] == condition and r["measure"] == measure]
                cells = []
                for model in MODELS:
                    r = next(x for x in sub if x["model"] == model)
                    cells.append("%.3f" % r["mean_llm"] if r["dz"] == "" else "%.3f (%+.2f, q %.3f%s)" % (
                        r["mean_llm"], r["dz"], r["q_t"], "*" if r["q_t"] < ALPHA else ""))
                count = sum(1 for r in sub if r["q_t"] != "" and r["q_t"] < ALPHA)
                lines.append("| %s | %.3f | %s | %d of 6 |" % (measure, sub[0]["mean_human"],
                                                              " | ".join(cells), count))
        lines.extend(("", "### Mean arousal by segment", "",
                      "| Source | " + " | ".join("S%d" % k for k in range(1, 9)) + " |", "|---|" + "---:|" * 8))
        for row in scope(segments):
            lines.append("| %s | %s |" % (label[row["source"]],
                                          " | ".join("%.3f" % row["segment_%d" % k] for k in range(1, 9))))
        lines.extend(("", "### Share of articles with the arousal peak in each segment", "",
                      "| Source | " + " | ".join("S%d" % k for k in range(1, 9)) + " | Chi-square p vs. uniform |",
                      "|---|" + "---:|" * 9))
        for row in scope(peaks):
            lines.append("| %s | %s | %.2g |" % (label[row["source"]],
                                                " | ".join("%.3f" % row["segment_%d" % k] for k in range(1, 9)),
                                                row["chi_square_p"]))
        lines.append("")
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

    scores, arousal = load_segments()
    ids = sorted(article for source, _, article in scores if source == "human")
    require(len(ids) == 90, "Expected 90 reference articles")
    sources = [("human", "")] + [(model, condition) for condition in CONDITIONS for model in MODELS]
    values, labels, margins, segments, peaks = {}, [], [], [], []
    for source, condition in sources:
        per_measure = {m: np.zeros(90) for m in ENTROPY_MEASURES + AROUSAL_MEASURES}
        all_labels, all_margins, arcs, peak_counts = [], [], [], np.zeros(8)
        for i, article in enumerate(ids):
            key = (source, condition, article)
            e, lab, margin = entropy_measures(scores[key])
            a, peak = arousal_measures(arousal[key])
            for measure, value in list(e.items()) + list(a.items()):
                per_measure[measure][i] = value
            all_labels.append(lab)
            all_margins.append(margin)
            arcs.append(arousal[key])
            peak_counts[peak] += 1
        values[(source, condition)] = per_measure
        all_labels, all_margins = np.concatenate(all_labels), np.concatenate(all_margins)
        head = {"source": source, "condition": condition}
        row = dict(head, n_segments=len(all_labels))
        row.update({c: float((all_labels == k).mean()) for k, c in enumerate(EKMAN7)})
        labels.append(row)
        row = dict(head, n_segments=len(all_margins), median_margin=float(np.median(all_margins)))
        row.update({"share_below_%.2f" % t: float((all_margins < t).mean()) for t in THRESHOLDS})
        margins.append(row)
        mean_arc = np.mean(arcs, axis=0)
        segments.append(dict(head, **{"segment_%d" % (k + 1): float(mean_arc[k]) for k in range(8)}))
        test = chisquare(peak_counts)
        row = dict(head, n_articles=90, **{"segment_%d" % (k + 1): float(peak_counts[k] / 90) for k in range(8)})
        row.update({"chi_square": float(test.statistic), "chi_square_p": float(test.pvalue)})
        peaks.append(row)

    entropy_gap, peak_gap = verify_against_saved(ids, values)
    tester = Tester()
    entropy = check_rows(tester, values, ENTROPY_MEASURES)
    arousal_rows = check_rows(tester, values, AROUSAL_MEASURES)
    require((len(labels), len(margins), len(segments), len(peaks), len(entropy), len(arousal_rows))
            == (13, 13, 13, 13, 96, 96), "Unexpected output row counts")
    summary = summary_text(labels, margins, entropy, segments, peaks, arousal_rows)
    require(input_hashes == {path: sha256(ROOT / path) for path in INPUTS},
            "An input changed while the analysis was running")
    require(script_hash == sha256(script), "The script changed while running")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.output_dir / "dominant_labels.csv", labels)
    write_csv(args.output_dir / "label_margins.csv", margins)
    write_csv(args.output_dir / "entropy_checks.csv", entropy)
    write_csv(args.output_dir / "arousal_by_segment.csv", segments)
    write_csv(args.output_dir / "peak_distribution.csv", peaks)
    write_csv(args.output_dir / "arousal_checks.csv", arousal_rows)
    (args.output_dir / "summary.md").write_text(summary, encoding="utf-8")
    provenance = {
        "inputs": [{"path": path, "sha256": value} for path, value in input_hashes.items()],
        "script": {"path": script.relative_to(ROOT).as_posix(), "sha256": script_hash},
        "started_at_utc": started.isoformat(),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "verification": {"max_abs_difference_entropy_vs_saved": entropy_gap,
                         "max_abs_difference_arousal_peak_position_vs_saved": peak_gap},
        "margin_rule": "a segment whose top-two margin is below the threshold takes the most frequent "
                       "dominant category among the article's segments at or above the threshold; if "
                       "none is, the article's most frequent dominant category",
        "thresholds": list(THRESHOLDS),
        "arousal_measures": "peak = first segment with the highest arousal; prominence = peak minus the "
                            "mean of the other seven; slope = OLS slope on segment index 1..8, in integer "
                            "arithmetic from the four-decimal scores; centre of "
                            "mass = sum(k * w_k) / sum(w_k) / 8 with w = arousal or arousal minus the "
                            "article minimum",
        "tests": "scipy.stats.ttest_rel and scipy.stats.wilcoxon(zero_method='wilcox') on per-reference "
                 "differences; scipy.stats.false_discovery_control(method='bh') over the six LLMs of a "
                 "measure and condition; scipy.stats.chisquare of peak counts against uniform",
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
    print("Wrote 13 source rows in four tables, 96 entropy checks and 96 arousal checks; "
          "10000 article resamples.")


if __name__ == "__main__":
    main()
