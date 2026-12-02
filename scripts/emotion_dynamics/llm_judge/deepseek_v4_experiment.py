"""DeepSeek V4 Pro judge experiment for emotion dynamics.

This script keeps all new outputs separate from the shipped GPT-5.4 + Sonnet
4.6 judge outputs. It reuses the frozen VAD and Ekman-7 prompts unchanged.

Usage:
  python3 scripts/emotion_dynamics/llm_judge/deepseek_v4_experiment.py run --k 8 --limit 4
  python3 scripts/emotion_dynamics/llm_judge/deepseek_v4_experiment.py run --k 8
  python3 scripts/emotion_dynamics/llm_judge/deepseek_v4_experiment.py parse --k 8
  python3 scripts/emotion_dynamics/llm_judge/deepseek_v4_experiment.py build --k 8
  python3 scripts/emotion_dynamics/llm_judge/deepseek_v4_experiment.py compare --k 8
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from statistics import mean, median
from typing import Dict, Iterable, List, Optional, Set, Tuple

import numpy as np
import pandas as pd

RELEASE_ROOT = Path(__file__).resolve().parents[3]
SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(RELEASE_ROOT / "scripts" / "emotion_dynamics" / "core"))

from structural_metrics import compute_article_metrics  # noqa: E402
from utils.env_loader import load_dotenv  # noqa: E402

load_dotenv()

from utils.api_clients import (  # noqa: E402
    CallContext,
    execute_one_call,
    make_deepseek_client,
)

JUDGE_ID = "deepseek_v4_pro"
TASKS = ["vad", "ekman7"]
VAD_KEYS = ["valence", "arousal", "dominance"]
EKMAN7_KEYS = ["anger", "disgust", "fear", "joy", "sadness", "surprise", "neutral"]
META_COLS = ["segment_uid", "article_uid", "source", "condition", "original_article_id", "segment_idx"]
ARTICLE_METRICS = [
    "peak_position_A", "peak_position_V", "peak_position_D",
    "peak_count_A", "rise_rate_A", "recovery_rate_A",
    "variability_A", "variability_V", "variability_D",
    "emotional_entropy",
]

LLM_JUDGE_SEGMENTS_DIR = RELEASE_ROOT / "results" / "emotion_dynamics" / "llm_judge" / "segments"
PROMPTS_DIR = RELEASE_ROOT / "prompts" / "emotion_dynamics"
PROMPT_VERSIONS_PATH = PROMPTS_DIR / "prompt_versions.json"
VAD_PROMPT_PATH = PROMPTS_DIR / "vad_prompt.md"
EKM_PROMPT_PATH = PROMPTS_DIR / "ekman7_prompt.md"

ORIG_LLM_DIR = RELEASE_ROOT / "results" / "emotion_dynamics" / "llm_judge"
EXP_ROOT = RELEASE_ROOT / "results" / "emotion_dynamics" / "deepseek_v4_judge"
EXP_LLM_DIR = EXP_ROOT / "llm_judge"
EXP_REPORT_DIR = EXP_ROOT / "reports"
RUNTIME_ROOT = RELEASE_ROOT / "_runtime_deepseek_v4_judge"
LEDGER_PATH = RUNTIME_ROOT / "logs" / "api_call_ledger.jsonl"
FAILED_PATH = RUNTIME_ROOT / "logs" / "failed_calls.jsonl"


def k_config(k: int) -> dict:
    if k == 8:
        return {
            "k": 8,
            "segments": LLM_JUDGE_SEGMENTS_DIR / "segments_K8.jsonl",
            "expected_segments": 9360,
            "stage": "stage2_K8_deepseek_v4_pro",
            "label": "K=8 full corpus",
        }
    if k == 16:
        return {
            "k": 16,
            "segments": LLM_JUDGE_SEGMENTS_DIR / "segments_K16_subset.jsonl",
            "expected_segments": 1248,
            "stage": "stage3_K16_deepseek_v4_pro",
            "label": "K=16 robustness subset",
        }
    raise ValueError(f"Unsupported K={k}; use 8 or 16.")


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_prompts() -> Tuple[Dict[str, str], Dict[str, str]]:
    vad_text = VAD_PROMPT_PATH.read_text(encoding="utf-8")
    ekm_text = EKM_PROMPT_PATH.read_text(encoding="utf-8")
    versions = json.loads(PROMPT_VERSIONS_PATH.read_text(encoding="utf-8"))
    expected = {
        "vad": versions["vad_prompt"]["sha256"],
        "ekman7": versions["ekman7_prompt"]["sha256"],
    }
    actual = {"vad": sha256(vad_text), "ekman7": sha256(ekm_text)}
    for task in TASKS:
        if actual[task] != expected[task]:
            raise RuntimeError(f"{task} prompt SHA mismatch: expected {expected[task]}, got {actual[task]}")
    return {"vad": vad_text, "ekman7": ekm_text}, actual


def load_segments(path: Path, expected: int, k: int) -> List[dict]:
    rows = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    if len(rows) != expected:
        raise RuntimeError(f"Expected {expected} K={k} segments, found {len(rows)}")
    bad = [r["segment_uid"] for r in rows if int(r.get("K", k)) != k]
    if bad:
        raise RuntimeError(f"{len(bad)} segments have K != {k}; first={bad[:3]}")
    return rows


def load_completed(stage: str) -> Set[Tuple[str, str, str, int]]:
    completed: Set[Tuple[str, str, str, int]] = set()
    if not LEDGER_PATH.exists():
        return completed
    with LEDGER_PATH.open(encoding="utf-8") as f:
        for line in f:
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("stage_subdir") != stage or rec.get("status") != "success":
                continue
            completed.add((
                str(rec["segment_uid"]),
                str(rec["task_id"]),
                str(rec["judge_id"]),
                int(rec["sample_idx"]),
            ))
    return completed


def build_work(segments: List[dict], prompts: Dict[str, str], shas: Dict[str, str], stage: str) -> List[CallContext]:
    work: List[CallContext] = []
    for seg in segments:
        condition = seg.get("condition") or None
        for task_id in TASKS:
            work.append(CallContext(
                segment_uid=seg["segment_uid"],
                article_uid=seg["article_uid"],
                source=seg["source"],
                condition=condition,
                original_article_id=seg["original_article_id"],
                segmentation_K=seg["K"],
                segment_idx=seg["segment_idx"],
                segment_text=seg["segment_text"],
                task_id=task_id,
                judge_id=JUDGE_ID,
                sample_idx=0,
                stage_subdir=stage,
                prompt_template=prompts[task_id],
                prompt_sha256=shas[task_id],
            ))
    return work


def format_eta(seconds: float) -> str:
    if seconds < 0 or seconds != seconds:
        return "?"
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m}m"
    if m:
        return f"{m}m {s}s"
    return f"{s}s"


def run_api(args: argparse.Namespace) -> int:
    cfg = k_config(args.k)
    prompts, shas = load_prompts()
    segments = load_segments(cfg["segments"], cfg["expected_segments"], cfg["k"])
    work_all = build_work(segments, prompts, shas, cfg["stage"])
    completed = load_completed(cfg["stage"])
    work = [
        c for c in work_all
        if (c.segment_uid, c.task_id, c.judge_id, c.sample_idx) not in completed
    ]
    if args.limit is not None and args.limit < len(work):
        work = work[:args.limit]

    print("=" * 72)
    print(f"[{cfg['label']}] DeepSeek V4 Pro judge run")
    print("=" * 72)
    print(f"  vad prompt SHA    : {shas['vad']}")
    print(f"  ekman7 prompt SHA : {shas['ekman7']}")
    print(f"  segments          : {len(segments)}")
    print(f"  total work        : {len(work_all)}")
    print(f"  completed         : {len(completed)}")
    print(f"  submitting        : {len(work)}")
    print(f"  concurrency/task  : {args.concurrency}")
    if not work:
        print("  Nothing to do.")
        return 0

    lines: Dict[str, List[CallContext]] = {task: [] for task in TASKS}
    for ctx in work:
        lines[ctx.task_id].append(ctx)
    for task, items in lines.items():
        print(f"  {task}: {len(items)}")

    client = make_deepseek_client()
    progress = {
        task: {"done": 0, "ok": 0, "fail": 0, "retries": 0, "started_at": time.time(), "total": len(items)}
        for task, items in lines.items()
    }
    lock = threading.Lock()

    def run_one(ctx: CallContext) -> dict:
        rec = execute_one_call(client, ctx, RUNTIME_ROOT, LEDGER_PATH, FAILED_PATH)
        with lock:
            p = progress[ctx.task_id]
            p["done"] += 1
            ok = rec.get("status") == "success"
            p["ok"] += int(ok)
            p["fail"] += int(not ok)
            p["retries"] += int(rec.get("retry_count", 0))
            should_print = (ok and p["ok"] % args.progress_every == 0) or p["done"] == p["total"]
            if should_print:
                elapsed = time.time() - p["started_at"]
                prev_ok = sum(1 for (_, task, judge, _) in completed if task == ctx.task_id and judge == JUDGE_ID)
                cum_ok = prev_ok + p["ok"]
                rate = p["done"] / max(elapsed, 1e-6)
                eta = format_eta((p["total"] - p["done"]) / rate) if rate > 0 else "?"
                pct = 100.0 * cum_ok / cfg["expected_segments"]
                print(
                    f"[DeepSeek {cfg['k']}] {ctx.task_id}: {cum_ok}/{cfg['expected_segments']} "
                    f"({pct:.1f}%), retries={p['retries']}, fails={p['fail']}, ETA={eta}",
                    flush=True,
                )
        return rec

    t0 = time.time()
    pools = {
        task: ThreadPoolExecutor(max_workers=args.concurrency, thread_name_prefix=f"deepseek_{task}")
        for task in TASKS
    }
    try:
        futures = []
        for task, items in lines.items():
            for ctx in items:
                futures.append(pools[task].submit(run_one, ctx))
        for fut in as_completed(futures):
            fut.result()
    finally:
        for pool in pools.values():
            pool.shutdown(wait=True)

    elapsed = time.time() - t0
    total_done = sum(p["done"] for p in progress.values())
    total_ok = sum(p["ok"] for p in progress.values())
    total_fail = sum(p["fail"] for p in progress.values())
    print()
    print(f"[DeepSeek {cfg['k']}] elapsed {format_eta(elapsed)} ({elapsed:.1f}s)")
    print(f"  executed={total_done} success={total_ok} failed={total_fail}")
    for task, p in progress.items():
        pct = 100.0 * p["ok"] / max(1, p["done"])
        print(f"  {task}: {p['ok']}/{p['done']} ({pct:.1f}% success), retries={p['retries']}")
    if total_done and total_fail / total_done > 0.05:
        print("  ALERT: failure rate > 5%; inspect _runtime_deepseek_v4_judge/logs/failed_calls.jsonl")
        return 1
    return 0


def iter_success_records(stage: str) -> Iterable[dict]:
    with LEDGER_PATH.open(encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            if rec.get("stage_subdir") == stage and rec.get("status") == "success" and rec.get("judge_id") == JUDGE_ID:
                yield rec


def dedup_latest(records: Iterable[dict]) -> List[dict]:
    seen: dict[tuple, dict] = {}
    for rec in records:
        key = (rec["segment_uid"], rec["task_id"], rec["judge_id"], rec["sample_idx"])
        prev = seen.get(key)
        if prev is None or rec["timestamp_utc"] > prev["timestamp_utc"]:
            seen[key] = rec
    return list(seen.values())


def validate_rows(rows: List[dict], score_keys: List[str], expected: int, name: str) -> List[str]:
    findings = []
    if len(rows) != expected:
        findings.append(f"{name}: row count {len(rows)} != {expected}")
    if len({r["segment_uid"] for r in rows}) != len(rows):
        findings.append(f"{name}: duplicate segment_uid values")
    bad = 0
    for rec in rows:
        pv = rec.get("parsed_values") or {}
        for key in score_keys:
            try:
                value = float(pv[key])
            except Exception:
                bad += 1
                continue
            if not (0.0 <= value <= 1.0):
                bad += 1
    if bad:
        findings.append(f"{name}: {bad} missing or out-of-range values")
    return findings


def write_parsed_csv(rows: List[dict], keys: List[str], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    columns = META_COLS + keys
    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for rec in sorted(rows, key=lambda r: r["segment_uid"]):
            out = {
                "segment_uid": rec["segment_uid"],
                "article_uid": rec["article_uid"],
                "source": rec["source"],
                "condition": "" if rec.get("condition") is None else rec["condition"],
                "original_article_id": rec["original_article_id"],
                "segment_idx": rec["segment_idx"],
            }
            for key in keys:
                out[key] = rec["parsed_values"][key]
            writer.writerow(out)


def parse_outputs(args: argparse.Namespace) -> int:
    cfg = k_config(args.k)
    records = dedup_latest(iter_success_records(cfg["stage"]))
    groups = defaultdict(list)
    for rec in records:
        groups[rec["task_id"]].append(rec)

    plan = [
        ("vad", VAD_KEYS, EXP_LLM_DIR / f"{JUDGE_ID}_vad_K{cfg['k']}.csv"),
        ("ekman7", EKMAN7_KEYS, EXP_LLM_DIR / f"{JUDGE_ID}_ekman7_K{cfg['k']}.csv"),
    ]
    all_findings: List[str] = []
    print(f"Parsing stage={cfg['stage']} records={len(records)}")
    for task, keys, out_path in plan:
        rows = groups[task]
        findings = validate_rows(rows, keys, cfg["expected_segments"], out_path.name)
        write_parsed_csv(rows, keys, out_path)
        print(f"  wrote {out_path} rows={len(rows)}")
        for finding in findings:
            print(f"    ERROR: {finding}")
        all_findings.extend(findings)

    ek_rows = groups["ekman7"]
    if ek_rows:
        sums = sorted(sum(float(r["parsed_values"][k]) for k in EKMAN7_KEYS) for r in ek_rows)
        print("  ekman7 sum diagnostic:")
        print(f"    n={len(sums)} min={min(sums):.3f} median={median(sums):.3f} mean={mean(sums):.3f} max={max(sums):.3f}")
    return 1 if all_findings else 0


def build_consensus_files(args: argparse.Namespace) -> int:
    cfg = k_config(args.k)
    EXP_LLM_DIR.mkdir(parents=True, exist_ok=True)
    vad = pd.read_csv(EXP_LLM_DIR / f"{JUDGE_ID}_vad_K{cfg['k']}.csv")
    ekm = pd.read_csv(EXP_LLM_DIR / f"{JUDGE_ID}_ekman7_K{cfg['k']}.csv")
    if len(vad) != cfg["expected_segments"] or len(ekm) != cfg["expected_segments"]:
        raise RuntimeError(f"Parsed row counts incomplete for K={cfg['k']}: vad={len(vad)} ekman7={len(ekm)}")
    vad_out = vad.copy()
    vad_out["vad_disagreement"] = 0.0
    ekm_out = ekm.copy()
    ekm_out["ekman7_disagreement"] = 0.0
    vad_path = EXP_LLM_DIR / f"consensus_vad_K{cfg['k']}.csv"
    ekm_path = EXP_LLM_DIR / f"consensus_ekman7_K{cfg['k']}.csv"
    vad_out.to_csv(vad_path, index=False, float_format="%.4f")
    ekm_out.to_csv(ekm_path, index=False, float_format="%.4f")
    print(f"wrote {vad_path}")
    print(f"wrote {ekm_path}")
    if cfg["k"] == 8:
        metrics = compute_article_level(vad_out, ekm_out)
        metrics_path = EXP_LLM_DIR / "article_metrics_K8.csv"
        metrics.to_csv(metrics_path, index=False, float_format="%.6f")
        summary_path = EXP_LLM_DIR / "article_metrics_K8_by_source.csv"
        metric_cols = ARTICLE_METRICS + [f"ekman_mean_{k}" for k in EKMAN7_KEYS]
        metrics.groupby("source")[metric_cols].mean().to_csv(summary_path, float_format="%.6f")
        print(f"wrote {metrics_path}")
        print(f"wrote {summary_path}")
    return 0


def shannon_entropy_argmax(seg_array: np.ndarray) -> float:
    argmax_idx = np.argmax(seg_array, axis=1)
    counts = np.bincount(argmax_idx, minlength=len(EKMAN7_KEYS)).astype(float)
    probs = counts / counts.sum()
    nz = probs[probs > 0]
    return float(-np.sum(nz * np.log2(nz)))


def compute_article_level(vad: pd.DataFrame, ekm: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for article_uid in sorted(vad["article_uid"].unique()):
        v_sub = vad[vad["article_uid"] == article_uid].sort_values("segment_idx")
        e_sub = ekm[ekm["article_uid"] == article_uid].sort_values("segment_idx")
        if len(v_sub) != len(e_sub):
            raise RuntimeError(f"Segment count mismatch for {article_uid}: vad={len(v_sub)} ekman={len(e_sub)}")
        metrics = compute_article_metrics(
            v_sub["valence"].astype(float).tolist(),
            v_sub["arousal"].astype(float).tolist(),
            v_sub["dominance"].astype(float).tolist(),
        )
        e_arr = e_sub[EKMAN7_KEYS].astype(float).to_numpy()
        peak_i = int(np.argmax(v_sub["arousal"].astype(float).to_numpy()))
        peak_ek = e_arr[peak_i]
        peak_class = EKMAN7_KEYS[int(np.argmax(peak_ek))]
        row = {
            "article_uid": article_uid,
            "source": v_sub.iloc[0]["source"],
            "condition": "" if pd.isna(v_sub.iloc[0]["condition"]) else v_sub.iloc[0]["condition"],
            "original_article_id": v_sub.iloc[0]["original_article_id"],
            "K": len(v_sub),
            **metrics,
            "emotional_entropy": shannon_entropy_argmax(e_arr),
            "topA_ekman_class": peak_class,
            "topA_ekman_prob": float(np.max(peak_ek)),
        }
        means = e_sub[EKMAN7_KEYS].astype(float).mean()
        for key in EKMAN7_KEYS:
            row[f"ekman_mean_{key}"] = float(means[key])
        rows.append(row)
    return pd.DataFrame(rows)


def corr_pair(a: pd.Series, b: pd.Series, method: str) -> float:
    joined = pd.concat([a, b], axis=1).dropna()
    if len(joined) < 3:
        return float("nan")
    return float(joined.iloc[:, 0].corr(joined.iloc[:, 1], method=method))


def welch(a: pd.Series, b: pd.Series) -> Tuple[float, float, float]:
    a = pd.to_numeric(a, errors="coerce").dropna()
    b = pd.to_numeric(b, errors="coerce").dropna()
    if len(a) < 2 or len(b) < 2:
        return float("nan"), float("nan"), float("nan")
    try:
        from scipy import stats
        t, p = stats.ttest_ind(a, b, equal_var=False, nan_policy="omit")
    except Exception:
        t, p = float("nan"), float("nan")
    pooled = math.sqrt(((len(a) - 1) * a.var(ddof=1) + (len(b) - 1) * b.var(ddof=1)) / (len(a) + len(b) - 2))
    d = float((a.mean() - b.mean()) / pooled) if pooled else float("nan")
    return float(t), float(p), d


def segment_comparison_rows(orig_dir: Path, exp_dir: Path, k: int) -> pd.DataFrame:
    rows = []
    for task, dims in [("vad", VAD_KEYS), ("ekman7", EKMAN7_KEYS)]:
        ds = pd.read_csv(exp_dir / f"consensus_{task}_K{k}.csv").set_index("segment_uid")
        orig_cons = pd.read_csv(orig_dir / f"consensus_{task}_K{k}.csv").set_index("segment_uid")
        originals = {
            "original_consensus": orig_cons,
            "gpt54": pd.read_csv(orig_dir / f"gpt54_{task}_K{k}.csv").set_index("segment_uid"),
            "sonnet46": pd.read_csv(orig_dir / f"sonnet46_{task}_K{k}.csv").set_index("segment_uid"),
        }
        for target_name, target in originals.items():
            common = ds.index.intersection(target.index)
            for dim in dims:
                a = pd.to_numeric(ds.loc[common, dim], errors="coerce")
                b = pd.to_numeric(target.loc[common, dim], errors="coerce")
                rows.append({
                    "level": "segment",
                    "task": task,
                    "dimension": dim,
                    "target": target_name,
                    "n": int(pd.concat([a, b], axis=1).dropna().shape[0]),
                    "pearson": corr_pair(a, b, "pearson"),
                    "spearman": corr_pair(a, b, "spearman"),
                    "mae": float(np.nanmean(np.abs(a.to_numpy() - b.to_numpy()))),
                    "deepseek_mean": float(np.nanmean(a)),
                    "target_mean": float(np.nanmean(b)),
                    "mean_delta": float(np.nanmean(a) - np.nanmean(b)),
                })
    return pd.DataFrame(rows)


def compare_outputs(args: argparse.Namespace) -> int:
    cfg = k_config(args.k)
    if cfg["k"] != 8:
        raise RuntimeError("The detailed comparison report currently targets the K=8 full corpus.")
    EXP_REPORT_DIR.mkdir(parents=True, exist_ok=True)

    seg_cmp = segment_comparison_rows(ORIG_LLM_DIR, EXP_LLM_DIR, cfg["k"])
    seg_cmp_path = EXP_REPORT_DIR / "segment_level_deepseek_v4_vs_original_K8.csv"
    seg_cmp.to_csv(seg_cmp_path, index=False, float_format="%.6f")

    orig_metrics = compute_article_level(
        pd.read_csv(ORIG_LLM_DIR / "consensus_vad_K8.csv"),
        pd.read_csv(ORIG_LLM_DIR / "consensus_ekman7_K8.csv"),
    ).set_index("article_uid")
    ds_metrics = pd.read_csv(EXP_LLM_DIR / "article_metrics_K8.csv").set_index("article_uid")
    art_rows = []
    common = ds_metrics.index.intersection(orig_metrics.index)
    for metric in ARTICLE_METRICS:
        a = pd.to_numeric(ds_metrics.loc[common, metric], errors="coerce")
        b = pd.to_numeric(orig_metrics.loc[common, metric], errors="coerce")
        art_rows.append({
            "metric": metric,
            "n": int(pd.concat([a, b], axis=1).dropna().shape[0]),
            "pearson": corr_pair(a, b, "pearson"),
            "spearman": corr_pair(a, b, "spearman"),
            "mae": float(np.nanmean(np.abs(a.to_numpy() - b.to_numpy()))),
            "deepseek_mean": float(np.nanmean(a)),
            "original_consensus_mean": float(np.nanmean(b)),
            "mean_delta": float(np.nanmean(a) - np.nanmean(b)),
        })
    art_cmp = pd.DataFrame(art_rows)
    art_cmp_path = EXP_REPORT_DIR / "article_level_deepseek_v4_vs_original_K8.csv"
    art_cmp.to_csv(art_cmp_path, index=False, float_format="%.6f")

    hv_rows = []
    for label, frame in [("original_consensus", orig_metrics), ("deepseek_v4_pro", ds_metrics)]:
        human = frame[frame["source"] == "human"]
        llm = frame[frame["source"] != "human"]
        for metric in ARTICLE_METRICS:
            t, p, d = welch(llm[metric], human[metric])
            hv_rows.append({
                "scoring": label,
                "metric": metric,
                "n_llm": int(pd.to_numeric(llm[metric], errors="coerce").dropna().shape[0]),
                "n_human": int(pd.to_numeric(human[metric], errors="coerce").dropna().shape[0]),
                "mean_llm": float(pd.to_numeric(llm[metric], errors="coerce").mean()),
                "mean_human": float(pd.to_numeric(human[metric], errors="coerce").mean()),
                "llm_minus_human": float(pd.to_numeric(llm[metric], errors="coerce").mean() - pd.to_numeric(human[metric], errors="coerce").mean()),
                "welch_t": t,
                "p": p,
                "cohen_d_llm_vs_human": d,
            })
    hv = pd.DataFrame(hv_rows)
    hv_path = EXP_REPORT_DIR / "human_vs_llm_deepseek_v4_vs_original_K8.csv"
    hv.to_csv(hv_path, index=False, float_format="%.6f")

    topa = []
    for label, frame in [("original_consensus", orig_metrics), ("deepseek_v4_pro", ds_metrics)]:
        counts = pd.crosstab(frame["source"].where(frame["source"] == "human", "llm"), frame["topA_ekman_class"])
        counts["scoring"] = label
        topa.append(counts.reset_index().rename(columns={"source": "group"}))
    topa_df = pd.concat(topa, ignore_index=True).fillna(0)
    topa_path = EXP_REPORT_DIR / "topA_distribution_deepseek_v4_vs_original_K8.csv"
    topa_df.to_csv(topa_path, index=False)

    report_path = EXP_REPORT_DIR / "deepseek_v4_vs_original_K8_report.md"
    report_path.write_text(render_report(seg_cmp, art_cmp, hv, topa_df, [seg_cmp_path, art_cmp_path, hv_path, topa_path]), encoding="utf-8")
    print(f"wrote {seg_cmp_path}")
    print(f"wrote {art_cmp_path}")
    print(f"wrote {hv_path}")
    print(f"wrote {topa_path}")
    print(f"wrote {report_path}")
    return 0


def render_report(seg_cmp: pd.DataFrame, art_cmp: pd.DataFrame, hv: pd.DataFrame, topa: pd.DataFrame, csv_paths: List[Path]) -> str:
    def md_table(df: pd.DataFrame, floatfmt: str = ".4f") -> str:
        if df.empty:
            return "_No rows._"
        columns = list(df.columns)
        lines = [
            "| " + " | ".join(str(c) for c in columns) + " |",
            "| " + " | ".join("---" for _ in columns) + " |",
        ]
        for _, row in df.iterrows():
            vals = []
            for col in columns:
                val = row[col]
                if isinstance(val, (float, np.floating)):
                    vals.append(format(float(val), floatfmt))
                else:
                    vals.append(str(val))
            lines.append("| " + " | ".join(vals) + " |")
        return "\n".join(lines)

    seg_cons = seg_cmp[seg_cmp["target"] == "original_consensus"].copy()
    seg_summary = seg_cons.groupby("task")[["spearman", "mae"]].mean().reset_index()
    art_focus = art_cmp[art_cmp["metric"].isin([
        "peak_position_A", "variability_A", "variability_V", "variability_D", "emotional_entropy",
    ])].copy()
    hv_pivot = hv.pivot(index="metric", columns="scoring", values="llm_minus_human")
    preserved = []
    for metric, row in hv_pivot.dropna().iterrows():
        old = row.get("original_consensus")
        new = row.get("deepseek_v4_pro")
        if old == 0 or new == 0:
            same = old == new
        else:
            same = np.sign(old) == np.sign(new)
        preserved.append((metric, old, new, same))
    n_preserved = sum(1 for *_, same in preserved if same)

    lines = [
        "# DeepSeek V4 Pro Judge Experiment: K=8 Comparison",
        "",
        "Scope: VAD and Ekman-7 segment scoring on the same 1,170-article K=8 corpus, using the frozen prompts unchanged.",
        "",
        "## Segment-Level Agreement With Original GPT-5.4 + Sonnet 4.6 Consensus",
        "",
        md_table(seg_summary),
        "",
        "## Article-Level Metric Agreement",
        "",
        md_table(art_focus[["metric", "n", "spearman", "mae", "deepseek_mean", "original_consensus_mean", "mean_delta"]]),
        "",
        "## Human-vs-LLM Direction Check",
        "",
        f"Direction preserved for {n_preserved}/{len(preserved)} article-level metrics when comparing LLM pool minus human.",
        "",
        md_table(pd.DataFrame(preserved, columns=["metric", "original_llm_minus_human", "deepseek_llm_minus_human", "same_direction"])),
        "",
        "## Output Files",
        "",
    ]
    for path in csv_paths:
        lines.append(f"- `{path.relative_to(RELEASE_ROOT)}`")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="DeepSeek V4 Pro judge experiment.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run")
    p_run.add_argument("--k", type=int, default=8, choices=[8, 16])
    p_run.add_argument("--limit", type=int, default=None)
    p_run.add_argument("--concurrency", type=int, default=4)
    p_run.add_argument("--progress-every", type=int, default=100)

    p_parse = sub.add_parser("parse")
    p_parse.add_argument("--k", type=int, default=8, choices=[8, 16])

    p_build = sub.add_parser("build")
    p_build.add_argument("--k", type=int, default=8, choices=[8, 16])

    p_compare = sub.add_parser("compare")
    p_compare.add_argument("--k", type=int, default=8, choices=[8])

    args = parser.parse_args()
    if args.cmd == "run":
        return run_api(args)
    if args.cmd == "parse":
        return parse_outputs(args)
    if args.cmd == "build":
        return build_consensus_files(args)
    if args.cmd == "compare":
        return compare_outputs(args)
    raise AssertionError(args.cmd)


if __name__ == "__main__":
    sys.exit(main())
