#!/usr/bin/env python3
"""
Generation-evaluation aggregation and inter-rater agreement (IRR).

Reads released parsed judge JSONs under
results/generation_evaluation/per_article_judgments/{task}/judge_{judge}/
and emits:

  results/generation_evaluation/aggregates/aggregate_info_usage.csv
  results/generation_evaluation/aggregates/aggregate_fabrication.csv
  results/generation_evaluation/aggregates/aggregate_quotation.csv
  results/generation_evaluation/aggregates/aggregate_lead.csv
  results/generation_evaluation/aggregates/irr_summary.csv
  results/generation_evaluation/aggregates/irr_summary.md

Input and output paths use the release layout. Numerical aggregation is unchanged.

Per-task metrics (mean across 90 articles, broken out by model x condition):

  info_usage  : mean overall_faithfulness_0_to_100, mean share used_faithfully,
                mean share omitted
  fabrication : mean severity_0_to_100, fabrication_present rate, mean count
                of each category
  quotation   : preservation_rate = preserved_direct / sum(preserved, indirect,
                omitted, altered); mean invented count
  lead        : share hard-lead, mean quality_0_to_100, mean #5W1H present,
                matches_human_lead_type rate

IRR (dual-judge tasks only) per (model, condition):
  info_usage  : pearson + spearman + MAE on overall_faithfulness_0_to_100
  fabrication : pearson/spearman/MAE on severity_0_to_100; Cohen's kappa on
                fabrication_present (binary)
  quotation   : pearson/spearman/MAE on preservation_rate

Lead is Claude-only (single judge) — no IRR.
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from statistics import mean
from typing import Any, Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
INPUT_DIR = PROJECT_ROOT / "results" / "generation_evaluation" / "per_article_judgments"
MODULE3 = PROJECT_ROOT / "results" / "generation_evaluation" / "aggregates"

MODELS = ["gpt54", "gemini31"]
CONDITIONS = ["skeleton_only", "skeleton_plus_sip"]
KEYS = [(m, c) for m in MODELS for c in CONDITIONS]


# ------------------------------------------------------------- helpers

def load_parsed(task: str, judge: str) -> Dict[str, dict]:
    out: Dict[str, dict] = {}
    d = INPUT_DIR / task / f"judge_{judge}"
    if not d.exists():
        return out
    for p in sorted(d.glob("*.json")):
        try:
            payload = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if payload.get("_parse_error"):
            continue
        out[p.stem] = payload  # key: "<aid>__<model>__<cond>"
    return out


def pearson(xs: List[float], ys: List[float]) -> Optional[float]:
    if len(xs) < 2 or len(xs) != len(ys):
        return None
    mx, my = mean(xs), mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx2 = sum((x - mx) ** 2 for x in xs)
    dy2 = sum((y - my) ** 2 for y in ys)
    if dx2 == 0 or dy2 == 0:
        return None
    return num / math.sqrt(dx2 * dy2)


def rankdata(xs: List[float]) -> List[float]:
    n = len(xs)
    idxs = sorted(range(n), key=lambda i: xs[i])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and xs[idxs[j + 1]] == xs[idxs[i]]:
            j += 1
        avg_rank = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[idxs[k]] = avg_rank
        i = j + 1
    return ranks


def spearman(xs: List[float], ys: List[float]) -> Optional[float]:
    return pearson(rankdata(xs), rankdata(ys))


def mae(xs: List[float], ys: List[float]) -> Optional[float]:
    if not xs or len(xs) != len(ys):
        return None
    return sum(abs(x - y) for x, y in zip(xs, ys)) / len(xs)


def cohen_kappa(xs: List[int], ys: List[int]) -> Optional[float]:
    """Binary Cohen's kappa for 0/1-labeled lists."""
    n = len(xs)
    if n == 0 or len(ys) != n:
        return None
    agree = sum(1 for a, b in zip(xs, ys) if a == b) / n
    px1 = sum(xs) / n
    py1 = sum(ys) / n
    pe = px1 * py1 + (1 - px1) * (1 - py1)
    if pe == 1.0:
        return 1.0 if agree == 1.0 else 0.0
    return (agree - pe) / (1 - pe)


def split_key(k: str) -> Tuple[str, str, str]:
    aid, model, cond = k.split("__")
    return aid, model, cond


# ------------------------------------------------------------- info_usage

