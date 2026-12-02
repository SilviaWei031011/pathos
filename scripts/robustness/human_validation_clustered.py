#!/usr/bin/env python3
"""Agreement of the human validation judgments with the machine scores, with tasks
and annotators as the units.

Read-only inputs (paths relative to the repository root):
  human_validation/responses_P01-P07.csv: one row per participant,
    task and judgment, with agrees_with_expected (1/0) for directional judgments;
  human_validation/task_mapping.csv: pair type of each task;
  human_validation/recomputed/summary_by_study_recomputed.csv: saved judgment-level
    counts, used only to verify that this script reads the same judgments.

A directional judgment is one with a machine-scored direction (expected_canonical
not blank); AI-impression items and machine ties carry none and are left out.
Judgments are nested in tasks (four annotators per task; four dimensions per task in
Studies 1 and 2) and in annotators (seven, with unequal numbers of tasks), so they
are not independent. For each study, pair type and judgment the script reports:

  judgment level   agreeing judgments over all directional judgments;
  task level       the agreement share of each task over its judgments; the number of
                   tasks above, below and at one half; the exact two-sided sign test
                   on the tasks away from one half (scipy.stats.binomtest) and the
                   exact two-sided Wilcoxon signed-rank test of the task shares
                   against one half (tasks at one half dropped, mid-ranks for tied
                   shares, null distribution enumerated over all sign assignments);
  annotator level  the agreement share of each annotator, with its range;
  interval         a 95% percentile interval for the judgment-level share from a
                   two-way cluster bootstrap that resamples tasks and annotators
                   with replacement (10,000 resamples, seed 20261128).

Studies are numbered as in the annotation instrument: 1 reader distance (RDP),
2 SIP ablation (SIP), 3 arousal region (ARP), 4 dominant-emotion variety (EDG).
CSV values retain full floating-point precision; summary values are rounded.

Outputs in results/robustness/human_validation_clustered/ (or --output-dir):
  study_summary.csv, task_level.csv, annotator_level.csv, summary.md,
  _provenance.json.

Run: python3 -B scripts/robustness/human_validation_clustered.py
"""

import argparse
import csv
import hashlib
import json
import platform
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

import numpy as np
import scipy
from scipy.stats import binomtest


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "results/robustness/human_validation_clustered"
RESPONSES = "human_validation/responses_P01-P07.csv"
MAPPING = "human_validation/task_mapping.csv"
SAVED = "human_validation/recomputed/summary_by_study_recomputed.csv"
INPUTS = (RESPONSES, MAPPING, SAVED)
STUDIES = {"1": "RDP", "2": "SIP", "3": "ARP", "4": "EDG"}
DIMENSIONS = ("D1", "D2", "D3", "D4")
ALL = "all"
SEED = 20261128
N_RESAMPLES = 10000


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(relative_path, required):
    with (ROOT / relative_path).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        require(set(required) <= set(reader.fieldnames or ()), "Missing columns: " + relative_path)
        return list(reader)


def load_judgments():
    pair_type = {}
    for row in read_csv(MAPPING, ("experiment_id", "task_id", "pair_type")):
        previous = pair_type.setdefault(row["task_id"], row["pair_type"])
        require(previous == row["pair_type"], "Conflicting pair types for " + row["task_id"])
    judgments = []
    for row in read_csv(RESPONSES, ("participant", "experiment", "task_id", "judgment",
                                    "expected_canonical", "agrees_with_expected")):
        if row["expected_canonical"] == "":
            require(row["agrees_with_expected"] == "", "Agreement recorded without a direction")
            continue
        require(row["judgment"] != "ai_impression", "AI-impression items carry no direction")
        require(row["agrees_with_expected"] in ("0", "1"), "Unexpected agreement value")
        judgments.append({"study": row["experiment"], "task": row["task_id"],
                          "pair_type": pair_type[row["task_id"]], "judgment": row["judgment"],
                          "participant": row["participant"], "agree": int(row["agrees_with_expected"])})
    require(len(judgments) == 1236, "Expected 1,236 directional judgments")
    return judgments


def scopes(judgments):
    """Yield (study, pair type, judgment, rows) for every reported scope."""
    for study in sorted(STUDIES):
        rows = [j for j in judgments if j["study"] == study]
        pair_types = sorted({j["pair_type"] for j in rows})
        dims = [d for d in DIMENSIONS if any(j["judgment"] == d for j in rows)]
        for pair in ([ALL] + pair_types if len(pair_types) > 1 else [ALL]):
            sub = rows if pair == ALL else [j for j in rows if j["pair_type"] == pair]
            yield study, pair, ALL, sub
            for dimension in dims:
                yield study, pair, dimension, [j for j in sub if j["judgment"] == dimension]


