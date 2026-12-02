#!/usr/bin/env python3
"""
Qwen3-Max full 180-article generation runner.

Model: qwen3-max-2026-01-23 (exact snapshot, NOT rolling alias)
Provider: Alibaba Cloud DashScope (OpenAI-compatible endpoint)
Temperature: 0.7  max_tokens: 4096  enable_thinking: False (via extra_body)

Behavior:
- 90 final_ids x 2 conditions = 180 pairs, serial, no concurrency
- idempotent: skip pairs where primary-pool file already exists
- word-count retry budget: 10 retries on out-of-band (wc<800 or wc>1500)
- transient backoff: 5s -> 10s -> 20s -> 40s -> 60s cap on 5xx / timeout /
  connection / 429 — does NOT consume WC retry budget
- persistent error (400 / 401 / 403): HARD STOP
- 10-fail: pick attempt closest to [800,1500], promote to primary pool,
  archive all 10, log event
- never change prompt / temperature / max_tokens / enable_thinking between
  attempts of the same pair — only re-sample with same parameters

Writes:
  data/generations/{condition}/qwen3max/{final_id}.txt  (primary pool)
  data/generations/qwen3max_retry_archive/{final_id}/{condition}/...  (10-fail)
  logs/qwen3max_run_<ts>/per_article/{final_id}__{condition}.jsonl
  logs/qwen3max_run_<ts>/progress.txt
  logs/qwen3max_run_<ts>/10fail_events.log
  logs/qwen3max_run_<ts>/run_summary.json
"""
from __future__ import annotations

import json
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Dict, List, Tuple

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RUN_DIR = Path(__file__).resolve().parent

# Output layout: data/generations/{condition}/qwen3max/{final_id}.txt
GEN_ROOT_BASE = PROJECT_ROOT / "data" / "generations"
ARCHIVE_ROOT = PROJECT_ROOT / "data" / "generations" / "qwen3max_retry_archive"
PER_ARTICLE_DIR = RUN_DIR / "per_article"
PROGRESS_PATH = RUN_DIR / "progress.txt"
TENFAIL_LOG = RUN_DIR / "10fail_events.log"
SUMMARY_JSON = RUN_DIR / "run_summary.json"

MODEL_ID = "qwen3-max-2026-01-23"
BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
CONDITIONS = ["skeleton_only", "skeleton_plus_sip"]
WC_LOW, WC_HIGH = 800, 1500
MAX_WC_RETRIES = 10
MAX_TRANSIENT_RETRIES = 8
TRANSIENT_BACKOFFS = [5, 10, 20, 40, 60, 60, 60, 60]


def load_env() -> None:
    env_path = PROJECT_ROOT / ".env"
    with env_path.open() as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ[k.strip()] = v.strip()


def iso_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())


