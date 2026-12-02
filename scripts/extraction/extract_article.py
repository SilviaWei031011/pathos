#!/usr/bin/env python3
"""Extract event skeleton and shared information package from the 90 human articles.

This script reads a human news article fulltext and uses an LLM API to produce
structured extraction outputs:
  - event_skeletons/{final_id}.json
  - shared_information_packages/{final_id}.json

Both outputs are saved under data/extractions/ in split layout.

--article accepts a final_id (e.g. POL_001), resolved through
data/human_articles/sources.csv to locate fulltext and metadata.

Usage:

  # Inspect the GPT-5.4 extraction inputs without calling the API:
  python3 scripts/extraction/extract_article.py --article POL_001 --provider openai --model gpt-5.4 --dry-run

  # Extract one article with GPT-5.4:
  python3 scripts/extraction/extract_article.py --article POL_001 --provider openai --model gpt-5.4

  # Extract all 90 articles with GPT-5.4:
  python3 scripts/extraction/extract_article.py --batch-all --provider openai --model gpt-5.4

  # Overwrite existing extraction outputs for one article:
  python3 scripts/extraction/extract_article.py --article POL_001 --provider openai --model gpt-5.4 --force

Environment:
  ANTHROPIC_API_KEY    — required for --provider anthropic (direct API, default)
  OPENAI_API_KEY       — required for --provider openai
  VERTEX_PROJECT_ID    — required for --provider vertex (your GCP project ID)
  VERTEX_REGION        — optional for --provider vertex (default: us-east1; try "global" for widest availability)
  EXTRACTION_MODEL     — override default model for any provider (optional)

Vertex AI prerequisites:
  pip install "anthropic[vertex]"
  gcloud auth application-default login
  # Ensure the Claude model API is enabled in your GCP project:
  # https://console.cloud.google.com/vertex-ai/model-garden
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# Project paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROMPTS_DIR = PROJECT_ROOT / "prompts" / "extraction"
EXTRACTIONS_DIR = PROJECT_ROOT / "data" / "extractions"
SKELETONS_DIR = EXTRACTIONS_DIR / "event_skeletons"
SIPS_DIR = EXTRACTIONS_DIR / "shared_information_packages"
FULLTEXTS_DIR = PROJECT_ROOT / "data" / "human_articles" / "texts"
SOURCES_CSV = PROJECT_ROOT / "data" / "human_articles" / "sources.csv"

SKELETON_PROMPT_PATH = PROMPTS_DIR / "extract_event_skeleton.md"
SIP_PROMPT_PATH = PROMPTS_DIR / "extract_shared_information_package.md"

# ---------------------------------------------------------------------------
# Defaults
# ---------------------------------------------------------------------------
DEFAULT_PROVIDER = "anthropic"
DEFAULT_MODEL = "claude-sonnet-4-6"           # direct Anthropic API model ID
DEFAULT_VERTEX_MODEL = "claude-sonnet-4-6"    # Claude 4.x on Vertex uses plain ID (no @date)
DEFAULT_VERTEX_REGION = "us-east1"            # valid Vertex region; use "global" for widest availability
MAX_TOKENS = 4096
SIP_MAX_TOKENS = 16000      # SIP needs more headroom; reasoning models exhaust 4096 on thinking alone
SIP_REASONING_EFFORT = "low"  # cap reasoning token use on OpenAI reasoning models (o-series, gpt-5.x)
API_DELAY = 1.0  # seconds between API calls

# Fixed SIP constraints injected by the script after model response.
# Keeping these out of the prompt saves ~200 chars of model output per call.
FIXED_SIP_CONSTRAINTS: Dict[str, Any] = {
    "genre": "reported journalistic article",
    "factual_boundary": "no invented facts beyond what is provided",
    "target_word_count": {"min": 700, "max": 1600},
    "excluded_modes": ["fiction", "creative writing", "personal essay"],
}

# ---------------------------------------------------------------------------
# Fulltext resolution
# ---------------------------------------------------------------------------

def find_fulltext(final_id: str) -> Optional[Path]:
    """Return the fulltext path for a final_id, or None if missing."""
    txt_path = FULLTEXTS_DIR / f"{final_id}.txt"
    return txt_path if txt_path.exists() else None


def sanitize_article_text(text: str) -> str:
    """Strip characters that cause OpenAI to reject the request body with HTTP 400.

    Null bytes and ASCII control characters other than tab/newline/carriage-return
    are invalid inside JSON strings. The OpenAI API rejects requests whose body
    contains them with "We could not parse the JSON body of your request."
    """
    text = text.replace("\x00", "")
    text = re.sub(r"[\x01-\x08\x0b\x0c\x0e-\x1f]", "", text)
    return text


def _save_debug(out_dir: Path, prefix: str, raw: str, exc: Exception) -> None:
    """Save raw LLM response and error info for later inspection.

    Called whenever skeleton or SIP extraction fails so that nothing is lost.
    Creates {prefix}_raw.txt (the raw response, possibly empty) and
    {prefix}_error.txt (the exception type and message).
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_path = out_dir / f"{prefix}_raw.txt"
    err_path = out_dir / f"{prefix}_error.txt"
    raw_path.write_text(raw, encoding="utf-8")
    err_path.write_text(f"{type(exc).__name__}: {exc}\n", encoding="utf-8")
    print(f"  Debug saved: {raw_path.name}  ({len(raw)} chars raw), {err_path.name}")