def signed_rank_exact_p(agree_n, total_n):
    """Exact two-sided Wilcoxon signed-rank p-value of task shares against one half.

    Shares are compared as exact fractions, so equal distances from one half are
    ranked as ties. Tasks at one half are dropped and tied distances receive
    mid-ranks. The null distribution of the sum of positive ranks is counted over
    all sign assignments of the observed ranks, and the p-value is twice the
    smaller tail, capped at one.
    """
    centred = [Fraction(int(a), int(n)) - Fraction(1, 2) for a, n in zip(agree_n, total_n)]
    centred = [c for c in centred if c != 0]
    n = len(centred)
    if n == 0:
        return float("nan")
    magnitudes = sorted(abs(c) for c in centred)
    doubled_rank = {}
    start = 0
    while start < n:
        stop = start
        while stop + 1 < n and magnitudes[stop + 1] == magnitudes[start]:
            stop += 1
        doubled_rank[magnitudes[start]] = (start + 1) + (stop + 1)
        start = stop + 1
    ranks = [doubled_rank[abs(c)] for c in centred]
    counts = [0] * (sum(ranks) + 1)
    counts[0] = 1
    reached = 0
    for rank in ranks:
        for total in range(reached, -1, -1):
            if counts[total]:
                counts[total + rank] += counts[total]
        reached += rank
    positive = sum(rank for rank, c in zip(ranks, centred) if c > 0)
    tail = min(sum(counts[:positive + 1]), sum(counts[positive:]))
    return min(1.0, 2 * tail / 2 ** n)


def summarize(rows, indices_task, indices_annotator):
    tasks = sorted({j["task"] for j in rows})
    annotators = sorted({j["participant"] for j in rows})
    t_index = {t: i for i, t in enumerate(tasks)}
    a_index = {a: i for i, a in enumerate(annotators)}
    agree = np.zeros((len(tasks), len(annotators)))
    count = np.zeros((len(tasks), len(annotators)))
    for j in rows:
        agree[t_index[j["task"]], a_index[j["participant"]]] += j["agree"]
        count[t_index[j["task"]], a_index[j["participant"]]] += 1
    task_share = agree.sum(axis=1) / count.sum(axis=1)
    annotator_share = agree.sum(axis=0) / count.sum(axis=0)
    above, below = int((task_share > 0.5).sum()), int((task_share < 0.5).sum())
    sign_p = float(binomtest(above, above + below, 0.5, alternative="two-sided").pvalue)
    wilcoxon_p = signed_rank_exact_p(agree.sum(axis=1), count.sum(axis=1))
    ti = indices_task[:, :len(tasks)] % len(tasks)
    ai = indices_annotator[:, :len(annotators)] % len(annotators)
    shares = np.full(N_RESAMPLES, np.nan)
    for b in range(N_RESAMPLES):
        c = count[np.ix_(ti[b], ai[b])].sum()
        if c > 0:
            shares[b] = agree[np.ix_(ti[b], ai[b])].sum() / c
    valid = int(np.isfinite(shares).sum())
    low, high = np.nanpercentile(shares, [2.5, 97.5], method="linear")
    summary = {"n_tasks": len(tasks), "n_annotators": len(annotators),
               "n_judgments": int(count.sum()), "agree_n": int(agree.sum()),
               "agree_share": float(agree.sum() / count.sum()),
               "task_share_mean": float(task_share.mean()),
               "tasks_above_half": above, "tasks_below_half": below,
               "tasks_at_half": int((task_share == 0.5).sum()),
               "sign_test_p": sign_p, "wilcoxon_p": wilcoxon_p,
               "annotator_share_min": float(annotator_share.min()),
               "annotator_share_max": float(annotator_share.max()),
               "annotators_above_half": int((annotator_share > 0.5).sum()),
               "bootstrap_ci_low": float(low), "bootstrap_ci_high": float(high),
               "bootstrap_valid_resamples": valid}
    per_task = [(t, int(count[t_index[t]].sum()), int(agree[t_index[t]].sum()),
                 float(task_share[t_index[t]])) for t in tasks]
    per_annotator = [(a, int((count[:, a_index[a]] > 0).sum()), int(count[:, a_index[a]].sum()),
                      int(agree[:, a_index[a]].sum()), float(annotator_share[a_index[a]]))
                     for a in annotators]
    return summary, per_task, per_annotator


def verify_against_saved(summaries):
    """Judgment-level counts must equal the saved analysis."""
    saved = {(row["study"], row["judgment"], row["pair_type"]): (int(row["n_judgments"]), int(row["agree_n"]))
             for row in read_csv(SAVED, ("study", "judgment", "pair_type", "n_judgments", "agree_n"))}
    checked = 0
    for row in summaries:
        code = STUDIES[row["study"]]
        judgment = row["judgment"]
        if judgment == ALL:
            judgment = {"RDP": "D1-D4", "SIP": "D1-D4", "ARP": "higher_arousal", "EDG": "richer_emotion"}[code]
        pair = row["pair_type"]
        if pair == ALL and code in ("SIP", "ARP"):
            pair = {"SIP": "so_sip", "ARP": ALL}[code]
        key = (code, judgment, pair)
        if key in saved:
            require(saved[key] == (row["n_judgments"], row["agree_n"]),
                    "Judgment counts differ from the saved analysis: " + str(key))
            checked += 1
    require(checked >= 20, "Too few scopes matched the saved analysis")
    return checked