def append_jsonl(path: Path, row: Dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def append_progress(line: str) -> None:
    PROGRESS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with PROGRESS_PATH.open("a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line, flush=True)


def append_10fail(line: str) -> None:
    with TENFAIL_LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def classify_error(exc: BaseException) -> str:
    """Return 'transient' | 'persistent' | 'unknown' based on exception."""
    from openai import (
        APITimeoutError, APIConnectionError, InternalServerError,
        RateLimitError, AuthenticationError, BadRequestError,
        PermissionDeniedError, NotFoundError,
    )
    if isinstance(exc, (APITimeoutError, APIConnectionError, InternalServerError, RateLimitError)):
        return "transient"
    if isinstance(exc, (AuthenticationError, BadRequestError, PermissionDeniedError, NotFoundError)):
        return "persistent"
    # openai.APIStatusError with 5xx
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):
        if 500 <= status < 600 or status == 429:
            return "transient"
        if status in (400, 401, 403, 404):
            return "persistent"
    return "unknown"


def call_qwen(client, system_prompt: str, user_prompt: str) -> Tuple[str, Dict]:
    """Single API call. Returns (text, meta). Raises on error."""
    resp = client.chat.completions.create(
        model=MODEL_ID,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        max_tokens=4096,
        temperature=0.7,
        extra_body={"enable_thinking": False},
    )
    text = resp.choices[0].message.content
    meta = {
        "finish_reason": resp.choices[0].finish_reason,
        "prompt_tokens": resp.usage.prompt_tokens,
        "completion_tokens": resp.usage.completion_tokens,
        "model_echoed": resp.model,
    }
    return text, meta


def in_target(wc: int) -> bool:
    return WC_LOW <= wc <= WC_HIGH


def distance_to_target(wc: int) -> int:
    if in_target(wc):
        return 0
    return min(abs(wc - WC_LOW), abs(wc - WC_HIGH))


def generate_pair(
    client, final_id: str, condition: str, system_prompt: str, user_prompt: str,
    pair_index: int, total_pairs: int,
) -> Dict:
    """Generate a single (final_id, condition) pair with retries.

    Returns a result dict with keys:
      status: 'ok' | '10fail' | 'persistent_error'
      word_count: int (final saved article)
      attempts_used: int
      promoted_attempt: int | None (only set for 10fail)
      elapsed: float
    On persistent_error, also raises SystemExit after logging.
    """
    out_path = GEN_ROOT_BASE / condition / "qwen3max" / f"{final_id}.txt"
    per_art_log = PER_ARTICLE_DIR / f"{final_id}__{condition}.jsonl"

    attempts: List[Dict] = []  # attempt_idx (1-based), text, word_count, meta
    attempt_idx = 0
    pair_t0 = time.time()

    while attempt_idx < MAX_WC_RETRIES:
        attempt_idx += 1

        # transient-error retry loop (does NOT consume WC budget)
        text = None
        meta = None
        transient_attempts = 0
        while True:
            call_t0 = time.time()
            try:
                text, meta = call_qwen(client, system_prompt, user_prompt)
                call_elapsed = time.time() - call_t0
                break
            except BaseException as exc:
                call_elapsed = time.time() - call_t0
                kind = classify_error(exc)
                err_msg = f"{type(exc).__name__}: {str(exc)[:300]}"
                append_jsonl(per_art_log, {
                    "ts": iso_now(),
                    "final_id": final_id,
                    "condition": condition,
                    "attempt_idx": attempt_idx,
                    "transient_attempt": transient_attempts + 1,
                    "outcome": f"api_error_{kind}",
                    "error": err_msg,
                    "elapsed_s": round(call_elapsed, 2),
                })

                if kind == "persistent":
                    append_progress(
                        f"[{pair_index}/{total_pairs}] {final_id}/{condition} "
                        f"PERSISTENT ERROR {err_msg} — HARD STOP"
                    )
                    return {
                        "status": "persistent_error",
                        "error": err_msg,
                        "attempts_used": attempt_idx,
                        "elapsed": time.time() - pair_t0,
                    }

                if transient_attempts >= MAX_TRANSIENT_RETRIES:
                    # treat exhausted transient as persistent — we've tried 8 times
                    append_progress(
                        f"[{pair_index}/{total_pairs}] {final_id}/{condition} "
                        f"TRANSIENT EXHAUSTED after {transient_attempts} retries ({err_msg}) — HARD STOP"
                    )
                    return {
                        "status": "persistent_error",
                        "error": f"transient_exhausted: {err_msg}",
                        "attempts_used": attempt_idx,
                        "elapsed": time.time() - pair_t0,
                    }

                backoff = TRANSIENT_BACKOFFS[min(transient_attempts, len(TRANSIENT_BACKOFFS) - 1)]
                time.sleep(backoff)
                transient_attempts += 1

        wc = len(text.split())
        attempts.append({
            "attempt_idx": attempt_idx,
            "text": text,
            "word_count": wc,
            "meta": meta,
            "elapsed_s": round(call_elapsed, 2),
        })
        append_jsonl(per_art_log, {
            "ts": iso_now(),
            "final_id": final_id,
            "condition": condition,
            "attempt_idx": attempt_idx,
            "outcome": "in_target" if in_target(wc) else "out_of_band",
            "word_count": wc,
            "finish_reason": meta["finish_reason"],
            "prompt_tokens": meta["prompt_tokens"],
            "completion_tokens": meta["completion_tokens"],
            "model_echoed": meta["model_echoed"],
            "elapsed_s": round(call_elapsed, 2),
        })

        if in_target(wc):
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(text, encoding="utf-8")
            elapsed = time.time() - pair_t0
            append_progress(
                f"[{pair_index}/{total_pairs}] {final_id}/{condition} OK "
                f"wc={wc} (attempt {attempt_idx}, {elapsed:.1f}s)"
            )
            return {
                "status": "ok",
                "word_count": wc,
                "attempts_used": attempt_idx,
                "elapsed": elapsed,
            }

        # not in target — loop for another WC retry (or end budget)

    # All 10 attempts failed WC check
    # Pick the attempt with min distance-to-target (ties broken by chronology = lower attempt_idx)
    best = min(attempts, key=lambda a: (distance_to_target(a["word_count"]), a["attempt_idx"]))

    # Archive all 10
    archive_dir = ARCHIVE_ROOT / final_id / condition
    archive_dir.mkdir(parents=True, exist_ok=True)
    for a in attempts:
        nn = f"{a['attempt_idx']:02d}"
        wc = a["word_count"]
        (archive_dir / f"attempt_{nn}__wc{wc}.txt").write_text(a["text"], encoding="utf-8")
        meta_out = {
            "attempt_idx": a["attempt_idx"],
            "word_count": a["word_count"],
            "promoted_to_primary": (a["attempt_idx"] == best["attempt_idx"]),
            "finish_reason": a["meta"]["finish_reason"],
            "prompt_tokens": a["meta"]["prompt_tokens"],
            "completion_tokens": a["meta"]["completion_tokens"],
            "model_echoed": a["meta"]["model_echoed"],
            "elapsed_s": a["elapsed_s"],
            "archived_at": iso_now(),
        }
        (archive_dir / f"attempt_{nn}__wc{wc}.meta.json").write_text(
            json.dumps(meta_out, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    # Promote best to primary pool
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(best["text"], encoding="utf-8")

    wc_list = [a["word_count"] for a in attempts]
    append_10fail(
        f"{iso_now()}  {final_id}/{condition}  "
        f"wc_attempts={wc_list}  promoted_attempt={best['attempt_idx']}  "
        f"promoted_wc={best['word_count']}"
    )
    elapsed = time.time() - pair_t0
    append_progress(
        f"[{pair_index}/{total_pairs}] {final_id}/{condition} 10FAIL "
        f"promoted wc={best['word_count']} (from 10 attempts, {elapsed:.1f}s)"
    )
    return {
        "status": "10fail",
        "word_count": best["word_count"],
        "attempts_used": MAX_WC_RETRIES,
        "promoted_attempt": best["attempt_idx"],
        "wc_list": wc_list,
        "elapsed": elapsed,
    }


def main() -> int:
    load_env()
    key = os.environ.get("DASHSCOPE_API_KEY", "")
    if not key:
        print("ERROR: DASHSCOPE_API_KEY missing", file=sys.stderr)
        return 1

    # Imports after env load
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from run_generation import SYSTEM_PROMPT, build_prompts, load_mapping
    from openai import OpenAI

    client = OpenAI(api_key=key, base_url=BASE_URL)

    mapping = load_mapping()
    final_ids = sorted(mapping.keys())
    pairs: List[Tuple[str, str]] = []
    for fid in final_ids:
        for cond in CONDITIONS:
            pairs.append((fid, cond))
    total = len(pairs)

    append_progress(f"=== Qwen3-Max runner start {iso_now()} ===")
    append_progress(f"model={MODEL_ID}  total_pairs={total}")

    counts = {"ok": 0, "10fail": 0, "skip": 0, "persistent_error": 0}
    tenfail_pairs: List[Dict] = []
    retry_distribution: Dict[int, int] = {}  # attempts_used -> count (ok only)
    t_start = time.time()

    for i, (final_id, cond) in enumerate(pairs, start=1):
        out_path = GEN_ROOT_BASE / cond / "qwen3max" / f"{final_id}.txt"
        if out_path.exists():
            counts["skip"] += 1
            append_progress(f"[{i}/{total}] {final_id}/{cond} SKIP (already exists)")
            continue

        # Load article data
        ex_dir = PROJECT_ROOT / "data" / "extractions_final" / final_id
        skeleton = json.loads((ex_dir / "event_skeleton.json").read_text(encoding="utf-8"))
        sip = json.loads((ex_dir / "shared_information_package.json").read_text(encoding="utf-8"))
        system_prompt, user_prompt = build_prompts(skeleton, sip, condition=cond)

        try:
            result = generate_pair(
                client, final_id, cond, system_prompt, user_prompt,
                pair_index=i, total_pairs=total,
            )
        except KeyboardInterrupt:
            append_progress(f"[{i}/{total}] INTERRUPTED at {final_id}/{cond}")
            return 130
        except BaseException as exc:
            tb = traceback.format_exc()
            append_progress(
                f"[{i}/{total}] {final_id}/{cond} UNCAUGHT {type(exc).__name__}: {str(exc)[:200]}"
            )
            append_jsonl(PER_ARTICLE_DIR / f"{final_id}__{cond}.jsonl", {
                "ts": iso_now(), "outcome": "uncaught_exception", "traceback": tb,
            })
            counts["persistent_error"] += 1
            # persist summary before dying
            SUMMARY_JSON.write_text(json.dumps({
                "status": "crashed",
                "counts": counts,
                "tenfail_pairs": tenfail_pairs,
                "crashed_at": f"{final_id}/{cond}",
                "error": f"{type(exc).__name__}: {str(exc)[:300]}",
                "elapsed_s": round(time.time() - t_start, 1),
            }, indent=2), encoding="utf-8")
            return 2

        if result["status"] == "ok":
            counts["ok"] += 1
            k = result["attempts_used"]
            retry_distribution[k] = retry_distribution.get(k, 0) + 1
        elif result["status"] == "10fail":
            counts["10fail"] += 1
            tenfail_pairs.append({
                "final_id": final_id,
                "condition": cond,
                "promoted_attempt": result["promoted_attempt"],
                "promoted_wc": result["word_count"],
                "wc_list": result["wc_list"],
            })
        elif result["status"] == "persistent_error":
            counts["persistent_error"] += 1
            SUMMARY_JSON.write_text(json.dumps({
                "status": "halted_persistent_error",
                "counts": counts,
                "tenfail_pairs": tenfail_pairs,
                "halted_at": f"{final_id}/{cond}",
                "error": result.get("error"),
                "elapsed_s": round(time.time() - t_start, 1),
            }, indent=2), encoding="utf-8")
            return 3

        # milestone every 20 pairs
        if i % 20 == 0:
            append_progress(
                f"  >>> milestone {i}/{total} ok={counts['ok']} 10fail={counts['10fail']} "
                f"skip={counts['skip']} elapsed={time.time()-t_start:.0f}s"
            )

    elapsed = time.time() - t_start
    append_progress(
        f"=== Qwen3-Max runner DONE {iso_now()} "
        f"elapsed={elapsed:.0f}s ok={counts['ok']} 10fail={counts['10fail']} skip={counts['skip']} ==="
    )
    SUMMARY_JSON.write_text(json.dumps({
        "status": "complete",
        "counts": counts,
        "tenfail_pairs": tenfail_pairs,
        "retry_distribution": retry_distribution,
        "elapsed_s": round(elapsed, 1),
        "started_at": iso_now(),
    }, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