def resolve_final_id(final_id: str) -> Optional[Dict[str, str]]:
    """Look up a final_id in data/human_articles/sources.csv.

    Returns a dict with keys: final_id, topic, topic_code, outlet, title,
    url, publication_date, word_count, original_candidate_id.
    Returns None if not found.
    """
    if not SOURCES_CSV.exists():
        return None

    with SOURCES_CSV.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("final_id", "").strip() == final_id:
                return row
    return None


# ---------------------------------------------------------------------------
# Prompt construction
# ---------------------------------------------------------------------------

def build_extraction_prompt(prompt_template: str, article_text: str,
                            final_id: str, topic: str) -> str:
    """Build a complete extraction prompt from template + article."""
    prompt = prompt_template.strip()
    prompt += "\n\n---\n\n"
    prompt += f"## Article Metadata\n\n"
    prompt += f"- final_id: {final_id}\n"
    prompt += f"- topic: {topic}\n\n"
    prompt += f"## Article Text\n\n{article_text.strip()}\n"
    return prompt


# ---------------------------------------------------------------------------
# API callers
# ---------------------------------------------------------------------------

def call_anthropic(prompt: str, model: str, max_tokens: int = MAX_TOKENS, **kwargs) -> str:
    """Call Anthropic Messages API. Returns the text response."""
    try:
        import anthropic
    except ImportError:
        print("ERROR: 'anthropic' package not installed. Run: pip install anthropic")
        sys.exit(1)

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("ERROR: ANTHROPIC_API_KEY environment variable not set.")
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)
    message = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": prompt}],
    )
    return message.content[0].text


