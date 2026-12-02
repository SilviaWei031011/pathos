"""Shared library for the Distance Evaluation judge pipeline.

Responsibilities:
- load .env keys, scale_items, prompt_template
- read article text given a project-relative path
- call OpenAI and Anthropic judges with the configured params
- robustly extract JSON from the response (markdown fences, prefixed text, etc.)
- save raw responses to disk and append a structured row to api_call_log.csv

Design notes:
- The prompt template contains literal JSON braces, so we MUST use str.replace
  (not str.format) for the {article_text} placeholder.
- temperature is sent as configured; if a provider rejects (model, temperature)
  combos, the error surfaces in the call log rather than being silently swallowed.
"""
from __future__ import annotations

import csv
import json
import os
import re
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parents[2]
EVAL_ROOT = REPO_ROOT / "results" / "distance_evaluation"
PROMPTS_DIR = REPO_ROOT / "prompts" / "distance_evaluation"
LOG_DIR = EVAL_ROOT / "logs"
API_CALL_LOG = LOG_DIR / "api_call_log.csv"
ERROR_LOG = LOG_DIR / "error_log.csv"

LOG_FIELDS = [
    "timestamp_utc",
    "stage",
    "judge",
    "article_id",
    "run",
    "status",
    "parse_ok",
    "latency_ms",
    "input_tokens",
    "output_tokens",
    "model",
    "error_msg",
]


# -------- env / config loading --------

