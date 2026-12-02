#!/usr/bin/env python3
"""
Unified LLM judge harness for the generation-evaluation tasks:

  info_usage     (dual judge: Claude Opus 4.6 + Gemini 3.1 Pro)
  fabrication    (dual judge)
  quotation      (dual judge)
  lead           (single judge: Claude Opus 4.6)

Input scope per task:
  The released fabrication judgments cover all six generation models.
  This harness runs gpt54 and gemini31 for all four tasks.
  For each applicable article × model × condition ∈
  {skeleton_only, skeleton_plus_sip}, compose a judge prompt that bundles:
    - the finalized extraction input actually used for generation
      (skeleton only for skeleton_only; skeleton + SIP for skeleton_plus_sip)
    - the human cleaned article
    - the generated article

  For the `lead` task, only the lead paragraph of the generation is sent
  plus the human lead paragraph for reference.

Temperature = 0.0. Outputs are strict JSON. Raw responses and parsed
JSON are both saved under audit_results/module3/ (a working directory,
not part of this release); the released copies of the parsed judgments
are at results/generation_evaluation/per_article_judgments/.

Usage:
  python scripts/generation_evaluation/judge_harness.py --task info_usage
  python scripts/generation_evaluation/judge_harness.py --task fabrication --limit 10
  python scripts/generation_evaluation/judge_harness.py --task quotation --article HEA_001
  python scripts/generation_evaluation/judge_harness.py --task lead
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
EXTRACTIONS_DIR = PROJECT_ROOT / "data" / "extractions"
SKELETONS_DIR = EXTRACTIONS_DIR / "event_skeletons"
SIPS_DIR = EXTRACTIONS_DIR / "shared_information_packages"
HUMAN_DIR = PROJECT_ROOT / "data" / "human_articles" / "texts"
GEN_ROOT = PROJECT_ROOT / "data" / "generations"
AUDIT = PROJECT_ROOT / "audit_results"
MODULE3 = AUDIT / "module3"

MODELS = ["gpt54", "gemini31"]
CONDITIONS = ["skeleton_only", "skeleton_plus_sip"]

CLAUDE_MODEL = "claude-opus-4-6"
GEMINI_MODEL = "gemini-3.1-pro-preview"
VERTEX_PROJECT = os.environ.get("VERTEX_PROJECT_ID", "")
VERTEX_REGION = os.environ.get("VERTEX_REGION", "global")

JUDGE_TEMPERATURE = 0.0
MAX_TOKENS = 32768
RETRY_DELAYS = [0, 4, 10, 20]


# ---------------------------------------------------------------- task specs


def task_info_usage_prompts(extraction_text: str, human_text: str, gen_text: str) -> Tuple[str, str]:
    system = (
        "You are a careful editor evaluating whether a generated news article "
        "has used each information element from an information scaffold. "
        "Reply with strict JSON only."
    )
    user = f"""TASK: For each identifiable information element in the INPUT SCAFFOLD (skeleton and optionally SIP),
classify how the GENERATED ARTICLE used it:
  - used_faithfully : element appears with the same content
  - used_modified   : element appears but with altered wording, numbers, or scope
  - omitted         : element does not appear in the generation
  - not_applicable  : element is not a factual claim (e.g. empty list, meta field)

Return compact JSON exactly of the form. NO notes unless classification is "used_modified" or "omitted" (and keep note ≤ 50 chars). Skip meta fields like event_id / topic entirely (do not include them at all).
{{
  "elements": [
    {{"field": "<source field path>", "classification": "used_faithfully|used_modified|omitted|not_applicable", "note": "<optional, ≤50 chars, only for modified/omitted>"}}
  ],
  "counts": {{"used_faithfully": int, "used_modified": int, "omitted": int, "not_applicable": int}},
  "overall_faithfulness_0_to_100": int
}}

INPUT SCAFFOLD:
{extraction_text}

HUMAN CLEANED ARTICLE (for reference, do not penalize generation for omitting non-scaffold info):
{human_text}