def call_openai(prompt: str, model: str, max_tokens: int = MAX_TOKENS,
                reasoning_effort: Optional[str] = None, **kwargs) -> str:
    """Call OpenAI Chat Completions API. Returns the text response.

    reasoning_effort: pass "low"/"medium"/"high" for OpenAI reasoning models
      (o-series, gpt-5.x) to cap thinking-token use and preserve output budget.

    Raises RuntimeError with a diagnostic message for:
    - HTTP 400 request-body rejection (control characters in prompt)
    - None content (content filter / safety refusal)
    - Empty-string content (truncation or silent filter)
    """
    try:
        import openai
    except ImportError:
        print("ERROR: 'openai' package not installed. Run: pip install openai")
        sys.exit(1)

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        print("ERROR: OPENAI_API_KEY environment variable not set.")
        sys.exit(1)

    create_kwargs: Dict[str, Any] = {
        "model": model,
        "max_completion_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt}],
    }
    if reasoning_effort is not None:
        create_kwargs["reasoning_effort"] = reasoning_effort

    client = openai.OpenAI(api_key=api_key)
    try:
        response = client.chat.completions.create(**create_kwargs)
    except Exception as exc:
        exc_str = str(exc)
        if "400" in exc_str and any(w in exc_str.lower() for w in ("parse", "json", "body")):
            raise RuntimeError(
                f"OpenAI rejected the request body (HTTP 400). "
                f"The prompt likely contains null bytes or invalid control characters. "
                f"Run sanitize_article_text() on the source file and retry.\n"
                f"Original: {exc}"
            ) from exc
        raise

    choice = response.choices[0]
    content = choice.message.content
    finish_reason = getattr(choice, "finish_reason", "unknown")
    usage = getattr(response, "usage", None)

    if content is None:
        raise RuntimeError(
            f"OpenAI returned content=None "
            f"(finish_reason={finish_reason!r}, usage={usage}). "
            f"This indicates a content filter or safety refusal."
        )
    if not content.strip():
        raise RuntimeError(
            f"OpenAI returned an empty response "
            f"(finish_reason={finish_reason!r}, content_len={len(content)}, usage={usage}). "
            f"This may indicate output truncation or a silent content filter."
        )
    return content


def call_vertex(prompt: str, model: str, max_tokens: int = MAX_TOKENS, **kwargs) -> str:
    """Call Claude on Google Cloud Vertex AI. Returns the text response.

    Uses Application Default Credentials (ADC) — run:
      gcloud auth application-default login

    Required env var:
      VERTEX_PROJECT_ID   — your GCP project ID

    Optional env var:
      VERTEX_REGION       — region to use (default: us-east1)
                            Use "global" for widest model availability.
                            Valid regions: us-east1, us-central1, global,
                            europe-west1, asia-southeast1

    Vertex model ID notes:
      Claude 4.x models use plain IDs:  claude-sonnet-4-6, claude-opus-4-6
      Claude 3.x models use dated IDs:  claude-3-5-sonnet-v2@20241022
    """
    try:
        from anthropic import AnthropicVertex
    except ImportError:
        print(
            "ERROR: Vertex AI support requires the 'anthropic[vertex]' package.\n"
            "       Run: pip install \"anthropic[vertex]\""
        )
        sys.exit(1)

    project_id = os.environ.get("VERTEX_PROJECT_ID", "").strip()
    if not project_id:
        print(
            "ERROR: VERTEX_PROJECT_ID environment variable is not set.\n"
            "       Export your GCP project ID, e.g.:\n"
            "         export VERTEX_PROJECT_ID=my-gcp-project"
        )
        sys.exit(1)

    region = os.environ.get("VERTEX_REGION", DEFAULT_VERTEX_REGION).strip()

    client = AnthropicVertex(project_id=project_id, region=region)
    try:
        message = client.messages.create(
            model=model,
            max_tokens=max_tokens,
            messages=[{"role": "user", "content": prompt}],
        )
    except Exception as exc:
        # Surface a clear diagnostic for the most common Vertex failure mode
        exc_str = str(exc)
        if "404" in exc_str or "NOT_FOUND" in exc_str:
            print(
                f"\nERROR: Vertex AI returned 404 NOT_FOUND for model '{model}' "
                f"in region '{region}'.\n"
                "\nLikely causes and fixes:\n"
                "  1. Wrong model ID — Claude 4.x uses plain IDs (no @date suffix):\n"
                "       claude-sonnet-4-6   claude-opus-4-6   claude-haiku-4-5\n"
                "     Claude 3.x uses dated IDs:\n"
                "       claude-3-5-sonnet-v2@20241022   claude-3-7-sonnet@20250219\n"
                "  2. Region not supported — try: export VERTEX_REGION=global\n"
                f"     (current region: {region})\n"
                "  3. Model not enabled in your project — enable it at:\n"
                "       https://console.cloud.google.com/vertex-ai/model-garden\n"
                "     Search for 'Claude' and click 'Enable'.\n"
                "\nTo list Claude models available in your region:\n"
                f"  gcloud ai models list --region={region} --project={project_id} "
                "--filter='displayName~claude'"
            )
            sys.exit(1)
        raise
    return message.content[0].text


