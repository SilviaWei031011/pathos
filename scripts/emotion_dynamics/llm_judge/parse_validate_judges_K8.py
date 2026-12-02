"""K=8 judge parse + validate.

Reads the new-run ledger at _runtime/logs/api_call_ledger.jsonl, filters on stage_subdir='stage2_K8' (a data-key value
inside the ledger, not a filename) and status='success', de-duplicates on
(segment_uid, task_id, judge_id, sample_idx) keeping the record with the
latest timestamp_utc, and writes 4 parsed CSVs to
results/emotion_dynamics/llm_judge/.

Validation per CSV:
  - row count == 9360
  - segment_uid is unique within the CSV
  - no null / NaN in any score column
  - all scores in [0, 1]

Ekman7 sum is reported as a diagnostic only — multi-label independent intensities
per prompts/emotion_dynamics/ekman7_prompt.md ("Probabilities need not sum to 1"),
so a hard sum-to-1 check would mass-fail by design.

Exit code 0 on full pass; 1 on any ERROR finding.
"""
from __future__ import annotations

import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, median


RELEASE_ROOT = Path(__file__).resolve().parents[3]
LLM_JUDGE_RESULTS = RELEASE_ROOT / "results" / "emotion_dynamics" / "llm_judge"
LEDGER_PATH = RELEASE_ROOT / "_runtime" / "logs" / "api_call_ledger.jsonl"
OUT_DIR = LLM_JUDGE_RESULTS

EXPECTED_ROW_COUNT = 9360
STAGE_SUBDIR = "stage2_K8"

VAD_KEYS = ["valence", "arousal", "dominance"]
EKMAN7_KEYS = ["anger", "disgust", "fear", "joy", "sadness", "surprise", "neutral"]

META_COLS = [
    "segment_uid",
    "article_uid",
    "source",
    "condition",
    "original_article_id",
    "segment_idx",
]


def load_success_records():
    """Yield ledger records filtered to stage2_K8 + status=success."""
    with LEDGER_PATH.open() as f:
        for line in f:
            r = json.loads(line)
            if r.get("stage_subdir") != STAGE_SUBDIR:
                continue
            if r.get("status") != "success":
                continue
            yield r


def dedup_latest(records):
    """De-dup on (segment_uid, task_id, judge_id, sample_idx).

    Keeps the record with the latest timestamp_utc (ISO-8601 strings sort
    lexicographically, which matches chronological order for UTC Zulu form).
    Returns (deduped_list, n_duplicates_dropped).
    """
    seen: dict[tuple, dict] = {}
    n_seen = 0
    for r in records:
        n_seen += 1
        key = (r["segment_uid"], r["task_id"], r["judge_id"], r["sample_idx"])
        prev = seen.get(key)
        if prev is None or r["timestamp_utc"] > prev["timestamp_utc"]:
            seen[key] = r
    return list(seen.values()), n_seen - len(seen)


def validate(rows, score_keys, csv_name):
    """Return list of (level, msg) findings."""
    findings = []

    if len(rows) != EXPECTED_ROW_COUNT:
        findings.append(
            ("ERROR", f"{csv_name}: row count {len(rows)} != {EXPECTED_ROW_COUNT}")
        )

    uids = [r["segment_uid"] for r in rows]
    n_uniq = len(set(uids))
    if n_uniq != len(rows):
        findings.append(
            ("ERROR", f"{csv_name}: duplicate segment_uids ({len(rows)} rows, {n_uniq} unique)")
        )

    n_null = 0
    n_out_of_range = 0
    for r in rows:
        pv = r.get("parsed_values") or {}
        for k in score_keys:
            v = pv.get(k)
            if v is None or (isinstance(v, float) and math.isnan(v)):
                n_null += 1
                continue
            try:
                fv = float(v)
            except (TypeError, ValueError):
                n_null += 1
                continue
            if not (0.0 <= fv <= 1.0):
                n_out_of_range += 1
    if n_null:
        findings.append(("ERROR", f"{csv_name}: {n_null} null/NaN values in score columns"))
    if n_out_of_range:
        findings.append(("ERROR", f"{csv_name}: {n_out_of_range} values outside [0, 1]"))

    return findings