def load_dotenv_into_environ(path: Path = REPO_ROOT / ".env") -> None:
    """Tiny dotenv parser; only sets keys not already in os.environ."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def load_run_config() -> dict:
    return json.loads(Path(__file__).with_name("run_config.json").read_text())


def load_scale_items() -> dict:
    return json.loads((PROMPTS_DIR / "scale_items.json").read_text())


def load_prompt_template() -> str:
    return (PROMPTS_DIR / "prompt_template.txt").read_text()


def fill_prompt(template: str, article_text: str) -> str:
    return template.replace("{article_text}", article_text)


def read_article(rel_path: str) -> str:
    return (REPO_ROOT / rel_path).read_text().strip()


# -------- JSON extraction --------

JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


def extract_json(text: str) -> dict:
    """Robustly extract a JSON object from a model response.

    Strategy:
    1. If the text contains a ```json ... ``` fence, parse the first fenced block.
    2. Otherwise try to parse the whole text.
    3. Otherwise locate the first '{' and the last '}' and parse that slice.
    """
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


# -------- API call wrappers --------

@dataclass
class JudgeCall:
    judge: str
    article_id: str
    run: int
    model: str
    response_text: str
    parsed: Optional[dict]
    parse_ok: bool
    error_msg: str
    latency_ms: int
    input_tokens: Optional[int]
    output_tokens: Optional[int]


def _get_openai_client():
    from openai import OpenAI
    return OpenAI()


def _get_anthropic_client():
    from anthropic import Anthropic
    return Anthropic()


def call_openai(client, model: str, prompt: str, temperature: float, top_p: float, max_tokens: int) -> tuple[str, int, int]:
    # Newer OpenAI models use max_completion_tokens; older use max_tokens.
    # Try the new param first; on TypeError, fall back.
    try:
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=temperature,
            top_p=top_p,
            max_completion_tokens=max_tokens,
        )
    except TypeError:
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=temperature,
            top_p=top_p,
            max_tokens=max_tokens,
        )
    text = resp.choices[0].message.content or ""
    in_t = getattr(resp.usage, "prompt_tokens", 0) if resp.usage else 0
    out_t = getattr(resp.usage, "completion_tokens", 0) if resp.usage else 0
    return text, int(in_t), int(out_t)


def call_anthropic(client, model: str, prompt: str, temperature: float, top_p, max_tokens: int) -> tuple[str, int, int]:
    # Sonnet 4.6 rejects (temperature, top_p) being set together.
    # Pass only the non-null sampling controls.
    kwargs = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": [{"role": "user", "content": prompt}],
    }
    if top_p is not None:
        kwargs["top_p"] = top_p
    resp = client.messages.create(**kwargs)
    text = "".join(block.text for block in resp.content if hasattr(block, "text"))
    in_t = resp.usage.input_tokens
    out_t = resp.usage.output_tokens
    return text, int(in_t), int(out_t)


def make_call(
    judge_name: str,
    judge_cfg: dict,
    article_id: str,
    article_text: str,
    run: int,
    prompt_template: str,
    openai_client=None,
    anthropic_client=None,
) -> JudgeCall:
    prompt = fill_prompt(prompt_template, article_text)
    t0 = time.monotonic()
    response_text = ""
    in_t = out_t = 0
    err = ""
    try:
        if judge_cfg["provider"] == "openai":
            response_text, in_t, out_t = call_openai(
                openai_client,
                judge_cfg["model"],
                prompt,
                judge_cfg["temperature"],
                judge_cfg["top_p"],
                judge_cfg["max_tokens"],
            )
        elif judge_cfg["provider"] == "anthropic":
            response_text, in_t, out_t = call_anthropic(
                anthropic_client,
                judge_cfg["model"],
                prompt,
                judge_cfg["temperature"],
                judge_cfg["top_p"],
                judge_cfg["max_tokens"],
            )
        else:
            raise ValueError(f"unknown provider: {judge_cfg['provider']}")
    except Exception as e:  # noqa: BLE001
        err = f"{type(e).__name__}: {e}"
    latency_ms = int((time.monotonic() - t0) * 1000)

    parsed = None
    parse_ok = False
    if response_text and not err:
        try:
            parsed = extract_json(response_text)
            parse_ok = True
        except Exception as e:  # noqa: BLE001
            err = f"JSONDecodeError: {e}"

    return JudgeCall(
        judge=judge_name,
        article_id=article_id,
        run=run,
        model=judge_cfg["model"],
        response_text=response_text,
        parsed=parsed,
        parse_ok=parse_ok,
        error_msg=err,
        latency_ms=latency_ms,
        input_tokens=in_t or None,
        output_tokens=out_t or None,
    )


# -------- persistence --------

def raw_response_path(stage: str, judge: str, article_id: str, run: int) -> Path:
    """Return the canonical raw-response path.

    The stage parameter does not affect the resolved path; all raw
    judgments live under results/distance_evaluation/raw_judgments/.
    """
    return EVAL_ROOT / "raw_judgments" / judge / f"{article_id}_run{run}.json"


def save_raw_response(call: JudgeCall, stage: str) -> Path:
    p = raw_response_path(stage, call.judge, call.article_id, call.run)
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
    return p


def append_call_log(call: JudgeCall, stage: str) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    new_file = not API_CALL_LOG.exists()
    row = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "stage": stage,
        "judge": call.judge,
        "article_id": call.article_id,
        "run": call.run,
        "status": "ok" if (call.parse_ok and not call.error_msg) else "error",
        "parse_ok": call.parse_ok,
        "latency_ms": call.latency_ms,
        "input_tokens": call.input_tokens or "",
        "output_tokens": call.output_tokens or "",
        "model": call.model,
        "error_msg": call.error_msg,
    }
    with API_CALL_LOG.open("a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=LOG_FIELDS, lineterminator="\n")
        if new_file:
            writer.writeheader()
        writer.writerow(row)
    if call.error_msg:
        new_err = not ERROR_LOG.exists()
        with ERROR_LOG.open("a", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=LOG_FIELDS, lineterminator="\n")
            if new_err:
                writer.writeheader()
            writer.writerow(row)


def get_clients() -> tuple:
    """Return (openai_client, anthropic_client) after loading .env."""
    load_dotenv_into_environ()
    return _get_openai_client(), _get_anthropic_client()