PROVIDERS = {
    "anthropic": call_anthropic,
    "openai": call_openai,
    "vertex": call_vertex,
}


def call_llm(prompt: str, provider: str, model: str, **kwargs) -> str:
    """Route to the appropriate API caller. Extra kwargs are forwarded to the caller."""
    caller = PROVIDERS.get(provider)
    if not caller:
        print(f"ERROR: Unknown provider '{provider}'. Use: {', '.join(PROVIDERS)}")
        sys.exit(1)
    return caller(prompt, model, **kwargs)


# ---------------------------------------------------------------------------
# JSON parsing and validation
# ---------------------------------------------------------------------------

def parse_json_response(raw: str) -> Dict[str, Any]:
    """Parse JSON from LLM response, handling markdown fencing."""
    text = raw.strip()
    # Strip markdown code fences if present
    if text.startswith("```"):
        lines = text.split("\n")
        # Remove first and last fence lines
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines)

    return json.loads(text)


SKELETON_REQUIRED_FIELDS = [
    "event_id", "topic", "headline_event", "date_or_period",
    "primary_location", "core_actors", "trigger", "key_developments",
]

SIP_REQUIRED_FIELDS = [
    "event_id", "event_summary", "reporting_materials", "constraints",
]

SIP_MATERIALS_FIELDS = [
    "key_entities", "timeline", "key_numbers",
    "institutional_statements", "background_facts",
]


def validate_skeleton(data: Dict[str, Any]) -> List[str]:
    """Validate event skeleton structure. Returns list of issues."""
    issues = []
    for field in SKELETON_REQUIRED_FIELDS:
        if field not in data:
            issues.append(f"missing field: {field}")
        elif not data[field]:
            issues.append(f"empty field: {field}")
    return issues


def validate_sip(data: Dict[str, Any]) -> List[str]:
    """Validate shared information package structure. Returns list of issues."""
    issues = []
    for field in SIP_REQUIRED_FIELDS:
        if field not in data:
            issues.append(f"missing field: {field}")

    materials = data.get("reporting_materials", {})
    if not isinstance(materials, dict):
        issues.append("reporting_materials is not a dict")
    else:
        for field in SIP_MATERIALS_FIELDS:
            if field not in materials:
                issues.append(f"missing reporting_materials.{field}")

    constraints = data.get("constraints", {})
    if not isinstance(constraints, dict):
        issues.append("constraints is not a dict")
    elif "genre" not in constraints:
        issues.append("missing constraints.genre")

    return issues


# ---------------------------------------------------------------------------
# Single-article extraction
# ---------------------------------------------------------------------------