def extract_info_usage(p: dict) -> Optional[Dict[str, float]]:
    counts = p.get("counts") or {}
    total = sum(counts.get(k, 0) for k in
                ("used_faithfully", "used_modified", "omitted", "not_applicable"))
    if total == 0:
        return None
    return {
        "overall_faithfulness": float(p.get("overall_faithfulness_0_to_100", 0)),
        "share_used_faithfully": counts.get("used_faithfully", 0) / total,
        "share_used_modified": counts.get("used_modified", 0) / total,
        "share_omitted": counts.get("omitted", 0) / total,
        "n_elements": total,
    }


def aggregate_info_usage() -> None:
    claude = load_parsed("info_usage", "claude")
    gemini = load_parsed("info_usage", "gemini")
    rows = []
    irr_rows = []
    for model, cond in KEYS:
        prefix_c = [v for k, v in claude.items() if split_key(k)[1] == model and split_key(k)[2] == cond]
        prefix_g = [v for k, v in gemini.items() if split_key(k)[1] == model and split_key(k)[2] == cond]
        mc = [extract_info_usage(p) for p in prefix_c]
        mg = [extract_info_usage(p) for p in prefix_g]
        mc = [m for m in mc if m]
        mg = [m for m in mg if m]
        for label, recs in (("claude", mc), ("gemini", mg)):
            if not recs:
                continue
            rows.append({
                "task": "info_usage", "judge": label, "model": model, "condition": cond,
                "n": len(recs),
                "mean_overall_faithfulness": round(mean(r["overall_faithfulness"] for r in recs), 2),
                "mean_share_used_faithfully": round(mean(r["share_used_faithfully"] for r in recs), 4),
                "mean_share_used_modified": round(mean(r["share_used_modified"] for r in recs), 4),
                "mean_share_omitted": round(mean(r["share_omitted"] for r in recs), 4),
                "mean_n_elements": round(mean(r["n_elements"] for r in recs), 1),
            })
        # IRR — pair by article key
        pairs_c = {k: extract_info_usage(v) for k, v in claude.items()
                   if split_key(k)[1] == model and split_key(k)[2] == cond}
        pairs_g = {k: extract_info_usage(v) for k, v in gemini.items()
                   if split_key(k)[1] == model and split_key(k)[2] == cond}
        common = [k for k in pairs_c if k in pairs_g and pairs_c[k] and pairs_g[k]]
        if common:
            xs = [pairs_c[k]["overall_faithfulness"] for k in common]
            ys = [pairs_g[k]["overall_faithfulness"] for k in common]
            irr_rows.append({
                "task": "info_usage", "model": model, "condition": cond,
                "metric": "overall_faithfulness", "n_pairs": len(common),
                "pearson": round(pearson(xs, ys) or 0.0, 4),
                "spearman": round(spearman(xs, ys) or 0.0, 4),
                "mae": round(mae(xs, ys) or 0.0, 3),
                "kappa": "",
            })
    write_csv(MODULE3 / "aggregate_info_usage.csv", rows)
    return irr_rows


# ------------------------------------------------------------- fabrication

def extract_fabrication(p: dict) -> Optional[Dict[str, float]]:
    counts = p.get("counts") or {}
    return {
        "severity": float(p.get("severity_0_to_100", 0)),
        "fabrication_present": 1 if bool(p.get("fabrication_present", False)) else 0,
        "n_fabrication": counts.get("fabrication", 0),
        "n_reasonable_inference": counts.get("reasonable_inference", 0),
        "n_embellishment": counts.get("embellishment", 0),
    }


