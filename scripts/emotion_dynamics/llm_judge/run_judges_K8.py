"""K=8 full-corpus judge runner — 9,360 segments × 2 judges × 2 tasks × 1 sample = 37,440 calls.

Each segment is scored once (sample_idx=0) by both judges on both tasks (VAD + Ekman7).
Cross-model agreement between gpt54 and sonnet46 replaces resampling.

Behavior:
  - Loads the full K=8 corpus from
    results/emotion_dynamics/llm_judge/segments/segments_K8.jsonl (9,360 lines).
  - Reads prompt templates and their SHA-256 from
    prompts/emotion_dynamics/prompt_versions.json (frozen).
  - Resume-aware: scans the runtime ledger at
    _runtime/logs/api_call_ledger.jsonl for records with
    stage_subdir='stage2_K8' AND status=success (these stage_subdir strings
    are data keys inside the ledger), and skips those tuples on restart.
    (Filtering by stage_subdir matters: 20 segments from the judge-stability
    sample share sample_idx=0 with K=8 work items but live in
    stage_subdir='stage1' — they must NOT be skipped here.)
  - 4 production lines in parallel — (gpt54, vad), (gpt54, ekman7), (sonnet46, vad),
    (sonnet46, ekman7) — each on its own ThreadPoolExecutor with 10 workers.
    OpenAI and Anthropic rate limits are independent, so the two judges can saturate
    concurrently without contention.
  - One progress line per 100 successful calls, per (judge, task), in the format:
        [K=8] gpt54/vad: 1200/9360 (12.8%), 2 retries, 0 failures, ETA 4h 32m
  - --limit N caps the total submitted work (for resume-tests).

Usage:
  python3 scripts/emotion_dynamics/llm_judge/run_judges_K8.py
  python3 scripts/emotion_dynamics/llm_judge/run_judges_K8.py --limit 30
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, List, Set, Tuple

RELEASE_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from utils.env_loader import load_dotenv  # noqa: E402
load_dotenv()

from utils.api_clients import (  # noqa: E402
    CallContext,
    execute_one_call,
    make_anthropic_client,
    make_openai_client,
)


LLM_JUDGE_SEGMENTS_DIR = RELEASE_ROOT / "results" / "emotion_dynamics" / "llm_judge" / "segments"
PROMPTS_DIR = RELEASE_ROOT / "prompts" / "emotion_dynamics"
RUNTIME_ROOT = RELEASE_ROOT / "_runtime"   # fresh ledger, failed_calls, raw_responses (outside shipped results/)

SEGMENTS_PATH = LLM_JUDGE_SEGMENTS_DIR / "segments_K8.jsonl"
PROMPT_VERSIONS_PATH = PROMPTS_DIR / "prompt_versions.json"
VAD_PROMPT_PATH = PROMPTS_DIR / "vad_prompt.md"
EKM_PROMPT_PATH = PROMPTS_DIR / "ekman7_prompt.md"
LEDGER_PATH = RUNTIME_ROOT / "logs" / "api_call_ledger.jsonl"
FAILED_PATH = RUNTIME_ROOT / "logs" / "failed_calls.jsonl"

STAGE_SUBDIR = "stage2_K8"
JUDGES = ["gpt54", "sonnet46"]
TASKS = ["vad", "ekman7"]
SAMPLE_IDX = 0
CONCURRENCY_PER_LINE = 10
PROGRESS_EVERY = 100
EXPECTED_SEGMENTS = 9360


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_prompts() -> Tuple[Dict[str, str], Dict[str, str]]:
    """Returns ({task_id: template_text}, {task_id: sha256}); raises on drift."""
    vad_text = VAD_PROMPT_PATH.read_text()
    ekm_text = EKM_PROMPT_PATH.read_text()

    versions = json.loads(PROMPT_VERSIONS_PATH.read_text())
    expected = {
        "vad":    versions["vad_prompt"]["sha256"],
        "ekman7": versions["ekman7_prompt"]["sha256"],
    }
    actual = {"vad": _sha256(vad_text), "ekman7": _sha256(ekm_text)}
    for k in ("vad", "ekman7"):
        if expected[k] != actual[k]:
            raise RuntimeError(
                f"Prompt {k} SHA mismatch: expected {expected[k]}, got {actual[k]}. "
                "Refusing to start — prompts must be frozen."
            )
    return {"vad": vad_text, "ekman7": ekm_text}, actual


def load_segments() -> List[dict]:
    rows = []
    with SEGMENTS_PATH.open() as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    if len(rows) != EXPECTED_SEGMENTS:
        raise RuntimeError(f"Expected {EXPECTED_SEGMENTS} K=8 segments, found {len(rows)}")
    return rows


def load_stage2_completed_set(ledger_path: Path) -> Set[Tuple[str, str, str, int]]:
    """Resume helper scoped to stage_subdir='stage2_K8'.

    Returns the set of (segment_uid, task_id, judge_id, sample_idx) tuples that
    already have status=success in the ledger AND were recorded under stage2_K8.
    Records with any other stage_subdir data key (the stability samples)
    are intentionally excluded.
    """
    completed: Set[Tuple[str, str, str, int]] = set()
    if not ledger_path.exists():
        return completed
    with ledger_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("status") != "success":
                continue
            if rec.get("stage_subdir") != STAGE_SUBDIR:
                continue
            try:
                key = (
                    str(rec["segment_uid"]),
                    str(rec["task_id"]),
                    str(rec["judge_id"]),
                    int(rec["sample_idx"]),
                )
            except (KeyError, TypeError, ValueError):
                continue
            completed.add(key)
    return completed


def build_work_list(segments: List[dict], prompts: Dict[str, str], shas: Dict[str, str]) -> List[CallContext]:
    """Cartesian product 9,360 × 2 × 2 × 1 = 37,440 CallContext objects."""
    work: List[CallContext] = []
    for seg in segments:
        condition = seg.get("condition") or None  # human segments have condition="" → None
        for task_id in TASKS:
            for judge_id in JUDGES:
                ctx = CallContext(
                    segment_uid=seg["segment_uid"],
                    article_uid=seg["article_uid"],
                    source=seg["source"],
                    condition=condition,
                    original_article_id=seg["original_article_id"],
                    segmentation_K=seg["K"],
                    segment_idx=seg["segment_idx"],
                    segment_text=seg["segment_text"],
                    task_id=task_id,
                    judge_id=judge_id,
                    sample_idx=SAMPLE_IDX,
                    stage_subdir=STAGE_SUBDIR,
                    prompt_template=prompts[task_id],
                    prompt_sha256=shas[task_id],
                )
                work.append(ctx)
    return work


def filter_completed(work: List[CallContext], completed: Set[Tuple[str, str, str, int]]) -> List[CallContext]:
    return [
        c for c in work
        if (c.segment_uid, c.task_id, c.judge_id, c.sample_idx) not in completed
    ]


def _format_eta(seconds: float) -> str:
    if seconds < 0 or seconds != seconds:  # NaN guard
        return "?"
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}h {m}m"
    if m > 0:
        return f"{m}m {s}s"
    return f"{s}s"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="K=8 full-corpus judge runner.")
    p.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Cap the total number of remaining (post-resume) calls submitted. "
             "Useful for resume-tests; omit for a full run.",
    )
    return p.parse_args()


def main() -> int:
    args = parse_args()

    print("=" * 70)
    print(f"[K=8] full-corpus runner — start at {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    prompts, shas = load_prompts()
    print(f"  vad prompt SHA: {shas['vad']}")
    print(f"  ekm prompt SHA: {shas['ekman7']}")

    segments = load_segments()
    print(f"  segments loaded: {len(segments)}")

    work_all = build_work_list(segments, prompts, shas)
    completed = load_stage2_completed_set(LEDGER_PATH)
    print(f"  total work items: {len(work_all)}")
    print(f"  already completed (stage2_K8 only): {len(completed)}")
    work = filter_completed(work_all, completed)
    print(f"  remaining work items: {len(work)}")

    if args.limit is not None and args.limit < len(work):
        work = work[:args.limit]
        print(f"  --limit {args.limit} applied; submitting {len(work)} calls this run.")

    if not work:
        print("  Nothing to do — all 37,440 calls already succeeded. Exiting.")
        return 0

    # Split work into 4 production lines: (judge, task)
    lines: Dict[Tuple[str, str], List[CallContext]] = {(j, t): [] for j in JUDGES for t in TASKS}
    for c in work:
        lines[(c.judge_id, c.task_id)].append(c)
    print("  by line:")
    for (j, t), items in lines.items():
        print(f"    {j}/{t}: {len(items)}")

    print("  initializing API clients...")
    openai_client = make_openai_client()
    anthropic_client = make_anthropic_client()
    print("  clients OK.")

    client_by_judge = {"gpt54": openai_client, "sonnet46": anthropic_client}

    # Per-line progress trackers
    progress = {
        (j, t): {
            "done": 0,
            "ok": 0,
            "fail": 0,
            "retries": 0,
            "started_at": time.time(),
            "total": len(lines[(j, t)]),
        }
        for j in JUDGES for t in TASKS
    }
    progress_lock = threading.Lock()
    full_corpus_total = EXPECTED_SEGMENTS  # for the progress display denominator

    def run_one(ctx: CallContext) -> dict:
        client = client_by_judge[ctx.judge_id]
        record = execute_one_call(client, ctx, RUNTIME_ROOT, LEDGER_PATH, FAILED_PATH)
        with progress_lock:
            p = progress[(ctx.judge_id, ctx.task_id)]
            p["done"] += 1
            is_ok = record.get("status") == "success"
            if is_ok:
                p["ok"] += 1
            else:
                p["fail"] += 1
            p["retries"] += int(record.get("retry_count", 0))
            # Print on every 100th successful call per line, or on the last call in the line.
            should_print = (is_ok and p["ok"] % PROGRESS_EVERY == 0) or (p["done"] == p["total"])
            if should_print:
                elapsed = time.time() - p["started_at"]
                # Cumulative ok across both this run and previously completed; use that as
                # the numerator against the corpus total so the % reflects overall progress.
                prev_ok_this_line = sum(
                    1 for (s, t, j, _) in completed
                    if j == ctx.judge_id and t == ctx.task_id
                )
                cum_ok = prev_ok_this_line + p["ok"]
                pct = 100.0 * cum_ok / full_corpus_total
                # ETA based on this-run pace and this-run remaining
                rate = p["done"] / max(elapsed, 1e-6)
                remaining = p["total"] - p["done"]
                eta = _format_eta(remaining / rate) if rate > 0 else "?"
                print(
                    f"[K=8] {ctx.judge_id}/{ctx.task_id}: "
                    f"{cum_ok}/{full_corpus_total} ({pct:.1f}%), "
                    f"{p['retries']} retries, {p['fail']} fails, ETA {eta}"
                )
        return record

    t0 = time.time()
    # 4 thread pools — one per production line.
    pools = {key: ThreadPoolExecutor(max_workers=CONCURRENCY_PER_LINE,
                                     thread_name_prefix=f"{key[0]}_{key[1]}")
             for key in lines}
    try:
        futures = []
        for key, items in lines.items():
            pool = pools[key]
            for c in items:
                futures.append(pool.submit(run_one, c))
        for fut in as_completed(futures):
            fut.result()  # re-raise unexpected exceptions; expected ones caught inside execute_one_call
    finally:
        for pool in pools.values():
            pool.shutdown(wait=True)

    elapsed = time.time() - t0
    total_done = sum(p["done"] for p in progress.values())
    total_ok = sum(p["ok"] for p in progress.values())
    total_fail = sum(p["fail"] for p in progress.values())

    print()
    print("=" * 70)
    print(f"[K=8] complete — elapsed {_format_eta(elapsed)} ({elapsed:.1f}s)")
    print("=" * 70)
    print(f"  total calls executed (this run): {total_done}")
    print(f"  successful: {total_ok}")
    print(f"  failed:     {total_fail}")
    for (j, t), p in progress.items():
        per = (p["ok"] / max(1, p["done"])) * 100
        print(f"  {j}/{t}: {p['ok']}/{p['done']} ({per:.1f}% success), {p['retries']} total retries")
    if total_done > 0 and total_fail / total_done > 0.05:
        print()
        print(f"  ALERT: failure rate is {total_fail/total_done:.1%}, > 5% threshold. "
              "STOP and inspect failed_calls.jsonl.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
