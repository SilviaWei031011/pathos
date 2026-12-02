"""Sensitivity of the paired Human-vs-LLM tests to the two same-event pairs.

Two pairs of reference articles report the same event (DAA_002 and DAA_003; HEA_009 and
HEA_010). This script repeats the paired Skeleton-Only tests of
scripts/robustness/paired_tests.py with one article of each pair removed, together with the
LLM articles written from it, so that every comparison stays paired (n = 88 reference
articles), for the four possible choices of which member to remove.

Read-only inputs: the inputs of paired_tests.py (loaded with its own loader) and, for
verification only, results/robustness/paired_tests/{emotion_dynamics,distance_by_model,
distance_by_rater}.csv, whose values the full-corpus run of this script must reproduce.

Families (Benjamini-Hochberg within each family, as in paired_tests.py):
  emotion_dynamics   7 metrics x 6 LLMs, LLM article minus its reference article;
  distance_by_model  4 dimensions x 6 LLMs on three-rater means;
  distance_by_rater  4 dimensions x 3 raters, the mean of the six LLM articles written from
                     a reference minus that reference.
Each test is the paired t test (scipy.stats.ttest_rel) on per-reference differences; the
effect size is Cohen's d with the pooled SD of the two groups.

Outputs in results/robustness/same_event_paired/ (or --output-dir):
  cells.csv      one row per exclusion set, family and cell: n, means, Cohen's d, p, q;
  summary.csv    one row per exclusion set: number of significant emotion-dynamics contrasts,
                 cells whose decision at q = 0.05 differs from the full corpus, sign changes
                 of d, largest absolute change of d per track, and the number of distance
                 tests whose decision changes;
  summary.md, _provenance.json.
The first exclusion set (DAA_003, HEA_010) keeps the lower-numbered article of each pair.

Run: python3 -B scripts/robustness/same_event_paired.py
"""
import argparse
import csv
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import scipy
from scipy.stats import false_discovery_control, ttest_rel

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paired_tests as pt  # noqa: E402

ROOT = pt.ROOT
OUTPUT = ROOT / "results/robustness/same_event_paired"
SAVED = {"emotion_dynamics": "results/robustness/paired_tests/emotion_dynamics.csv",
         "distance_by_model": "results/robustness/paired_tests/distance_by_model.csv",
         "distance_by_rater": "results/robustness/paired_tests/distance_by_rater.csv"}
EXCLUSIONS = (("DAA_003", "HEA_010"), ("DAA_002", "HEA_010"), ("DAA_003", "HEA_009"), ("DAA_002", "HEA_009"))
CONDITION = "skeleton_only"
ALPHA = 0.05


def cell(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    pooled = np.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2)
    return {"n_pairs": len(a), "mean_first": float(a.mean()), "mean_second": float(b.mean()),
            "cohens_d": float((a.mean() - b.mean()) / pooled), "p_t": float(ttest_rel(a, b).pvalue)}


def with_q(rows):
    for row, q in zip(rows, false_discovery_control(np.array([r["p_t"] for r in rows]), method="bh")):
        row["q_t"] = float(q)
    return rows


def analyse(keep, human, llm, distance_human, distance_llm):
    """All Skeleton-Only cells for the reference articles selected by the boolean mask."""
    out = {}
    rows = []
    for m, model in enumerate(pt.MODELS):
        for measure in pt.METRICS:
            row = {"family": "emotion_dynamics", "unit": model, "measure": measure}
            row.update(cell(llm[CONDITION][measure][m][keep], human[measure][keep]))
            rows.append(row)
    out["emotion_dynamics"] = with_q(rows)

    rows = []
    for m, model in enumerate(pt.MODELS):
        for dim in pt.DIMENSIONS:
            a = np.mean([distance_llm[r][CONDITION][dim][m] for r in pt.RATERS], axis=0)[keep]
            b = np.mean([distance_human[r][dim] for r in pt.RATERS], axis=0)[keep]
            row = {"family": "distance_by_model", "unit": model, "measure": dim}
            row.update(cell(a, b))
            rows.append(row)
    out["distance_by_model"] = with_q(rows)

    rows = []
    for rater in pt.RATERS:
        for dim in pt.DIMENSIONS:
            a = distance_llm[rater][CONDITION][dim].mean(axis=0)[keep]
            row = {"family": "distance_by_rater", "unit": rater, "measure": dim}
            row.update(cell(a, distance_human[rater][dim][keep]))
            rows.append(row)
    out["distance_by_rater"] = with_q(rows)
    return out


def verify_full(full):
    """The full-corpus cells must equal the saved paired tests."""
    worst = 0.0
    for family, path in SAVED.items():
        saved = {}
        with (ROOT / path).open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                if row["condition"] != CONDITION:
                    continue
                unit = row.get("model") or row.get("rater")
                saved[(unit, row["measure"])] = row
        for row in full[family]:
            ref = saved[(row["unit"], row["measure"])]
            for key in ("cohens_d", "p_t", "q_t"):
                worst = max(worst, abs(row[key] - float(ref[key])))
    pt.require(worst < 1e-9, "Full-corpus cells differ from results/robustness/paired_tests (%.3g)" % worst)
    return worst