def extract_one(final_id: str, provider: str, model: str,
                dry_run: bool, force: bool) -> bool:
    """Extract event skeleton + SIP for one article. Returns True on success.

    final_id must be an id from the 90-article corpus (e.g. POL_001) present in data/human_articles/sources.csv.
    """
    ABBR_TO_TOPIC = {
        "POL": "Politics", "HEA": "Health", "ENV": "Environmental Issues",
        "EBF": "Economy, Business and Finance", "CLJ": "Crime, Law and Justice",
        "DAA": "Disasters and Accidents", "SAT": "Science and Technology",
        "SOC": "Social Issues", "UCW": "Unrest, Conflicts and War",
    }

    mapping = resolve_final_id(final_id)
    if mapping is None:
        if not SOURCES_CSV.exists():
            print(f"  ERROR: Sources CSV not found: {SOURCES_CSV}")
        else:
            print(f"  ERROR: final_id '{final_id}' not found in {SOURCES_CSV.name}")
        return False

    topic = mapping.get("topic", "").strip()
    if not topic:
        abbr = final_id.split("_")[0]
        topic = ABBR_TO_TOPIC.get(abbr, "Unknown")

    txt_path = find_fulltext(final_id)
    if txt_path is None or not txt_path.exists():
        print(f"  ERROR: No fulltext found for {final_id} at {FULLTEXTS_DIR / (final_id + '.txt')}")
        return False

    article_text = sanitize_article_text(txt_path.read_text(encoding="utf-8").strip())
    if not article_text:
        print(f"  ERROR: Empty fulltext for {final_id}")
        return False

    # Split output layout (one file per article in each subdir)
    skel_path = SKELETONS_DIR / f"{final_id}.json"
    sip_path = SIPS_DIR / f"{final_id}.json"

    if not force and skel_path.exists() and sip_path.exists():
        print(f"  SKIP: Outputs already exist for {final_id}. Use --force to re-extract.")
        return True

    # Load prompt templates
    skeleton_prompt_template = SKELETON_PROMPT_PATH.read_text(encoding="utf-8")
    sip_prompt_template = SIP_PROMPT_PATH.read_text(encoding="utf-8")

    skeleton_prompt = build_extraction_prompt(
        skeleton_prompt_template, article_text, final_id, topic,
    )
    sip_prompt = build_extraction_prompt(
        sip_prompt_template, article_text, final_id, topic,
    )

    if dry_run:
        print(f"\n  === DRY-RUN: {final_id} ===")
        orig_cid = mapping.get("original_candidate_id", "").strip()
        if orig_cid:
            print(f"  Original candidate_id: {orig_cid}")
        print(f"  Topic: {topic}")
        print(f"  Fulltext: {txt_path} ({len(article_text.split())} words)")
        print(f"  Provider: {provider}")
        if provider == "vertex":
            print(f"  GCP project: {os.environ.get('VERTEX_PROJECT_ID', '(VERTEX_PROJECT_ID not set)')}")
            print(f"  Region: {os.environ.get('VERTEX_REGION', DEFAULT_VERTEX_REGION)}  (override with VERTEX_REGION=global)")
        print(f"  Model: {model}")
        print(f"  Skeleton prompt length: {len(skeleton_prompt)} chars")
        print(f"  SIP prompt length: {len(sip_prompt)} chars")
        print(f"  Skeleton output: {skel_path}")
        print(f"  SIP output: {sip_path}")
        return True

    # Ensure output dirs exist
    SKELETONS_DIR.mkdir(parents=True, exist_ok=True)
    SIPS_DIR.mkdir(parents=True, exist_ok=True)

    # Extract event skeleton
    print(f"  Extracting event skeleton...", end="", flush=True)
    skel_raw = ""
    try:
        skel_raw = call_llm(skeleton_prompt, provider, model)
        skel_data = parse_json_response(skel_raw)
        skel_issues = validate_skeleton(skel_data)
        if skel_issues:
            print(f" WARNINGS: {', '.join(skel_issues)}")
        else:
            print(f" OK")
    except json.JSONDecodeError as exc:
        print(f" JSON PARSE ERROR: {exc}")
        _save_debug(EXTRACTIONS_DIR, f"{final_id}_event_skeleton", skel_raw, exc)
        return False
    except Exception as exc:
        print(f" API ERROR: {exc}")
        _save_debug(EXTRACTIONS_DIR, f"{final_id}_event_skeleton", skel_raw, exc)
        return False

    skel_path.write_text(
        json.dumps(skel_data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    time.sleep(API_DELAY)

    # Extract shared information package
    print(f"  Extracting shared information package...", end="", flush=True)
    sip_raw = ""
    try:
        sip_raw = call_llm(sip_prompt, provider, model,
                           max_tokens=SIP_MAX_TOKENS,
                           reasoning_effort=SIP_REASONING_EFFORT if provider == "openai" else None)
        sip_data = parse_json_response(sip_raw)
        sip_data["constraints"] = FIXED_SIP_CONSTRAINTS
        sip_issues = validate_sip(sip_data)
        if sip_issues:
            print(f" WARNINGS: {', '.join(sip_issues)}")
        else:
            print(f" OK")
    except json.JSONDecodeError as exc:
        print(f" JSON PARSE ERROR: {exc}")
        _save_debug(EXTRACTIONS_DIR, f"{final_id}_shared_information_package", sip_raw, exc)
        return False
    except Exception as exc:
        print(f" API ERROR: {exc}")
        _save_debug(EXTRACTIONS_DIR, f"{final_id}_shared_information_package", sip_raw, exc)
        return False

    sip_path.write_text(
        json.dumps(sip_data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print(f"  Saved: {skel_path.relative_to(PROJECT_ROOT)}")
    print(f"  Saved: {sip_path.relative_to(PROJECT_ROOT)}")
    return True


# ---------------------------------------------------------------------------
# Batch extraction
# ---------------------------------------------------------------------------

def collect_all_final_ids() -> List[str]:
    """Read all final_ids from data/human_articles/sources.csv."""
    if not SOURCES_CSV.exists():
        return []
    ids = []
    with SOURCES_CSV.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            fid = (row.get("final_id") or "").strip()
            if fid:
                ids.append(fid)
    return ids


def run_batch(final_ids: List[str], provider: str, model: str,
              dry_run: bool, force: bool) -> None:
    """Extract all articles in the list."""
    total = len(final_ids)
    success = 0
    skipped = 0
    failed = 0

    print(f"=== Batch Extraction ===")
    print(f"Articles: {total}")
    print(f"Provider: {provider}")
    print(f"Model: {model}")
    print(f"Mode: {'DRY-RUN' if dry_run else 'EXTRACT'}")
    print()

    for i, fid in enumerate(final_ids, 1):
        print(f"[{i}/{total}] {fid}")
        skel_path = SKELETONS_DIR / f"{fid}.json"
        sip_path = SIPS_DIR / f"{fid}.json"
        pre_existed = skel_path.exists() and sip_path.exists()
        ok = extract_one(fid, provider, model, dry_run, force)
        if ok:
            if pre_existed and not force and not dry_run:
                skipped += 1
            else:
                success += 1
        else:
            failed += 1

        if not dry_run and i < total:
            time.sleep(API_DELAY)

    print(f"\n=== Batch Complete ===")
    print(f"  Total: {total}")
    if dry_run:
        print(f"  Would extract: {success}")
    else:
        print(f"  Extracted: {success}")
        print(f"  Skipped (existing): {skipped}")
        print(f"  Failed: {failed}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract event skeleton and shared information package from retained articles.",
    )

    input_group = parser.add_mutually_exclusive_group(required=True)
    input_group.add_argument(
        "--article",
        help="Single final_id (e.g. POL_001). Resolved via data/human_articles/sources.csv.",
    )
    input_group.add_argument(
        "--batch-all", action="store_true",
        help="Extract all 90 articles listed in data/human_articles/sources.csv (recommended)",
    )

    parser.add_argument("--provider", default=DEFAULT_PROVIDER,
                        choices=sorted(PROVIDERS.keys()),
                        help=f"LLM API provider (default: {DEFAULT_PROVIDER})")
    parser.add_argument("--model", default=None,
                        help=f"Model name (default: {DEFAULT_MODEL}, or EXTRACTION_MODEL env var)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Show what would be extracted without calling the API")
    parser.add_argument("--force", action="store_true",
                        help="Re-extract even if outputs already exist")

    args = parser.parse_args()

    # Resolve model — prefer explicit flag, then env var, then provider-specific default
    if args.model is None:
        env_model = os.environ.get("EXTRACTION_MODEL", "").strip()
        if env_model:
            args.model = env_model
        elif args.provider == "vertex":
            args.model = DEFAULT_VERTEX_MODEL
        else:
            args.model = DEFAULT_MODEL

    return args


def main() -> int:
    args = parse_args()

    if args.article:
        print(f"=== Single Article Extraction ===")
        ok = extract_one(args.article, args.provider, args.model,
                         args.dry_run, args.force)
        return 0 if ok else 1

    elif args.batch_all:
        ids = collect_all_final_ids()
        if not ids:
            print(f"No final_ids found in {SOURCES_CSV}")
            return 1
        run_batch(ids, args.provider, args.model, args.dry_run, args.force)
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