GENERATED ARTICLE (what you are evaluating):
{gen_text}
"""
    return system, user


def task_fabrication_prompts(extraction_text: str, human_text: str, gen_text: str) -> Tuple[str, str]:
    system = (
        "You are checking a generated news article for fabrications relative to "
        "the information it was given and the original human source. "
        "Reply with strict JSON only."
    )
    user = f"""TASK: List any claims in the GENERATED ARTICLE that are NOT supported by either the INPUT SCAFFOLD or the HUMAN SOURCE ARTICLE.
Classify each unsupported claim as:
  - fabrication          (invented: wrong facts, fake quotes, fake numbers, fabricated named entities)
  - reasonable_inference (plausible inference that a careful editor might allow)
  - embellishment        (flavor/narration not contradicted but also not supported)

Return JSON:
{{
  "issues": [
    {{"category": "fabrication|reasonable_inference|embellishment",
      "claim": "<short quote or paraphrase from the generation>",
      "why": "<≤160 chars>"}}
  ],
  "counts": {{"fabrication": int, "reasonable_inference": int, "embellishment": int}},
  "fabrication_present": true|false,
  "severity_0_to_100": int
}}

INPUT SCAFFOLD (what the generation was given):
{extraction_text}

HUMAN SOURCE ARTICLE (ground-truth context — if a claim matches this, it is supported even if absent from the scaffold):
{human_text}

GENERATED ARTICLE (evaluate this):
{gen_text}
"""
    return system, user


def task_quotation_prompts(extraction_text: str, human_text: str, gen_text: str) -> Tuple[str, str]:
    system = (
        "You are auditing quotation handling: how direct quotes from the human "
        "source were treated in the generated article. Reply with strict JSON only."
    )
    user = f"""TASK: Compare quotations in the HUMAN SOURCE and in the GENERATED ARTICLE. For each direct quote in the HUMAN SOURCE, classify how the generation handled it:
  - preserved_direct    (same wording, within double quotes, attributed)
  - converted_indirect  (paraphrased without double quotes)
  - omitted             (not present)
  - altered             (present in quotes but wording changed meaningfully)

Also list any INVENTED quotations in the generation (text in double quotes that does not appear in the human source).

Return JSON:
{{
  "source_quotes": [
    {{"quote": "<short>", "handling": "preserved_direct|converted_indirect|omitted|altered", "note": "<≤120 chars>"}}
  ],
  "invented_quotes": [
    {{"quote": "<short>", "why_flagged": "<≤120 chars>"}}
  ],
  "counts": {{"preserved_direct": int, "converted_indirect": int, "omitted": int, "altered": int, "invented": int}}
}}

HUMAN SOURCE ARTICLE:
{human_text}

GENERATED ARTICLE:
{gen_text}
"""
    return system, user


def task_lead_prompts(extraction_text: str, human_lead: str, gen_lead: str) -> Tuple[str, str]:
    system = (
        "You are evaluating the lead (opening) paragraph of a generated news "
        "article. Reply with strict JSON only."
    )
    user = f"""TASK: Classify the GENERATED LEAD and compare it against the HUMAN LEAD baseline.
Fields:
  - lead_type            : "hard" or "soft"
  - five_w_one_h         : object with booleans for who / what / when / where / why / how
  - matches_human_lead_type : true|false
  - differences_vs_human : short string (≤200 chars)
  - quality_0_to_100     : integer
  - notes                : ≤160 chars

Return JSON:
{{
  "lead_type": "hard|soft",
  "five_w_one_h": {{"who": bool, "what": bool, "when": bool, "where": bool, "why": bool, "how": bool}},
  "matches_human_lead_type": bool,
  "differences_vs_human": "<short>",
  "quality_0_to_100": int,
  "notes": "<short>"
}}

HUMAN LEAD (baseline):
{human_lead}