def compare(full, sub):
    def sig(rows):
        return [r["q_t"] < ALPHA for r in rows]
    ed_full, ed_sub = full["emotion_dynamics"], sub["emotion_dynamics"]
    crossing = [(a["unit"], a["measure"], a["q_t"], b["q_t"]) for a, b in zip(ed_full, ed_sub)
                if (a["q_t"] < ALPHA) != (b["q_t"] < ALPHA)]
    signs = [(a["unit"], a["measure"], a["cohens_d"], b["cohens_d"]) for a, b in zip(ed_full, ed_sub)
             if np.sign(a["cohens_d"]) != np.sign(b["cohens_d"])]
    dist_changes = sum(x != y for fam in ("distance_by_model", "distance_by_rater")
                       for x, y in zip(sig(full[fam]), sig(sub[fam])))
    return {"significant_emotion_dynamics": int(sum(sig(ed_sub))),
            "cells_crossing_q": len(crossing), "sign_changes": len(signs),
            "max_abs_delta_d_emotion": float(max(abs(a["cohens_d"] - b["cohens_d"]) for a, b in zip(ed_full, ed_sub))),
            "max_abs_delta_d_distance": float(max(abs(a["cohens_d"] - b["cohens_d"])
                                                  for a, b in zip(full["distance_by_model"], sub["distance_by_model"]))),
            "significant_distance_by_model": int(sum(sig(sub["distance_by_model"]))),
            "significant_distance_by_rater": int(sum(sig(sub["distance_by_rater"]))),
            "distance_tests_changing": int(dist_changes)}, crossing, signs


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    args = parser.parse_args()
    started = datetime.now(timezone.utc)
    ids, human, llm, distance_human, distance_llm = pt.load_inputs()
    index = {article: i for i, article in enumerate(ids)}

    everything = np.ones(90, bool)
    full = analyse(everything, human, llm, distance_human, distance_llm)
    gap = verify_full(full)
    full_summary = {"removed": "none", "n": 90, "significant_emotion_dynamics": int(sum(r["q_t"] < ALPHA for r in full["emotion_dynamics"])),
                    "cells_crossing_q": 0, "sign_changes": 0, "max_abs_delta_d_emotion": 0.0, "max_abs_delta_d_distance": 0.0,
                    "significant_distance_by_model": int(sum(r["q_t"] < ALPHA for r in full["distance_by_model"])),
                    "significant_distance_by_rater": int(sum(r["q_t"] < ALPHA for r in full["distance_by_rater"])),
                    "distance_tests_changing": 0}
    summaries, cells, notes = [full_summary], [], []
    for family, rows in full.items():
        cells += [dict(removed="none", **r) for r in rows]
    for removed in EXCLUSIONS:
        pt.require(all(r in index for r in removed), "Unknown reference article in %s" % (removed,))
        keep = everything.copy()
        keep[[index[r] for r in removed]] = False
        sub = analyse(keep, human, llm, distance_human, distance_llm)
        label = ", ".join(removed)
        summary, crossing, signs = compare(full, sub)
        summaries.append(dict(removed=label, n=int(keep.sum()), **summary))
        for family, rows in sub.items():
            cells += [dict(removed=label, **r) for r in rows]
        for unit, measure, q0, q1 in crossing:
            notes.append("- %s: %s, %s crosses q = 0.05 (q %.3f in the full corpus, %.3f here)." % (label, unit, measure, q0, q1))
        for unit, measure, d0, d1 in signs:
            notes.append("- %s: %s, %s changes sign (d %+.3f in the full corpus, %+.3f here)." % (label, unit, measure, d0, d1))

    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in (("summary.csv", summaries), ("cells.csv", cells)):
        with (args.output_dir / name).open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    lines = ["# Paired Human-vs-LLM tests with one article of each same-event pair removed", "",
             "Skeleton-Only. Each row removes the named reference articles and the LLM articles written from them. "
             "Significance is q < 0.05 after Benjamini-Hochberg correction within the family; d is Cohen's d.", "",
             "| Removed | n | Significant emotion-dynamics contrasts (of 42) | Cells crossing q = 0.05 | Sign changes | "
             "Max abs. change of d, emotion | Max abs. change of d, distance | Significant distance tests, by model (of 24) | "
             "by rater (of 12) | Distance tests changing |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for s in summaries:
        lines.append("| %s | %d | %d | %d | %d | %.3f | %.3f | %d | %d | %d |" % (
            s["removed"], s["n"], s["significant_emotion_dynamics"], s["cells_crossing_q"], s["sign_changes"],
            s["max_abs_delta_d_emotion"], s["max_abs_delta_d_distance"], s["significant_distance_by_model"],
            s["significant_distance_by_rater"], s["distance_tests_changing"]))
    lines += ["", "## Cells that change"] + (notes or ["- none"]) + [""]
    (args.output_dir / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    provenance = {"script": "scripts/robustness/same_event_paired.py", "script_sha256": pt.sha256(Path(__file__).resolve()),
                  "inputs": [{"path": p, "sha256": pt.sha256(ROOT / p)} for p in list(pt.INPUTS) + list(SAVED.values())],
                  "exclusion_sets": [list(e) for e in EXCLUSIONS], "condition": CONDITION,
                  "tests": "scipy.stats.ttest_rel on per-reference differences; Cohen's d with pooled SD",
                  "multiple_comparisons": "scipy.stats.false_discovery_control(method='bh') within family",
                  "max_abs_difference_from_paired_tests": gap,
                  "started_at_utc": started.isoformat(), "completed_at_utc": datetime.now(timezone.utc).isoformat(),
                  "environment": {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__}}
    (args.output_dir / "_provenance.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Wrote %d summary rows and %d cells; full-corpus difference from paired_tests %.2g." % (len(summaries), len(cells), gap))


if __name__ == "__main__":
    main()