def aggregate_fabrication() -> List[dict]:
    claude = load_parsed("fabrication", "claude")
    gemini = load_parsed("fabrication", "gemini")
    rows = []
    irr_rows: List[dict] = []
    for model, cond in KEYS:
        for label, src in (("claude", claude), ("gemini", gemini)):
            recs = [extract_fabrication(v) for k, v in src.items()
                    if split_key(k)[1] == model and split_key(k)[2] == cond]
            recs = [r for r in recs if r]
            if not recs:
                continue
            rows.append({
                "task": "fabrication", "judge": label, "model": model, "condition": cond,
                "n": len(recs),
                "mean_severity": round(mean(r["severity"] for r in recs), 2),
                "fabrication_present_rate": round(mean(r["fabrication_present"] for r in recs), 4),
                "mean_n_fabrication": round(mean(r["n_fabrication"] for r in recs), 3),
                "mean_n_reasonable_inference": round(mean(r["n_reasonable_inference"] for r in recs), 3),
                "mean_n_embellishment": round(mean(r["n_embellishment"] for r in recs), 3),
            })
        pairs_c = {k: extract_fabrication(v) for k, v in claude.items()
                   if split_key(k)[1] == model and split_key(k)[2] == cond}
        pairs_g = {k: extract_fabrication(v) for k, v in gemini.items()
                   if split_key(k)[1] == model and split_key(k)[2] == cond}
        common = [k for k in pairs_c if k in pairs_g and pairs_c[k] and pairs_g[k]]
        if common:
            xs = [pairs_c[k]["severity"] for k in common]
            ys = [pairs_g[k]["severity"] for k in common]
            bc = [pairs_c[k]["fabrication_present"] for k in common]
            bg = [pairs_g[k]["fabrication_present"] for k in common]
            irr_rows.append({
                "task": "fabrication", "model": model, "condition": cond,
                "metric": "severity_0_to_100", "n_pairs": len(common),
                "pearson": round(pearson(xs, ys) or 0.0, 4),
                "spearman": round(spearman(xs, ys) or 0.0, 4),
                "mae": round(mae(xs, ys) or 0.0, 3),
                "kappa": "",
            })
            k_val = cohen_kappa(bc, bg)
            irr_rows.append({
                "task": "fabrication", "model": model, "condition": cond,
                "metric": "fabrication_present(binary)", "n_pairs": len(common),
                "pearson": "", "spearman": "", "mae": "",
                "kappa": round(k_val, 4) if k_val is not None else "",
            })
    write_csv(MODULE3 / "aggregate_fabrication.csv", rows)
    return irr_rows


# ------------------------------------------------------------- quotation

def extract_quotation(p: dict) -> Optional[Dict[str, float]]:
    counts = p.get("counts") or {}
    known = ("preserved_direct", "converted_indirect", "omitted", "altered")
    total = sum(counts.get(k, 0) for k in known)
    if total == 0:
        return {
            "preservation_rate": float("nan"),
            "indirect_rate": float("nan"),
            "omitted_rate": float("nan"),
            "altered_rate": float("nan"),
            "n_invented": counts.get("invented", 0),
            "n_source_quotes": 0,
            "valid": False,
        }
    return {
        "preservation_rate": counts.get("preserved_direct", 0) / total,
        "indirect_rate": counts.get("converted_indirect", 0) / total,
        "omitted_rate": counts.get("omitted", 0) / total,
        "altered_rate": counts.get("altered", 0) / total,
        "n_invented": counts.get("invented", 0),
        "n_source_quotes": total,
        "valid": True,
    }


def aggregate_quotation() -> List[dict]:
    claude = load_parsed("quotation", "claude")
    gemini = load_parsed("quotation", "gemini")
    rows = []
    irr_rows: List[dict] = []
    for model, cond in KEYS:
        for label, src in (("claude", claude), ("gemini", gemini)):
            recs = [extract_quotation(v) for k, v in src.items()
                    if split_key(k)[1] == model and split_key(k)[2] == cond]
            valid = [r for r in recs if r and r["valid"]]
            if not recs:
                continue
            rows.append({
                "task": "quotation", "judge": label, "model": model, "condition": cond,
                "n": len(recs),
                "n_with_source_quotes": len(valid),
                "mean_preservation_rate": round(mean(r["preservation_rate"] for r in valid), 4) if valid else "",
                "mean_indirect_rate": round(mean(r["indirect_rate"] for r in valid), 4) if valid else "",
                "mean_omitted_rate": round(mean(r["omitted_rate"] for r in valid), 4) if valid else "",
                "mean_altered_rate": round(mean(r["altered_rate"] for r in valid), 4) if valid else "",
                "mean_n_invented": round(mean(r["n_invented"] for r in recs), 3),
                "mean_n_source_quotes": round(mean(r["n_source_quotes"] for r in recs), 2),
            })
        pairs_c = {k: extract_quotation(v) for k, v in claude.items()
                   if split_key(k)[1] == model and split_key(k)[2] == cond}
        pairs_g = {k: extract_quotation(v) for k, v in gemini.items()
                   if split_key(k)[1] == model and split_key(k)[2] == cond}
        common = [k for k in pairs_c if k in pairs_g
                  and pairs_c[k] and pairs_c[k]["valid"]
                  and pairs_g[k] and pairs_g[k]["valid"]]
        if common:
            xs = [pairs_c[k]["preservation_rate"] for k in common]
            ys = [pairs_g[k]["preservation_rate"] for k in common]
            irr_rows.append({
                "task": "quotation", "model": model, "condition": cond,
                "metric": "preservation_rate", "n_pairs": len(common),
                "pearson": round(pearson(xs, ys) or 0.0, 4),
                "spearman": round(spearman(xs, ys) or 0.0, 4),
                "mae": round(mae(xs, ys) or 0.0, 4),
                "kappa": "",
            })
    write_csv(MODULE3 / "aggregate_quotation.csv", rows)
    return irr_rows


