"""Full-run driver for the distance evaluation.

Usage:
    python3 scripts/distance_evaluation/run_full.py --batch human
    python3 scripts/distance_evaluation/run_full.py --batch llm_batch1
    python3 scripts/distance_evaluation/run_full.py --batch llm_batch2
    python3 scripts/distance_evaluation/run_full.py --smoke-test

Batches:
    human       : all source==human articles                            (90  articles)
    llm_batch1  : models = gpt54, deepseekchat, qwen3max                (540 articles)
    llm_batch2  : models = gemini31, opus47, sonnet46                   (540 articles)

Each article × each judge × 3 runs. Idempotent (skip parse_ok=True files).
Retries: 1 for JSON parse failure, 2 for API errors. Two judges in parallel.
Logs every call to logs/api_call_log.csv.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

sys.path.insert(0, str(Path(__file__).parent))

from judge_lib import (  # noqa: E402
    EVAL_ROOT,
    REPO_ROOT,
    get_clients,
    load_prompt_template,
    load_run_config,
    load_scale_items,
    make_call,
    read_article,
)

SCALE_VERSION_TAG = "v3.4_frozen"

RAW_DIR = EVAL_ROOT / "raw_judgments"
QUALITY_DIR = EVAL_ROOT / "quality"
ITEM_DIR = EVAL_ROOT / "scores"
DIM_DIR = EVAL_ROOT / "scores"
ANALYSIS_DIR = EVAL_ROOT / "scores"

LOG_DIR = EVAL_ROOT / "logs"
API_CALL_LOG = LOG_DIR / "api_call_log.csv"
ERROR_LOG = LOG_DIR / "error_log.csv"

MANIFEST = REPO_ROOT / "data" / "distance_evaluation" / "article_manifest.csv"

# Log schema for the full run.
FULL_LOG_FIELDS = [
    "timestamp",
    "article_id",
    "source",
    "model",
    "condition",
    "topic",
    "judge",
    "run",
    "scale_version",
    "status",
    "latency_ms",
    "input_tokens",
    "output_tokens",
    "error_msg",
]

RUNS = (1, 2, 3)
PARSE_RETRIES = 1
API_RETRIES = 2

BATCH_FILTERS = {
    "human": lambda r: r["source"] == "human",
    "llm_batch1": lambda r: r["source"] == "llm" and r["model"] in ("gpt54", "deepseekchat", "qwen3max"),
    "llm_batch2": lambda r: r["source"] == "llm" and r["model"] in ("gemini31", "opus47", "sonnet46"),
}

print_lock = Lock()
log_lock = Lock()


def status_line(msg: str) -> None:
    with print_lock:
        print(msg, flush=True)


def raw_path(judge: str, article_id: str, run: int) -> Path:
    return RAW_DIR / judge / f"{article_id}_run{run}.json"


def existing_ok(judge: str, article_id: str, run: int) -> bool:
    p = raw_path(judge, article_id, run)
    if not p.exists():
        return False
    try:
        return bool(json.loads(p.read_text()).get("parse_ok"))
    except Exception:
        return False


def save_raw(call) -> None:
    p = raw_path(call.judge, call.article_id, call.run)
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "article_id": call.article_id,
        "judge": call.judge,
        "model": call.model,
        "run": call.run,
        "parse_ok": call.parse_ok,
        "error_msg": call.error_msg,
        "latency_ms": call.latency_ms,
        "input_tokens": call.input_tokens,
        "output_tokens": call.output_tokens,
        "raw_response_text": call.response_text,
        "parsed": call.parsed,
    }
    p.write_text(json.dumps(payload, indent=2, ensure_ascii=False))


def append_log(call, article_meta) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    new_file = not API_CALL_LOG.exists()
    row = {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "article_id": call.article_id,
        "source": article_meta["source"],
        "model": article_meta["model"],
        "condition": article_meta["condition"],
        "topic": article_meta["topic"],
        "judge": call.judge,
        "run": call.run,
        "scale_version": SCALE_VERSION_TAG,
        "status": "ok" if (call.parse_ok and not call.error_msg) else "error",
        "latency_ms": call.latency_ms,
        "input_tokens": call.input_tokens or "",
        "output_tokens": call.output_tokens or "",
        "error_msg": call.error_msg,
    }
    with API_CALL_LOG.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FULL_LOG_FIELDS, lineterminator="\n")
        if new_file:
            w.writeheader()
        w.writerow(row)
    if call.error_msg:
        new_err = not ERROR_LOG.exists()
        with ERROR_LOG.open("a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FULL_LOG_FIELDS, lineterminator="\n")
            if new_err:
                w.writeheader()
            w.writerow(row)


def call_with_retries(judge_name, judge_cfg, aid, article_text, run, template, openai_client, anthropic_client):
    last = None
    for attempt in range(API_RETRIES + 1):
        last = make_call(
            judge_name=judge_name,
            judge_cfg=judge_cfg,
            article_id=aid,
            article_text=article_text,
            run=run,
            prompt_template=template,
            openai_client=openai_client,
            anthropic_client=anthropic_client,
        )
        if last.parse_ok:
            return last
        if last.error_msg.startswith("JSONDecodeError") and attempt < PARSE_RETRIES:
            time.sleep(1.0)
            continue
        if last.error_msg and not last.error_msg.startswith("JSONDecodeError") and attempt < API_RETRIES:
            time.sleep(2.0 * (attempt + 1))
            continue
        break
    return last


def run_judge(judge_name, judge_cfg, sample_rows, openai_client, anthropic_client, template, runs):
    n_total = len(sample_rows) * len(runs)
    n_done = n_skipped = n_ok = n_fail = 0
    t0 = time.monotonic()
    last_checkpoint_logged = 0
    for row in sample_rows:
        aid = row["article_id"]
        try:
            article_text = read_article(row["file_path"])
        except FileNotFoundError as e:
            status_line(f"[{judge_name}] MISSING ARTICLE FILE {aid}: {e}")
            for run in runs:
                n_done += 1
                n_fail += 1
            continue
        for run in runs:
            n_done += 1
            if existing_ok(judge_name, aid, run):
                n_skipped += 1
                n_ok += 1
                if n_done % 50 == 0:
                    status_line(f"[{judge_name}] {n_done}/{n_total} (skipped {n_skipped} cached)")
                continue
            call = call_with_retries(
                judge_name, judge_cfg, aid, article_text, run, template,
                openai_client, anthropic_client,
            )
            save_raw(call)
            with log_lock:
                append_log(call, row)
            if call.parse_ok:
                n_ok += 1
                if n_done % 25 == 0 or n_done == n_total:
                    status_line(
                        f"[{judge_name}] {n_done}/{n_total} OK   {aid} run{run} "
                        f"({call.latency_ms} ms)"
                    )
            else:
                n_fail += 1
                status_line(
                    f"[{judge_name}] {n_done}/{n_total} FAIL {aid} run{run}  err={call.error_msg[:200]}"
                )
            # checkpoint summary every 50 calls
            if n_done - last_checkpoint_logged >= 50:
                last_checkpoint_logged = n_done
                status_line(
                    f"[{judge_name}] CHECKPOINT  {n_done}/{n_total}  ok={n_ok}  fail={n_fail}  "
                    f"skipped={n_skipped}  elapsed={(time.monotonic()-t0)/60:.1f} min"
                )
    return {
        "judge": judge_name,
        "total": n_total,
        "ok": n_ok,
        "fail": n_fail,
        "skipped": n_skipped,
        "elapsed_sec": time.monotonic() - t0,
    }


def filter_manifest(batch: str) -> list[dict]:
    with MANIFEST.open() as f:
        rows = list(csv.DictReader(f))
    flt = BATCH_FILTERS[batch]
    return [r for r in rows if flt(r)]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--batch", choices=list(BATCH_FILTERS.keys()))
    g.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args(argv)

    cfg = load_run_config()
    template = load_prompt_template()
    scale = load_scale_items()
    if scale.get("version") != "v3.4":
        print(f"FATAL: scale_items version is {scale.get('version')!r}, expected v3.4", file=sys.stderr)
        return 2
    if cfg["reverse_scored_items"] != ["Q2", "Q4", "Q7", "Q11"]:
        print(f"FATAL: reverse list is {cfg['reverse_scored_items']!r}", file=sys.stderr)
        return 2

    openai_client, anthropic_client = get_clients()

    if args.smoke_test:
        # 2 articles (1 human + 1 LLM) × 2 judges × 1 run = 4 calls
        with MANIFEST.open() as f:
            all_rows = list(csv.DictReader(f))
        human = next(r for r in all_rows if r["source"] == "human" and r["topic"] == "POL")
        llm = next(r for r in all_rows if r["source"] == "llm" and r["model"] == "gpt54")
        sample_rows = [human, llm]
        runs_to_use = (1,)
        status_line(
            f"SMOKE TEST: 2 articles ({human['article_id']}, {llm['article_id']}) "
            f"× {len(cfg['judges'])} judges × 1 run = "
            f"{len(sample_rows) * len(cfg['judges'])} calls"
        )
    else:
        sample_rows = filter_manifest(args.batch)
        runs_to_use = RUNS
        n_calls = len(sample_rows) * len(cfg["judges"]) * len(runs_to_use)
        status_line(
            f"FULL RUN batch={args.batch}: {len(sample_rows)} articles × "
            f"{len(cfg['judges'])} judges × {len(runs_to_use)} runs = {n_calls} calls"
        )

    # ensure scaffolding directories
    for d in (RAW_DIR, QUALITY_DIR, ITEM_DIR, DIM_DIR, ANALYSIS_DIR, LOG_DIR):
        d.mkdir(parents=True, exist_ok=True)

    t0 = time.monotonic()
    results: list[dict] = []
    with ThreadPoolExecutor(max_workers=len(cfg["judges"])) as pool:
        futures = {
            pool.submit(
                run_judge, jname, jcfg, sample_rows, openai_client, anthropic_client,
                template, runs_to_use,
            ): jname
            for jname, jcfg in cfg["judges"].items()
        }
        for fut in as_completed(futures):
            results.append(fut.result())
    total_elapsed = time.monotonic() - t0

    label = "SMOKE TEST" if args.smoke_test else f"BATCH {args.batch}"
    status_line(f"\n===== {label} SUMMARY =====")
    grand_ok = grand_fail = grand_skipped = 0
    for r in sorted(results, key=lambda r: r["judge"]):
        status_line(
            f"  {r['judge']:>10s}: ok={r['ok']:4d}  fail={r['fail']:3d}  skipped={r['skipped']:4d}  "
            f"elapsed={r['elapsed_sec']/60:5.1f} min"
        )
        grand_ok += r["ok"]
        grand_fail += r["fail"]
        grand_skipped += r["skipped"]
    fail_rate = grand_fail / max(1, grand_ok + grand_fail)
    status_line(
        f"  TOTAL: ok={grand_ok}  fail={grand_fail}  skipped={grand_skipped}  "
        f"fail_rate={fail_rate*100:.2f}%  wall={total_elapsed/60:.1f} min"
    )
    if not args.smoke_test and fail_rate > 0.05:
        status_line(f"!! WARNING: fail_rate {fail_rate*100:.2f}% > 5% — STOP and report before continuing")
        return 5
    return 0 if grand_fail == 0 else 4


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