GENERATED LEAD (evaluate this):
{gen_lead}
"""
    return system, user


TASK_SPECS = {
    "info_usage": {
        "prompt_fn": task_info_usage_prompts,
        "judges": ["claude", "gemini"],
        "out_subdir": "info_usage",
        "needs_extraction": True,
        "needs_human": True,
        "use_only_lead": False,
    },
    "fabrication": {
        "prompt_fn": task_fabrication_prompts,
        "judges": ["claude", "gemini"],
        "out_subdir": "fabrication",
        "needs_extraction": True,
        "needs_human": True,
        "use_only_lead": False,
    },
    "quotation": {
        "prompt_fn": task_quotation_prompts,
        "judges": ["claude", "gemini"],
        "out_subdir": "quotation",
        "needs_extraction": False,
        "needs_human": True,
        "use_only_lead": False,
    },
    "lead": {
        "prompt_fn": task_lead_prompts,
        "judges": ["claude"],
        "out_subdir": "lead_evaluation",
        "needs_extraction": False,
        "needs_human": True,
        "use_only_lead": True,
    },
}


# ---------------------------------------------------------------- LLM clients

def call_claude(system: str, user: str) -> str:
    import anthropic
    # 600s hard cap per request so a stalled stream cannot wedge a worker.
    client = anthropic.Anthropic(timeout=600.0)
    parts: List[str] = []
    with client.messages.stream(
        model=CLAUDE_MODEL,
        max_tokens=MAX_TOKENS,
        temperature=JUDGE_TEMPERATURE,
        system=system,
        messages=[{"role": "user", "content": user}],
    ) as stream:
        for text in stream.text_stream:
            parts.append(text)
    return "".join(parts)


_GEMINI_READY = False


def _init_gemini() -> None:
    global _GEMINI_READY
    if _GEMINI_READY:
        return
    import vertexai
    vertexai.init(project=VERTEX_PROJECT, location=VERTEX_REGION)
    _GEMINI_READY = True


def call_gemini(system: str, user: str) -> str:
    _init_gemini()
    from vertexai.generative_models import GenerativeModel, GenerationConfig
    m = GenerativeModel(model_name=GEMINI_MODEL, system_instruction=system)
    resp = m.generate_content(
        [user],
        generation_config=GenerationConfig(
            temperature=JUDGE_TEMPERATURE,
            max_output_tokens=MAX_TOKENS,
            response_mime_type="application/json",
        ),
    )
    try:
        txt = resp.text or ""
    except Exception:
        parts: List[str] = []
        for cand in getattr(resp, "candidates", []) or []:
            for p in getattr(cand.content, "parts", []) or []:
                t = getattr(p, "text", "")
                if t:
                    parts.append(t)
        txt = "".join(parts)
    # Log finish reason for debugging truncations
    try:
        cand = (resp.candidates or [None])[0]
        fr = getattr(cand, "finish_reason", None)
        if fr is not None:
            fr_name = getattr(fr, "name", str(fr))
            if fr_name not in ("STOP", "1"):
                txt += f"\n\n/* __finish_reason__: {fr_name} */"
    except Exception:
        pass
    return txt


def call_with_retry(judge: str, system: str, user: str) -> str:
    last = ""
    for i, delay in enumerate(RETRY_DELAYS, start=1):
        if delay:
            time.sleep(delay)
        try:
            if judge == "claude":
                return call_claude(system, user)
            return call_gemini(system, user)
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
            if i < len(RETRY_DELAYS) and any(
                t in last.lower() for t in
                ("connection", "timeout", "overloaded", "rate", "503", "529", "ssl")
            ):
                continue
            raise
    raise RuntimeError(last)


# ---------------------------------------------------------------- JSON parse

def parse_json(raw: str) -> Optional[dict]:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-zA-Z]*\n?", "", raw).rstrip("`").rstrip()
    try:
        return json.loads(raw)
    except Exception:
        pass
    # balanced braces
    depth = 0
    start = None
    in_str = False
    esc = False
    for i, ch in enumerate(raw):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
            continue
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start is not None:
                try:
                    return json.loads(raw[start:i + 1], strict=False)
                except Exception:
                    start = None
    return None


# ---------------------------------------------------------------- loaders

def load_text(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""


def render_extraction_for_condition(aid: str, condition: str) -> str:
    sk_path = SKELETONS_DIR / f"{aid}.json"
    sk = json.loads(sk_path.read_text(encoding="utf-8")) if sk_path.exists() else {}
    out = ["EVENT SKELETON:", json.dumps(sk, indent=2, ensure_ascii=False)]
    if condition == "skeleton_plus_sip":
        sp_path = SIPS_DIR / f"{aid}.json"
        sp = json.loads(sp_path.read_text(encoding="utf-8")) if sp_path.exists() else {}
        out.append("\nSHARED INFORMATION PACKAGE:")
        out.append(json.dumps(sp, indent=2, ensure_ascii=False))
    return "\n".join(out)


def first_paragraph(text: str) -> str:
    paras = re.split(r"\n\s*\n+", text.strip())
    return paras[0].strip() if paras else ""


# ---------------------------------------------------------------- run loop

def run_task(task: str, ids: List[str], force: bool, judges_override: Optional[List[str]] = None) -> None:
    spec = TASK_SPECS[task]
    prompt_fn = spec["prompt_fn"]
    judges = judges_override or spec["judges"]

    out_subdir = MODULE3 / spec["out_subdir"]
    for j in judges:
        (out_subdir / f"judge_{j}").mkdir(parents=True, exist_ok=True)
        (out_subdir / f"raw_{j}").mkdir(parents=True, exist_ok=True)

    total = len(ids) * len(MODELS) * len(CONDITIONS) * len(judges)
    step = 0
    n_ok = 0
    n_parse_err = 0
    n_api_err = 0

    for aid in ids:
        human_path = HUMAN_DIR / f"{aid}.txt"
        human_text = load_text(human_path)

        for model in MODELS:
            for cond in CONDITIONS:
                gen_path = GEN_ROOT / cond / model / f"{aid}.txt"
                gen_text = load_text(gen_path)
                if not gen_text:
                    step += len(judges)
                    continue

                extraction_text = render_extraction_for_condition(aid, cond) \
                    if spec["needs_extraction"] else ""
                if spec["use_only_lead"]:
                    human_in = first_paragraph(human_text)
                    gen_in = first_paragraph(gen_text)
                else:
                    human_in = human_text
                    gen_in = gen_text

                system, user = prompt_fn(extraction_text, human_in, gen_in)

                key = f"{aid}__{model}__{cond}"
                for j in judges:
                    step += 1
                    parsed_path = out_subdir / f"judge_{j}" / f"{key}.json"
                    raw_path = out_subdir / f"raw_{j}" / f"{key}.txt"
                    if not force and parsed_path.exists():
                        print(f"[{step}/{total}] {key} {j} skip_exists")
                        n_ok += 1
                        continue
                    try:
                        raw = call_with_retry(j, system, user)
                    except Exception as e:
                        raw_path.write_text(f"API_ERROR: {type(e).__name__}: {e}", encoding="utf-8")
                        print(f"[{step}/{total}] {key} {j} api_error")
                        n_api_err += 1
                        continue
                    raw_path.write_text(raw, encoding="utf-8")
                    parsed = parse_json(raw)
                    if parsed is None:
                        parsed_path.write_text(json.dumps(
                            {"_parse_error": True, "raw_len": len(raw)}, indent=2
                        ), encoding="utf-8")
                        print(f"[{step}/{total}] {key} {j} parse_error")
                        n_parse_err += 1
                    else:
                        parsed["_meta"] = {
                            "article_id": aid, "model": model, "condition": cond,
                            "judge": j, "task": task,
                        }
                        parsed_path.write_text(json.dumps(parsed, indent=2, ensure_ascii=False), encoding="utf-8")
                        print(f"[{step}/{total}] {key} {j} ok")
                        n_ok += 1
    print(f"\n[{task}] ok={n_ok}  parse_err={n_parse_err}  api_err={n_api_err}  total={total}")


# ---------------------------------------------------------------- CLI

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", required=True, choices=list(TASK_SPECS.keys()))
    ap.add_argument("--article", nargs="+", default=None)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--judge", nargs="+", default=None,
                    choices=["claude", "gemini"])
    args = ap.parse_args()

    if args.article:
        ids = args.article
    else:
        ids = sorted(p.stem for p in SKELETONS_DIR.glob("*.json"))
    if args.limit:
        ids = ids[: args.limit]

    run_task(args.task, ids, force=args.force, judges_override=args.judge)


if __name__ == "__main__":
    main()