def write_csv(rows, score_keys, out_path):
    """Write rows to CSV with META_COLS + score_keys, sorted by segment_uid for determinism."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    columns = META_COLS + score_keys
    rows_sorted = sorted(rows, key=lambda r: r["segment_uid"])
    with out_path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        for r in rows_sorted:
            out = {
                "segment_uid": r["segment_uid"],
                "article_uid": r["article_uid"],
                "source": r["source"],
                "condition": "" if r.get("condition") is None else r["condition"],
                "original_article_id": r["original_article_id"],
                "segment_idx": r["segment_idx"],
            }
            for k in score_keys:
                out[k] = r["parsed_values"][k]
            w.writerow(out)


def ekman7_sum_stats(rows):
    sums = [sum(r["parsed_values"][k] for k in EKMAN7_KEYS) for r in rows]
    sums.sort()
    n = len(sums)
    p05 = sums[int(n * 0.05)] if n else 0.0
    p95 = sums[int(n * 0.95)] if n else 0.0
    in_band = sum(1 for s in sums if 0.9 <= s <= 1.1)
    return {
        "n": n,
        "min": min(sums) if sums else 0.0,
        "p05": p05,
        "median": median(sums) if sums else 0.0,
        "mean": mean(sums) if sums else 0.0,
        "p95": p95,
        "max": max(sums) if sums else 0.0,
        "n_in_0_9_to_1_1": in_band,
        "pct_in_0_9_to_1_1": (in_band / n * 100) if n else 0.0,
    }


def main() -> int:
    print(f"Reading ledger: {LEDGER_PATH}")
    raw = list(load_success_records())
    print(f"  stage2_K8 success records: {len(raw)}")

    deduped, n_dups = dedup_latest(raw)
    print(f"  after dedup on (segment_uid, task_id, judge_id, sample_idx): {len(deduped)}")
    print(f"  duplicate records dropped (kept latest by timestamp_utc): {n_dups}")

    groups = defaultdict(list)
    for r in deduped:
        groups[(r["judge_id"], r["task_id"])].append(r)

    plan = [
        ("gpt54",    "vad",    VAD_KEYS,    "gpt54_vad_K8.csv"),
        ("gpt54",    "ekman7", EKMAN7_KEYS, "gpt54_ekman7_K8.csv"),
        ("sonnet46", "vad",    VAD_KEYS,    "sonnet46_vad_K8.csv"),
        ("sonnet46", "ekman7", EKMAN7_KEYS, "sonnet46_ekman7_K8.csv"),
    ]

    all_findings: list[tuple[str, str]] = []
    print()
    print("Writing CSVs:")
    for judge_id, task_id, keys, fname in plan:
        rows = groups[(judge_id, task_id)]
        out_path = OUT_DIR / fname
        write_csv(rows, keys, out_path)
        findings = validate(rows, keys, fname)
        all_findings.extend(findings)
        status = "OK" if not findings else "FINDINGS"
        print(f"  {fname}: {len(rows)} rows  [{status}]")
        for level, msg in findings:
            print(f"    [{level}] {msg}")

    print()
    print("Ekman7 per-row sum diagnostic (multi-label; no sum-to-1 expected):")
    for judge_id in ("gpt54", "sonnet46"):
        s = ekman7_sum_stats(groups[(judge_id, "ekman7")])
        print(
            f"  {judge_id}_ekman7: n={s['n']}, "
            f"min={s['min']:.3f}, p05={s['p05']:.3f}, median={s['median']:.3f}, "
            f"mean={s['mean']:.3f}, p95={s['p95']:.3f}, max={s['max']:.3f}, "
            f"rows in [0.9,1.1]={s['n_in_0_9_to_1_1']} "
            f"({s['pct_in_0_9_to_1_1']:.1f}%)"
        )

    print()
    if all_findings:
        print(f"RESULT: {len(all_findings)} validation finding(s).")
        return 1
    print("RESULT: all 4 CSVs passed validation.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
