"""Judge API clients for GPT-5.4, Claude Sonnet 4.6, and experiment judges,
wrapped with retry and ledger persistence.

Judge configuration (models, temperature 0, prompt hashing, ledger fields) is
described in docs/emotion_dynamics_methodology.md §4-§5 and §10.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

from .env_loader import load_dotenv
from .ledger import (
    append_failure,
    append_ledger,
    make_raw_response_path,
    save_raw_response,
    utc_now_iso,
)
from .validators import ValidationError, parse_and_validate

# Side-effect: ensure API keys are loaded as soon as the client module is imported.
load_dotenv()


MAX_RETRIES = 5
INITIAL_BACKOFF_SEC = 2

# Pricing (USD per 1M tokens, provider list prices as of May 2026).
# Stored as $/1M for clarity; converted at use time when computing $/call.
PRICING_USD_PER_1M = {
    "gpt54":    {"input": 2.50, "output": 15.00},
    "sonnet46": {"input": 3.00, "output": 15.00},
    "deepseek_v4_pro": {"input": None, "output": None},
}


@dataclass
class CallContext:
    """Identifies one logical scoring call (segment x task x judge x sample)."""
    segment_uid: str
    article_uid: str
    source: str
    condition: Optional[str]
    original_article_id: str
    segmentation_K: int
    segment_idx: int
    segment_text: str
    task_id: str            # "vad" or "ekman7"
    judge_id: str           # "gpt54", "sonnet46", or experiment judge id
    sample_idx: int         # 0..4 for the stability samples, 0 elsewhere
    stage_subdir: str       # "stage1" | "stage2_K8" | "stage3_K16"
    prompt_template: str    # full prompt body, with literal "{SEGMENT_TEXT}" placeholder
    prompt_sha256: str


def render_prompt(template: str, segment_text: str) -> str:
    """Substitute {SEGMENT_TEXT} into the prompt template (single, literal replace)."""
    if "{SEGMENT_TEXT}" not in template:
        raise ValueError("Prompt template missing {SEGMENT_TEXT} placeholder.")
    return template.replace("{SEGMENT_TEXT}", segment_text)


# -----------------------------------------------------------------------------
# Per-judge API wrappers — each returns (output_text, raw_response_dict, extras).
# extras is a dict with token/model info to log into the ledger.
# -----------------------------------------------------------------------------


def call_gpt54(client, full_prompt: str) -> Tuple[str, Dict[str, Any], Dict[str, Any]]:
    """OpenAI Responses API call for gpt-5.4. Forces JSON object output.

    reasoning.effort='none' is used (gpt-5.4 does not accept 'minimal'; supported values
    are 'none', 'low', 'medium', 'high', 'xhigh'). See results/emotion_dynamics/llm_judge/judge_ledger/decisions.md.
    """
    response = client.responses.create(
        model="gpt-5.4",
        input=[{"role": "user", "content": full_prompt}],
        reasoning={"effort": "none"},
        text={"format": {"type": "json_object"}},
        max_output_tokens=512,
    )
    output_text = response.output_text
    raw = response.model_dump()
    usage = raw.get("usage") or {}
    # Reasoning tokens, when exposed, live inside output_tokens_details for the
    # Responses API. Capture defensively across possible shapes.
    details = usage.get("output_tokens_details") or {}
    reasoning_tokens = details.get("reasoning_tokens")
    extras = {
        "judge_model_string": "gpt-5.4",
        "actual_model_returned": raw.get("model"),
        "input_tokens": usage.get("input_tokens") or usage.get("prompt_tokens"),
        "output_tokens": usage.get("output_tokens") or usage.get("completion_tokens"),
        "reasoning_tokens": reasoning_tokens,
        "reasoning_effort": "none",
        "temperature": None,  # GPT-5 reasoning models: temperature is model-controlled
    }
    return output_text, raw, extras


def call_sonnet46(client, full_prompt: str) -> Tuple[str, Dict[str, Any], Dict[str, Any]]:
    """Anthropic Messages API call for claude-sonnet-4-6 with temperature=0."""
    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=512,
        temperature=0.0,
        messages=[{"role": "user", "content": full_prompt}],
    )
    # Concatenate all text blocks (almost always just one for JSON output).
    output_text = "".join(
        block.text for block in message.content if getattr(block, "type", None) == "text"
    )
    raw = message.model_dump()
    usage = raw.get("usage") or {}
    extras = {
        "judge_model_string": "claude-sonnet-4-6",
        "actual_model_returned": raw.get("model"),
        "input_tokens": usage.get("input_tokens"),
        "output_tokens": usage.get("output_tokens"),
        "reasoning_tokens": None,
        "reasoning_effort": None,
        "temperature": 0.0,
    }
    return output_text, raw, extras


def call_deepseek_v4_pro(client, full_prompt: str) -> Tuple[str, Dict[str, Any], Dict[str, Any]]:
    """DeepSeek OpenAI-compatible chat call for the V4 Pro judge experiment."""
    model = os.environ.get("DEEPSEEK_JUDGE_MODEL", "deepseek-v4-pro").strip() or "deepseek-v4-pro"
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": full_prompt}],
        max_tokens=512,
        temperature=0.0,
        response_format={"type": "json_object"},
        extra_body={"thinking": {"type": "disabled"}},
    )
    output_text = response.choices[0].message.content or ""
    raw = response.model_dump()
    usage = raw.get("usage") or {}
    details = usage.get("completion_tokens_details") or {}
    extras = {
        "judge_model_string": model,
        "actual_model_returned": raw.get("model"),
        "input_tokens": usage.get("prompt_tokens") or usage.get("input_tokens"),
        "output_tokens": usage.get("completion_tokens") or usage.get("output_tokens"),
        "reasoning_tokens": details.get("reasoning_tokens"),
        "reasoning_effort": None,
        "temperature": 0.0,
    }
    return output_text, raw, extras


JUDGE_FNS: Dict[str, Callable] = {
    "gpt54": call_gpt54,
    "sonnet46": call_sonnet46,
    "deepseek_v4_pro": call_deepseek_v4_pro,
}


# -----------------------------------------------------------------------------
# Retry wrapper
# -----------------------------------------------------------------------------


def execute_one_call(
    client,
    ctx: CallContext,
    project_root: Path,
    ledger_path: Path,
    failed_path: Path,
) -> Dict[str, Any]:
    """Run one (segment, task, judge, sample) call end-to-end:

    - render prompt
    - call API with up to MAX_RETRIES retries (exponential backoff)
    - parse + validate
    - persist raw response + ledger record
    Returns the ledger record (also written to disk).
    """
    judge_fn = JUDGE_FNS[ctx.judge_id]
    full_prompt = render_prompt(ctx.prompt_template, ctx.segment_text)

    last_error: Optional[str] = None
    for attempt in range(MAX_RETRIES):
        t0 = time.time()
        try:
            output_text, raw_response, extras = judge_fn(client, full_prompt)
            parsed = parse_and_validate(output_text, ctx.task_id)
            latency_ms = int((time.time() - t0) * 1000)

            raw_path = make_raw_response_path(
                project_root, ctx.judge_id, ctx.task_id, ctx.stage_subdir,
                ctx.segment_uid, ctx.sample_idx,
            )
            save_raw_response(raw_response, raw_path)

            record = {
                "timestamp_utc": utc_now_iso(),
                "segment_uid": ctx.segment_uid,
                "article_uid": ctx.article_uid,
                "original_article_id": ctx.original_article_id,
                "source": ctx.source,
                "condition": ctx.condition,
                "segmentation_K": ctx.segmentation_K,
                "segment_idx": ctx.segment_idx,
                "task_id": ctx.task_id,
                "judge_id": ctx.judge_id,
                "judge_model_string": extras["judge_model_string"],
                "actual_model_returned": extras["actual_model_returned"],
                "sample_idx": ctx.sample_idx,
                "prompt_sha256": ctx.prompt_sha256,
                "temperature": extras["temperature"],
                "reasoning_effort": extras["reasoning_effort"],
                "input_tokens": extras["input_tokens"],
                "output_tokens": extras["output_tokens"],
                "reasoning_tokens": extras.get("reasoning_tokens"),
                "latency_ms": latency_ms,
                "parsed_values": parsed,
                "retry_count": attempt,
                "status": "success",
                "raw_response_path": str(raw_path.relative_to(project_root)),
                "stage_subdir": ctx.stage_subdir,
            }
            append_ledger(record, ledger_path)
            return record

        except ValidationError as e:
            last_error = f"ValidationError: {e}"
            failure_rec = {
                "timestamp_utc": utc_now_iso(),
                "segment_uid": ctx.segment_uid,
                "task_id": ctx.task_id,
                "judge_id": ctx.judge_id,
                "sample_idx": ctx.sample_idx,
                "attempt": attempt,
                "error_class": "ValidationError",
                "error": str(e),
            }
            append_failure(failure_rec, failed_path)
            status_code = getattr(e, "status_code", None)
            if status_code == 402 or "Insufficient Balance" in str(e):
                return _terminal_record(ctx, "api_failure", last_error, attempt + 1, ledger_path)
            if attempt < MAX_RETRIES - 1:
                time.sleep(INITIAL_BACKOFF_SEC * (2 ** attempt))
                continue
            return _terminal_record(ctx, "parse_failure", last_error, attempt + 1, ledger_path)

        except Exception as e:
            last_error = f"{type(e).__name__}: {e}"
            failure_rec = {
                "timestamp_utc": utc_now_iso(),
                "segment_uid": ctx.segment_uid,
                "task_id": ctx.task_id,
                "judge_id": ctx.judge_id,
                "sample_idx": ctx.sample_idx,
                "attempt": attempt,
                "error_class": type(e).__name__,
                "error": str(e),
            }
            append_failure(failure_rec, failed_path)
            if attempt < MAX_RETRIES - 1:
                time.sleep(INITIAL_BACKOFF_SEC * (2 ** attempt))
                continue
            return _terminal_record(ctx, "api_failure", last_error, attempt + 1, ledger_path)

    # Unreachable (loop returns above)
    return _terminal_record(ctx, "api_failure", last_error or "unknown", MAX_RETRIES, ledger_path)


def _terminal_record(
    ctx: CallContext,
    status: str,
    error: str,
    attempts: int,
    ledger_path: Path,
) -> Dict[str, Any]:
    record = {
        "timestamp_utc": utc_now_iso(),
        "segment_uid": ctx.segment_uid,
        "article_uid": ctx.article_uid,
        "original_article_id": ctx.original_article_id,
        "source": ctx.source,
        "condition": ctx.condition,
        "segmentation_K": ctx.segmentation_K,
        "segment_idx": ctx.segment_idx,
        "task_id": ctx.task_id,
        "judge_id": ctx.judge_id,
        "sample_idx": ctx.sample_idx,
        "prompt_sha256": ctx.prompt_sha256,
        "retry_count": attempts,
        "status": status,
        "error": error,
        "stage_subdir": ctx.stage_subdir,
    }
    append_ledger(record, ledger_path)
    return record


# -----------------------------------------------------------------------------
# Client factories — read keys from env, fail loudly if missing.
# -----------------------------------------------------------------------------


def make_openai_client():
    """Create an OpenAI client; raise if OPENAI_API_KEY is not set."""
    from openai import OpenAI  # imported lazily so dry checks don't require the SDK at import time
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise RuntimeError("OPENAI_API_KEY is not set in the environment.")
    return OpenAI(api_key=key)


def make_anthropic_client():
    """Build a Sonnet 4.6 client using the direct Anthropic Messages API.

    A subset of the shipped ledger's Sonnet 4.6 records were routed through an
    OpenRouter Anthropic-compatible endpoint resolving to the same underlying
    model; per-call routing is recorded in the ledger. See
    docs/emotion_dynamics_methodology.md §11 and
    results/emotion_dynamics/llm_judge/judge_ledger/decisions.md.
    """
    import anthropic
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set in the environment.")
    return anthropic.Anthropic(api_key=key)


def make_deepseek_client():
    """Create a DeepSeek OpenAI-compatible client for the judge experiment."""
    from openai import OpenAI
    key = os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        raise RuntimeError("DEEPSEEK_API_KEY is not set in the environment.")
    base_url = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip()
    return OpenAI(api_key=key, base_url=base_url, timeout=60.0, max_retries=0)