def summary_text(summaries):
    name = {"1": "Study 1 (reader distance)", "2": "Study 2 (SIP ablation)",
            "3": "Study 3 (arousal region)", "4": "Study 4 (dominant-emotion variety)"}
    lines = ["# Human validation with tasks and annotators as the units", "",
             "Agreement is the share of directional judgments that choose the side the machine scores "
             "indicate. The task-level tests use one agreement share per task, and the Wilcoxon "
             "signed-rank test is exact; the interval is a 95% "
             "percentile interval from a two-way cluster bootstrap over tasks and annotators "
             "(10,000 resamples, seed 20261128).", "",
             "| Study | Pair type | Judgment | Judgments agreeing | Tasks above / below / at one half | "
             "Sign test p | Wilcoxon p | Annotator range | Bootstrap 95% interval |",
             "|---|---|---|---:|---:|---:|---:|---:|---:|"]
    for row in summaries:
        lines.append("| %s | %s | %s | %d / %d (%.1f%%) | %d / %d / %d | %.2g | %.2g | %.2f--%.2f | [%.3f, %.3f] |" % (
            name[row["study"]], row["pair_type"], row["judgment"], row["agree_n"], row["n_judgments"],
            100 * row["agree_share"], row["tasks_above_half"], row["tasks_below_half"],
            row["tasks_at_half"], row["sign_test_p"], row["wilcoxon_p"],
            row["annotator_share_min"], row["annotator_share_max"],
            row["bootstrap_ci_low"], row["bootstrap_ci_high"]))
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

    judgments = load_judgments()
    rng = np.random.RandomState(SEED)
    max_tasks = len({j["task"] for j in judgments})
    max_annotators = len({j["participant"] for j in judgments})
    # One shared set of draws; each scope maps them onto its own tasks and annotators.
    indices_task = rng.randint(0, 2 ** 31 - 1, size=(N_RESAMPLES, max_tasks))
    indices_annotator = rng.randint(0, 2 ** 31 - 1, size=(N_RESAMPLES, max_annotators))

    summaries, task_rows, annotator_rows = [], [], []
    for study, pair, judgment, rows in scopes(judgments):
        summary, per_task, per_annotator = summarize(rows, indices_task, indices_annotator)
        head = {"study": study, "study_code": STUDIES[study], "pair_type": pair, "judgment": judgment}
        summaries.append(dict(head, **summary))
        if judgment == ALL:
            for task, n, agree_n, share in per_task:
                if pair == ALL:
                    task_rows.append({"study": study, "study_code": STUDIES[study], "task_id": task,
                                      "n_judgments": n, "agree_n": agree_n, "agree_share": share})
            for annotator, n_tasks, n, agree_n, share in per_annotator:
                annotator_rows.append(dict(head, participant=annotator, n_tasks=n_tasks,
                                           n_judgments=n, agree_n=agree_n, agree_share=share))
    checked = verify_against_saved(summaries)
    require(len(task_rows) == 112, "Expected 112 tasks")
    text = summary_text(summaries)
    require(input_hashes == {path: sha256(ROOT / path) for path in INPUTS},
            "An input changed while the analysis was running")
    require(script_hash == sha256(script), "The script changed while running")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.output_dir / "study_summary.csv", summaries)
    write_csv(args.output_dir / "task_level.csv", task_rows)
    write_csv(args.output_dir / "annotator_level.csv", annotator_rows)
    (args.output_dir / "summary.md").write_text(text, encoding="utf-8")
    provenance = {
        "inputs": [{"path": path, "sha256": value} for path, value in input_hashes.items()],
        "script": {"path": script.relative_to(ROOT).as_posix(), "sha256": script_hash},
        "started_at_utc": started.isoformat(),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "directional_judgments": len(judgments),
        "scopes_verified_against_saved_counts": checked,
        "task_level": "one agreement share per task over its directional judgments; exact two-sided "
                      "sign test on tasks away from one half (scipy.stats.binomtest); exact "
                      "two-sided Wilcoxon signed-rank test of task shares against one half "
                      "(tasks at one half dropped, mid-ranks for ties, all sign assignments)",
        "bootstrap": "two-way cluster bootstrap: tasks and annotators resampled with replacement and "
                     "crossed; judgment-level share recomputed; percentile 95% interval with linear "
                     "2.5th/97.5th percentiles; resamples without any judgment are left out",
        "seed": SEED, "n_resamples": N_RESAMPLES,
        "random_generator": "numpy.random.RandomState (MT19937)",
        "environment": {"python": platform.python_version(), "numpy": np.__version__,
                        "scipy": scipy.__version__, "platform": platform.platform()},
    }
    (args.output_dir / "_provenance.json").write_text(
        json.dumps(provenance, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("Wrote %d summary rows, %d task rows and %d annotator rows; %d directional judgments; "
          "10000 two-way resamples." % (len(summaries), len(task_rows), len(annotator_rows), len(judgments)))


if __name__ == "__main__":
    main()
