"""Run DeepSeek V4 Pro as a third judge for the distance evaluation track.

This experiment reuses the frozen distance prompt and 12-item Likert scale
unchanged. It writes one JSON file per article/run to:

  results/distance_evaluation/raw_judgments/deepseek_v4_pro/

The original GPT-5.4 and Sonnet 4.6 outputs are not modified.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Optional


REPO_ROOT = Path(__file__).resolve().parents[2]
EVAL_ROOT = REPO_ROOT / "results" / "distance_evaluation"
MANIFEST = REPO_ROOT / "data" / "distance_evaluation" / "article_manifest.csv"
PROMPT_TEMPLATE = REPO_ROOT / "prompts" / "distance_evaluation" / "prompt_template.txt"
SCALE_ITEMS = REPO_ROOT / "prompts" / "distance_evaluation" / "scale_items.json"

JUDGE_ID = "deepseek_v4_pro"
MODEL_ENV = "DEEPSEEK_JUDGE_MODEL"
DEFAULT_MODEL = "deepseek-v4-pro"
DEFAULT_BASE_URL = "https://api.deepseek.com"
RUNS = (1, 2, 3)
QITEMS = [f"Q{i}" for i in range(1, 13)]
SCALE_VERSION_TAG = "v3.4_frozen"

RAW_DIR = EVAL_ROOT / "raw_judgments" / JUDGE_ID
EXP_ROOT = EVAL_ROOT / "deepseek_v4_judge"
LOG_DIR = EXP_ROOT / "logs"
API_LOG = LOG_DIR / "api_call_log.csv"
ERROR_LOG = LOG_DIR / "error_log.csv"

LOG_FIELDS = [
    "timestamp_utc",
    "article_id",
    "source",
    "model",
    "condition",
    "topic",
    "judge",
    "judge_model_string",
    "actual_model_returned",
    "run",
    "scale_version",
    "status",
    "parse_ok",
    "latency_ms",
    "input_tokens",
    "output_tokens",
    "error_msg",
]

BATCH_FILTERS = {
    "human": lambda r: r["source"] == "human",
    "llm_batch1": lambda r: r["source"] == "llm" and r["model"] in ("gpt54", "deepseekchat", "qwen3max"),
    "llm_batch2": lambda r: r["source"] == "llm" and r["model"] in ("gemini31", "opus47", "sonnet46"),
    "all": lambda r: True,
}

JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)
print_lock = Lock()
log_lock = Lock()


@dataclass
class JudgeCall:
    article_id: str
    run: int
    model: str
    actual_model_returned: Optional[str]
    response_text: str
    parsed: Optional[dict]
    parse_ok: bool
    error_msg: str
    latency_ms: int
    input_tokens: Optional[int]
    output_tokens: Optional[int]


def status(msg: str) -> None:
    with print_lock:
        print(msg, flush=True)


def load_dotenv(path: Path = REPO_ROOT / ".env") -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        key, val = s.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def make_client():
    from openai import OpenAI

    load_dotenv()
    key = os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        raise RuntimeError("DEEPSEEK_API_KEY is not set.")
    base_url = os.environ.get("DEEPSEEK_BASE_URL", DEFAULT_BASE_URL).strip() or DEFAULT_BASE_URL
    return OpenAI(api_key=key, base_url=base_url, timeout=90.0, max_retries=0)


def fill_prompt(template: str, article_text: str) -> str:
    return template.replace("{article_text}", article_text)


def resolve_article_path(row: dict) -> Path:
    """Resolve historical manifest paths against the current release layout."""
    manifest_path = REPO_ROOT / row["file_path"]
    if manifest_path.exists():
        return manifest_path

    event_id = row["event_id"]
    if row["source"] == "human":
        p = REPO_ROOT / "data" / "human_articles" / "texts" / f"{event_id}.txt"
        if p.exists():
            return p

    model_dir = {
        "deepseekchat": "deepseek",
        "gpt54": "gpt54",
        "sonnet46": "sonnet46",
        "gemini31": "gemini31",
        "opus47": "opus47",
        "qwen3max": "qwen3max",
    }.get(row["model"], row["model"])
    candidates = [
        REPO_ROOT / "data" / "generations" / row["condition"] / model_dir / f"{event_id}.txt",
        REPO_ROOT / "data" / "generations" / model_dir / row["condition"] / f"{event_id}.txt",
    ]
    for p in candidates:
        if p.exists():
            return p
    raise FileNotFoundError(f"Cannot resolve article file for {row['article_id']} from {row['file_path']}")


def extract_json(text: str) -> dict:
    s = text.strip()
    m = JSON_FENCE_RE.search(s)
    if m:
        return json.loads(m.group(1))
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        pass
    a = s.find("{")
    b = s.rfind("}")
    if a >= 0 and b > a:
        return json.loads(s[a : b + 1])
    raise json.JSONDecodeError("no JSON object found", s, 0)


def normalize_parsed(obj: dict) -> dict:
    out = {}
    for q in QITEMS:
        if q not in obj or not isinstance(obj[q], dict):
            raise ValueError(f"missing or malformed {q}")
        score = obj[q].get("score")
        if isinstance(score, bool) or not isinstance(score, (int, float)):
            raise ValueError(f"{q}.score is not numeric")
        score_i = int(round(float(score)))
        if score_i < 1 or score_i > 5:
            raise ValueError(f"{q}.score out of range: {score!r}")
        rationale = obj[q].get("rationale", "")
        out[q] = {"score": score_i, "rationale": str(rationale)}
    return out


def raw_path(article_id: str, run: int) -> Path:
    return RAW_DIR / f"{article_id}_run{run}.json"


def existing_ok(article_id: str, run: int) -> bool:
    p = raw_path(article_id, run)
    if not p.exists():
        return False
    try:
        return bool(json.loads(p.read_text(encoding="utf-8")).get("parse_ok"))
    except Exception:
        return False


def save_raw(call: JudgeCall) -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "article_id": call.article_id,
        "judge": JUDGE_ID,
        "model": call.model,
        "actual_model_returned": call.actual_model_returned,
        "run": call.run,
        "parse_ok": call.parse_ok,
        "error_msg": call.error_msg,
        "latency_ms": call.latency_ms,
        "input_tokens": call.input_tokens,
        "output_tokens": call.output_tokens,
        "raw_response_text": call.response_text,
        "parsed": call.parsed,
    }
    raw_path(call.article_id, call.run).write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def append_log(call: JudgeCall, row: dict) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    new_file = not API_LOG.exists()
    rec = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "article_id": call.article_id,
        "source": row["source"],
        "model": row["model"],
        "condition": row["condition"],
        "topic": row["topic"],
        "judge": JUDGE_ID,
        "judge_model_string": call.model,
        "actual_model_returned": call.actual_model_returned or "",
        "run": call.run,
        "scale_version": SCALE_VERSION_TAG,
        "status": "ok" if call.parse_ok and not call.error_msg else "error",
        "parse_ok": call.parse_ok,
        "latency_ms": call.latency_ms,
        "input_tokens": call.input_tokens or "",
        "output_tokens": call.output_tokens or "",
        "error_msg": call.error_msg,
    }
    with log_lock:
        with API_LOG.open("a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=LOG_FIELDS, lineterminator="\n")
            if new_file:
                w.writeheader()
            w.writerow(rec)
        if call.error_msg:
            new_err = not ERROR_LOG.exists()
            with ERROR_LOG.open("a", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=LOG_FIELDS, lineterminator="\n")
                if new_err:
                    w.writeheader()
                w.writerow(rec)


def call_deepseek(client, article_id: str, article_text: str, run: int, template: str, max_tokens: int) -> JudgeCall:
    model = os.environ.get(MODEL_ENV, DEFAULT_MODEL).strip() or DEFAULT_MODEL
    prompt = fill_prompt(template, article_text)
    t0 = time.monotonic()
    response_text = ""
    actual_model = None
    in_t = out_t = None
    err = ""
    raw = None
    try:
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
                extra_body={"thinking": {"type": "disabled"}},
            )
        except TypeError:
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
            )
        response_text = response.choices[0].message.content or ""
        raw = response.model_dump()
        usage = raw.get("usage") or {}
        actual_model = raw.get("model")
        in_t = usage.get("prompt_tokens") or usage.get("input_tokens")
        out_t = usage.get("completion_tokens") or usage.get("output_tokens")
        parsed = normalize_parsed(extract_json(response_text))
        parse_ok = True
    except Exception as e:  # noqa: BLE001
        err = f"{type(e).__name__}: {e}"
        parsed = None
        parse_ok = False
    latency_ms = int((time.monotonic() - t0) * 1000)
    return JudgeCall(
        article_id=article_id,
        run=run,
        model=model,
        actual_model_returned=actual_model,
        response_text=response_text,
        parsed=parsed,
        parse_ok=parse_ok,
        error_msg=err,
        latency_ms=latency_ms,
        input_tokens=int(in_t) if in_t is not None else None,
        output_tokens=int(out_t) if out_t is not None else None,
    )


def call_with_retries(client, row: dict, run: int, template: str, max_tokens: int, api_retries: int) -> JudgeCall:
    article_text = resolve_article_path(row).read_text(encoding="utf-8").strip()
    last = None
    for attempt in range(api_retries + 1):
        last = call_deepseek(client, row["article_id"], article_text, run, template, max_tokens)
        if last.parse_ok:
            return last
        if attempt < api_retries:
            time.sleep(2.0 * (attempt + 1))
    return last


def load_manifest() -> list[dict]:
    with MANIFEST.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def select_rows(args: argparse.Namespace) -> list[dict]:
    rows = load_manifest()
    if args.smoke_test:
        human = next(r for r in rows if r["source"] == "human" and r["topic"] == "POL")
        llm = next(r for r in rows if r["source"] == "llm" and r["model"] == "gpt54")
        return [human, llm]
    rows = [r for r in rows if BATCH_FILTERS[args.batch](r)]
    if args.limit is not None:
        rows = rows[: args.limit]
    return rows


def run_one(client, row: dict, run: int, template: str, args: argparse.Namespace) -> JudgeCall:
    aid = row["article_id"]
    if existing_ok(aid, run):
        data = json.loads(raw_path(aid, run).read_text(encoding="utf-8"))
        return JudgeCall(
            article_id=aid,
            run=run,
            model=data.get("model", os.environ.get(MODEL_ENV, DEFAULT_MODEL)),
            actual_model_returned=data.get("actual_model_returned"),
            response_text=data.get("raw_response_text", ""),
            parsed=data.get("parsed"),
            parse_ok=True,
            error_msg="",
            latency_ms=int(data.get("latency_ms") or 0),
            input_tokens=data.get("input_tokens"),
            output_tokens=data.get("output_tokens"),
        )
    call = call_with_retries(client, row, run, template, args.max_tokens, args.api_retries)
    save_raw(call)
    append_log(call, row)
    return call


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", choices=list(BATCH_FILTERS), default="all")
    parser.add_argument("--smoke-test", action="store_true")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--runs", type=int, nargs="*", default=list(RUNS))
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--api-retries", type=int, default=4)
    parser.add_argument("--max-tokens", type=int, default=2500)
    parser.add_argument("--progress-every", type=int, default=25)
    args = parser.parse_args(argv)

    scale = json.loads(SCALE_ITEMS.read_text(encoding="utf-8"))
    if scale.get("version") != "v3.4":
        raise RuntimeError(f"Unexpected scale version: {scale.get('version')!r}")
    template = PROMPT_TEMPLATE.read_text(encoding="utf-8")
    rows = select_rows(args)
    runs = tuple(int(r) for r in args.runs)
    client = make_client()

    total = len(rows) * len(runs)
    status(
        f"DeepSeek V4 distance run: {len(rows)} articles x {len(runs)} runs = {total} calls; "
        f"model={os.environ.get(MODEL_ENV, DEFAULT_MODEL)}; concurrency={args.concurrency}"
    )

    started = time.time()
    done = ok = fail = skipped = 0
    futures = []
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        for row in rows:
            for run in runs:
                if existing_ok(row["article_id"], run):
                    skipped += 1
                futures.append(pool.submit(run_one, client, row, run, template, args))
        for fut in as_completed(futures):
            call = fut.result()
            done += 1
            ok += int(call.parse_ok)
            fail += int(not call.parse_ok)
            if (done % args.progress_every == 0) or done == total or not call.parse_ok:
                elapsed = time.time() - started
                rate = done / max(elapsed, 1e-6)
                eta_min = (total - done) / max(rate, 1e-6) / 60
                marker = "OK" if call.parse_ok else "FAIL"
                status(
                    f"[{marker}] {done}/{total} ok={ok} fail={fail} skipped={skipped} "
                    f"last={call.article_id} run{call.run} eta={eta_min:.1f}m"
                )

    fail_rate = fail / max(1, ok + fail)
    status(
        f"SUMMARY ok={ok} fail={fail} skipped={skipped} fail_rate={fail_rate:.2%} "
        f"wall={(time.time() - started)/60:.1f}m"
    )
    return 0 if fail == 0 else 4


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