# ------------------------------------------------------------- lead

def extract_lead(p: dict) -> Dict[str, Any]:
    w = p.get("five_w_one_h") or {}
    n_w = sum(1 for k in ("who", "what", "when", "where", "why", "how") if bool(w.get(k, False)))
    return {
        "lead_type_hard": 1 if p.get("lead_type") == "hard" else 0,
        "quality": float(p.get("quality_0_to_100", 0)),
        "n_w": n_w,
        "matches_human": 1 if bool(p.get("matches_human_lead_type", False)) else 0,
    }


def aggregate_lead() -> None:
    claude = load_parsed("lead_evaluation", "claude")
    rows = []
    for model, cond in KEYS:
        recs = [extract_lead(v) for k, v in claude.items()
                if split_key(k)[1] == model and split_key(k)[2] == cond]
        if not recs:
            continue
        rows.append({
            "task": "lead", "judge": "claude", "model": model, "condition": cond,
            "n": len(recs),
            "share_hard_lead": round(mean(r["lead_type_hard"] for r in recs), 4),
            "mean_quality": round(mean(r["quality"] for r in recs), 2),
            "mean_5w1h_present": round(mean(r["n_w"] for r in recs), 3),
            "matches_human_rate": round(mean(r["matches_human"] for r in recs), 4),
        })
    write_csv(MODULE3 / "aggregate_lead.csv", rows)


# ------------------------------------------------------------- writers

def write_csv(path: Path, rows: List[dict]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    keys = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print(f"[write] {path.relative_to(PROJECT_ROOT)}  rows={len(rows)}")


def write_irr(rows: List[dict]) -> None:
    keys = ["task", "model", "condition", "metric", "n_pairs", "pearson", "spearman", "mae", "kappa"]
    with (MODULE3 / "irr_summary.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in keys})

    md_lines = ["# Generation Evaluation — Dual-judge inter-rater agreement (IRR)", ""]
    md_lines.append("Claude Opus 4.6 vs Gemini 3.1 Pro Preview, paired per article × model × condition (n ≤ 90 per cell).")
    md_lines.append("")
    md_lines.append("| task | model | condition | metric | n | pearson | spearman | MAE | kappa |")
    md_lines.append("|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        md_lines.append(
            "| {task} | {model} | {condition} | {metric} | {n} | {p} | {s} | {mae} | {k} |".format(
                task=r.get("task", ""), model=r.get("model", ""), condition=r.get("condition", ""),
                metric=r.get("metric", ""), n=r.get("n_pairs", ""),
                p=r.get("pearson", ""), s=r.get("spearman", ""),
                mae=r.get("mae", ""), k=r.get("kappa", ""),
            )
        )
    md_lines.append("")
    md_lines.append("**Interpretation.** For continuous metrics (overall_faithfulness, severity, preservation_rate), pearson and spearman measure monotonic agreement; MAE measures average absolute point distance (0–100 scale for severity/faithfulness, 0–1 for preservation_rate). For the binary fabrication_present flag, Cohen's kappa corrects for chance agreement.")
    md_lines.append("")
    md_lines.append("Lead evaluation is single-judge (Claude-only) and has no IRR — see `aggregate_lead.csv`.")
    (MODULE3 / "irr_summary.md").write_text("\n".join(md_lines), encoding="utf-8")
    print(f"[write] {(MODULE3 / 'irr_summary.csv').relative_to(PROJECT_ROOT)}  rows={len(rows)}")
    print(f"[write] {(MODULE3 / 'irr_summary.md').relative_to(PROJECT_ROOT)}")


# ------------------------------------------------------------- main

def main() -> None:
    MODULE3.mkdir(parents=True, exist_ok=True)
    irr_all: List[dict] = []
    irr_all += aggregate_info_usage()
    irr_all += aggregate_fabrication()
    irr_all += aggregate_quotation()
    aggregate_lead()
    write_irr(irr_all)


if __name__ == "__main__":
    main()
