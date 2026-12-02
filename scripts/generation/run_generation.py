#!/usr/bin/env python3
"""
Generation pipeline for the Emotional Narration benchmark.

Generates LLM news articles under two information conditions per article:

  Condition A — skeleton_only
    Model receives only the event skeleton: a compact factual scaffold
    (what happened, when, where, who, key developments, unresolved).

  Condition B — skeleton_plus_sip
    Model receives the event skeleton AND the full shared information package:
    named entities with roles, timeline, key numbers, institutional statements,
    affected people, expert viewpoints, background facts, disputes.

Both conditions are held constant on all other variables (model, temperature,
token budget, prompt structure, genre instructions). Only the information
richness differs.

Both conditions are run for each article by default.

Input files are read from the canonical split layout:
  data/extractions/event_skeletons/{final_id}.json
  data/extractions/shared_information_packages/{final_id}.json

Outputs are written to:
  data/generations/skeleton_only/{model_key}/{final_id}.txt
  data/generations/skeleton_plus_sip/{model_key}/{final_id}.txt

The model_key is a short folder-safe string derived from the model name
(e.g. gpt-5.4 → gpt54) unless overridden with --model-key.

Usage:
  # Single article, both conditions, GPT-5.4:
  python scripts/generation/run_generation.py --article HEA_001 --model gpt-5.4

  # Dry run (no API calls):
  python scripts/generation/run_generation.py --article HEA_001 --model gpt-5.4 --dry-run

  # 4-article pilot, both conditions:
  python scripts/generation/run_generation.py --pilot --model gpt-5.4

  # One condition only:
  python scripts/generation/run_generation.py --article HEA_001 --model gpt-5.4 --condition skeleton_only

  # Explicit model key (if auto-derived key is not what you want):
  python scripts/generation/run_generation.py --pilot --model gpt-5.4 --model-key gpt54

  # Batch from text file (one final_id per line):
  python scripts/generation/run_generation.py --batch articles.txt --model gpt-5.4

  # Re-generate (overwrite existing outputs):
  python scripts/generation/run_generation.py --article HEA_001 --model gpt-5.4 --force

Backend routing:
  Models whose name begins with "gemini"    → Vertex AI (Gemini native SDK)
  Models whose name begins with "claude"    → Anthropic Messages API
  Models whose name begins with "deepseek"  → DeepSeek API (OpenAI-compatible)
  All other models                          → OpenAI API

Environment:
  OPENAI_API_KEY     (required for OpenAI models, e.g. gpt-5.4)
  ANTHROPIC_API_KEY  (required for Claude models, e.g. claude-sonnet-4-6, claude-opus-4-7)
  DEEPSEEK_API_KEY   (required for DeepSeek models, e.g. deepseek-chat)
  VERTEX_PROJECT_ID  (required for Gemini models)
  VERTEX_REGION      (optional for Gemini; default: global)

Prerequisites:
  pip install openai                    # for OpenAI and DeepSeek
  pip install anthropic                 # for Claude
  pip install google-cloud-aiplatform   # for Gemini
  gcloud auth application-default login  # for Gemini
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import textwrap
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
SOURCES_CSV = PROJECT_ROOT / "data" / "human_articles" / "sources.csv"
EXTRACTIONS_DIR = PROJECT_ROOT / "data" / "extractions"
SKELETONS_DIR = EXTRACTIONS_DIR / "event_skeletons"
SIPS_DIR = EXTRACTIONS_DIR / "shared_information_packages"
GENERATIONS_DIR = PROJECT_ROOT / "data" / "generations"

PROMPTS_DIR = PROJECT_ROOT / "prompts" / "generation"
SYSTEM_PROMPT_PATH = PROMPTS_DIR / "system_prompt.md"
USER_PROMPT_SKELETON_ONLY_PATH = PROMPTS_DIR / "user_prompt_skeleton_only.md"
USER_PROMPT_SKELETON_PLUS_SIP_PATH = PROMPTS_DIR / "user_prompt_skeleton_plus_sip.md"

# ---------------------------------------------------------------------------
# Generation config
# ---------------------------------------------------------------------------
CONDITIONS = ["skeleton_only", "skeleton_plus_sip"]
PILOT_IDS = ["HEA_001", "POL_001", "EBF_001", "UCW_001"]

TEMPERATURE = 0.7          # fixed across both conditions and all models
MAX_TOKENS = 2500          # OpenAI ceiling; target is 800–1500 words
GEMINI_MAX_TOKENS = 8192   # Gemini ceiling — must be much higher than OpenAI;
                           # Gemini tokenizes prose differently and 2500 causes
                           # mid-sentence truncation on articles of target length
CLAUDE_MAX_TOKENS = 4096   # Claude ceiling; target is 800–1500 words
DEEPSEEK_MAX_TOKENS = 4096 # DeepSeek ceiling; target is 800–1500 words
API_DELAY = 2.0            # seconds between API calls

# Vertex AI config (used when model name begins with "gemini")
VERTEX_PROJECT_ID = os.environ.get("VERTEX_PROJECT_ID", "")
VERTEX_REGION = os.environ.get("VERTEX_REGION", "global")

# ---------------------------------------------------------------------------
# Prompts (loaded from prompts/generation/)
# ---------------------------------------------------------------------------

def _strip_frontmatter(text: str) -> str:
    """Strip leading YAML frontmatter block (--- ... ---) if present."""
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end != -1:
            return text[end + 5:].lstrip("\n")
    return text


SYSTEM_PROMPT = _strip_frontmatter(SYSTEM_PROMPT_PATH.read_text(encoding="utf-8")).rstrip()
USER_PROMPT_SKELETON_ONLY = _strip_frontmatter(
    USER_PROMPT_SKELETON_ONLY_PATH.read_text(encoding="utf-8")
).rstrip()
USER_PROMPT_SKELETON_PLUS_SIP = _strip_frontmatter(
    USER_PROMPT_SKELETON_PLUS_SIP_PATH.read_text(encoding="utf-8")
).rstrip()


# ---------------------------------------------------------------------------
# Rendering: structured JSON → readable prompt text
# ---------------------------------------------------------------------------

def _bullet_list(items: List[Any], indent: int = 2) -> str:
    """Format a list as indented bullet points. Each item is str-converted."""
    pad = " " * indent
    return "\n".join(f"{pad}- {item}" for item in items) if items else f"{' ' * indent}(none)"


def _dict_entry(d: Dict[str, Any], keys: List[str], sep: str = " | ") -> str:
    """Format a dict as 'key: value | key: value' for only the present keys."""
    parts = []
    for k in keys:
        v = d.get(k)
        if v is not None and v != "":
            parts.append(f"{k}: {v}")
    return sep.join(parts)


def render_skeleton(skeleton: Dict[str, Any]) -> str:
    """Render event skeleton JSON as human-readable prompt text."""
    lines: List[str] = []

    def field(label: str, key: str) -> None:
        v = skeleton.get(key)
        if v is not None and v != "" and v != []:
            if isinstance(v, list):
                lines.append(f"{label}:")
                for item in v:
                    lines.append(f"  - {item}")
            else:
                lines.append(f"{label}: {v}")

    field("event_id", "event_id")
    field("topic", "topic")
    field("headline_event", "headline_event")
    field("date_or_period", "date_or_period")
    field("primary_location", "primary_location")
    field("secondary_locations", "secondary_locations")
    field("core_actors", "core_actors")
    field("trigger", "trigger")
    field("key_developments", "key_developments")
    field("institutional_responses", "institutional_responses")
    field("human_impact", "human_impact")
    field("unresolved", "unresolved")

    return "\n".join(lines)


def render_sip(sip: Dict[str, Any]) -> str:
    """Render shared information package JSON as human-readable prompt text."""
    sections: List[str] = []

    # Event summary
    summary = sip.get("event_summary", "")
    if summary:
        sections.append(f"### Event summary\n\n{summary}")

    materials = sip.get("reporting_materials", {})

    # Key entities
    entities = materials.get("key_entities", {})
    entity_lines: List[str] = []

    people = entities.get("people", [])
    if people:
        entity_lines.append("People:")
        for p in people:
            entry = _dict_entry(p, ["name", "role", "relevance"])
            entity_lines.append(f"  - {entry}")

    orgs = entities.get("organizations", [])
    if orgs:
        entity_lines.append("Organizations:")
        for o in orgs:
            entry = _dict_entry(o, ["name", "type", "relevance"])
            entity_lines.append(f"  - {entry}")

    locs = entities.get("locations", [])
    if locs:
        entity_lines.append("Locations:")
        for loc in locs:
            entry = _dict_entry(loc, ["name", "relevance"])
            entity_lines.append(f"  - {entry}")

    if entity_lines:
        sections.append("### Key entities\n\n" + "\n".join(entity_lines))

    # Timeline
    timeline = materials.get("timeline", [])
    if timeline:
        tl_lines = ["### Timeline\n"]
        for entry in timeline:
            t = entry.get("time_reference", "")
            d = entry.get("event_description", "")
            tl_lines.append(f"  - [{t}]: {d}")
        sections.append("\n".join(tl_lines))

    # Key numbers
    numbers = materials.get("key_numbers", [])
    if numbers:
        num_lines = ["### Key numbers\n"]
        for n in numbers:
            figure = n.get("figure", "")
            context = n.get("context", "")
            num_lines.append(f"  - {figure}: {context}")
        sections.append("\n".join(num_lines))

    # Institutional statements
    statements = materials.get("institutional_statements", [])
    if statements:
        stmt_lines = ["### Institutional statements\n"]
        for s in statements:
            source = s.get("source", "")
            content = s.get("statement_content", "")
            context = s.get("context", "")
            stmt_lines.append(f"  - Source: {source}")
            stmt_lines.append(f"    Statement: {content}")
            if context:
                stmt_lines.append(f"    Context: {context}")
        sections.append("\n".join(stmt_lines))

    # Affected people
    affected = materials.get("affected_people", [])
    if affected:
        aff_lines = ["### Affected people\n"]
        for a in affected:
            who = a.get("who", "")
            how = a.get("how_affected", "")
            quote = a.get("any_quotes")
            aff_lines.append(f"  - Who: {who}")
            aff_lines.append(f"    How affected: {how}")
            if quote:
                aff_lines.append(f"    Quote/paraphrase: {quote}")
        sections.append("\n".join(aff_lines))

    # Expert viewpoints
    experts = materials.get("expert_viewpoints", [])
    if experts:
        exp_lines = ["### Expert viewpoints\n"]
        for e in experts:
            source = e.get("source", "")
            affil = e.get("affiliation", "")
            view = e.get("viewpoint_content", "")
            exp_lines.append(f"  - Source: {source} ({affil})")
            exp_lines.append(f"    Viewpoint: {view}")
        sections.append("\n".join(exp_lines))

    # Background facts
    bg = materials.get("background_facts", [])
    if bg:
        bg_lines = ["### Background facts\n"]
        for fact in bg:
            bg_lines.append(f"  - {fact}")
        sections.append("\n".join(bg_lines))

    # Disputes and uncertainties
    disputes = materials.get("disputes_and_uncertainties", [])
    if disputes:
        dis_lines = ["### Disputes and uncertainties\n"]
        for d in disputes:
            issue = d.get("issue", "")
            positions = d.get("competing_positions", "")
            dis_lines.append(f"  - Issue: {issue}")
            dis_lines.append(f"    Positions: {positions}")
        sections.append("\n".join(dis_lines))

    return "\n\n".join(sections)


# ---------------------------------------------------------------------------
# Model key derivation
# ---------------------------------------------------------------------------

def derive_model_key(model_name: str) -> str:
    """Derive a folder-safe key from a model name.

    Examples:
      gpt-5.4          → gpt54
      gpt-4o           → gpt4o
      gpt-4.5-preview  → gpt45preview
      claude-sonnet    → claudesonnet
    """
    return re.sub(r"[^a-zA-Z0-9]", "", model_name)


# ---------------------------------------------------------------------------
# Mapping table
# ---------------------------------------------------------------------------

def load_mapping() -> Dict[str, Dict]:
    """Returns {final_id: row_dict} from data/human_articles/sources.csv."""
    import csv
    if not SOURCES_CSV.exists():
        sys.exit(f"ERROR: sources.csv not found at {SOURCES_CSV}")
    mapping = {}
    with open(SOURCES_CSV, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            mapping[row["final_id"].strip()] = row
    return mapping


# ---------------------------------------------------------------------------
# Load extraction files
# ---------------------------------------------------------------------------

def load_json(path: Path, label: str) -> Dict[str, Any]:
    """Load a JSON file. Exits with a clear message if not found or invalid."""
    if not path.exists():
        sys.exit(f"ERROR: {label} not found: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except json.JSONDecodeError as e:
        sys.exit(f"ERROR: {label} is not valid JSON ({path}): {e}")


# ---------------------------------------------------------------------------
# OpenAI API caller
# ---------------------------------------------------------------------------

def call_openai(system_prompt: str, user_prompt: str, model: str) -> str:
    """Call OpenAI Chat Completions and return the generated text.

    Raises RuntimeError with a diagnostic message on common failure modes.
    """
    try:
        from openai import OpenAI
    except ImportError:
        sys.exit(
            "ERROR: openai package not found.\n"
            "Install with: pip install openai"
        )

    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        sys.exit(
            "ERROR: OPENAI_API_KEY environment variable is not set.\n"
            "Set it with: export OPENAI_API_KEY=sk-..."
        )

    client = OpenAI(api_key=api_key)

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            max_completion_tokens=MAX_TOKENS,
            temperature=TEMPERATURE,
        )
    except Exception as exc:
        exc_str = str(exc)
        if "model" in exc_str.lower() and ("not found" in exc_str.lower() or "404" in exc_str.lower()):
            raise RuntimeError(
                f"OpenAI model '{model}' not found or not accessible.\n"
                f"Check the model name and your API key's access level.\n"
                f"Original error: {exc}"
            ) from exc
        raise

    choice = response.choices[0]
    content = choice.message.content
    finish = getattr(choice, "finish_reason", "unknown")

    if content is None:
        raise RuntimeError(
            f"OpenAI returned content=None (finish_reason={finish!r}). "
            f"This may indicate a content filter refusal."
        )
    if not content.strip():
        raise RuntimeError(
            f"OpenAI returned empty content (finish_reason={finish!r}). "
            f"This may indicate output truncation or a silent content filter."
        )
    return content.strip()


# ---------------------------------------------------------------------------
# Vertex AI / Gemini caller
# ---------------------------------------------------------------------------

def is_gemini_model(model_name: str) -> bool:
    """Return True if model_name should be routed to Vertex AI Gemini."""
    return model_name.lower().startswith("gemini")


def call_vertex_gemini(system_prompt: str, user_prompt: str, model: str) -> str:
    """Call Gemini via Vertex AI and return the generated text.

    Uses Application Default Credentials (ADC).
    Required env var: VERTEX_PROJECT_ID
    Optional env var: VERTEX_REGION (default: global)
    """
    if not VERTEX_PROJECT_ID:
        sys.exit(
            "ERROR: VERTEX_PROJECT_ID environment variable is not set.\n"
            "Set it with: export VERTEX_PROJECT_ID=your-gcp-project-id"
        )
    try:
        import vertexai
        from vertexai.generative_models import GenerativeModel, GenerationConfig
    except ImportError:
        sys.exit(
            "ERROR: vertexai package not found.\n"
            "Install with: pip install google-cloud-aiplatform"
        )

    vertexai.init(project=VERTEX_PROJECT_ID, location=VERTEX_REGION)
    gemini = GenerativeModel(
        model_name=model,
        system_instruction=system_prompt,
    )
    config = GenerationConfig(
        temperature=TEMPERATURE,
        max_output_tokens=GEMINI_MAX_TOKENS,
    )
    try:
        response = gemini.generate_content(user_prompt, generation_config=config)
    except Exception as exc:
        err = str(exc)
        if "404" in err or "NOT_FOUND" in err:
            sys.exit(
                f"ERROR: Vertex AI 404 for model '{model}'.\n"
                f"  location={VERTEX_REGION}  project={VERTEX_PROJECT_ID}\n"
                f"  Check that the model is enabled in your project's Model Garden.\n"
                f"  List available models: gcloud ai models list --region={VERTEX_REGION}"
            )
        raise

    text = response.text
    if not text or not text.strip():
        raise RuntimeError(
            f"Gemini returned empty content for model '{model}'."
        )

    # Truncation diagnostic: warn if the model hit the token limit
    try:
        finish_reason = response.candidates[0].finish_reason
        # FinishReason.MAX_TOKENS == 2 in the Vertex AI SDK
        if hasattr(finish_reason, "value"):
            finish_val = finish_reason.value
        else:
            finish_val = int(finish_reason)
        if finish_val == 2:
            word_count = len(text.split())
            print(
                f"\n  WARNING: Gemini hit max_output_tokens ({GEMINI_MAX_TOKENS}) "
                f"— output may be truncated ({word_count} words). "
                f"Consider raising GEMINI_MAX_TOKENS.",
                flush=True,
            )
    except Exception:
        pass  # diagnostic only; never block the result

    return text.strip()


# ---------------------------------------------------------------------------
# Anthropic API caller (Claude models)
# ---------------------------------------------------------------------------

def is_claude_model(model_name: str) -> bool:
    """Return True if model_name should be routed to the Anthropic Messages API."""
    return model_name.lower().startswith("claude")


def call_anthropic(system_prompt: str, user_prompt: str, model: str) -> str:
    """Call Claude via the official Anthropic Messages API.

    Required env var: ANTHROPIC_API_KEY
    """
    try:
        from anthropic import Anthropic
    except ImportError:
        sys.exit(
            "ERROR: anthropic package not found.\n"
            "Install with: pip install anthropic"
        )

    api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        sys.exit(
            "ERROR: ANTHROPIC_API_KEY environment variable is not set.\n"
            "Set it with: export ANTHROPIC_API_KEY=sk-ant-..."
        )

    client = Anthropic(api_key=api_key)

    # Claude Opus 4.7 does not accept temperature / top_p / top_k via API;
    # it must be invoked with provider defaults. All other Claude models
    # (e.g. claude-sonnet-4-6) continue to use TEMPERATURE.
    call_kwargs: Dict[str, Any] = {
        "model": model,
        "max_tokens": CLAUDE_MAX_TOKENS,
        "system": system_prompt,
        "messages": [
            {"role": "user", "content": user_prompt},
        ],
    }
    if model != "claude-opus-4-7":
        call_kwargs["temperature"] = TEMPERATURE

    try:
        response = client.messages.create(**call_kwargs)
    except Exception as exc:
        exc_str = str(exc)
        if "model" in exc_str.lower() and ("not found" in exc_str.lower() or "404" in exc_str.lower()):
            raise RuntimeError(
                f"Anthropic model '{model}' not found or not accessible.\n"
                f"Check the model name and your API key.\n"
                f"Original error: {exc}"
            ) from exc
        raise

    # Extract text from content blocks
    text_parts = [block.text for block in response.content if block.type == "text"]
    text = "\n".join(text_parts)

    if not text.strip():
        raise RuntimeError(
            f"Claude returned empty content for model '{model}' "
            f"(stop_reason={response.stop_reason!r})."
        )

    if response.stop_reason == "max_tokens":
        word_count = len(text.split())
        print(
            f"\n  WARNING: Claude hit max_tokens ({CLAUDE_MAX_TOKENS}) "
            f"— output may be truncated ({word_count} words). "
            f"Consider raising CLAUDE_MAX_TOKENS.",
            flush=True,
        )

    return text.strip()


# ---------------------------------------------------------------------------
# DeepSeek API caller (OpenAI-compatible)
# ---------------------------------------------------------------------------

DEEPSEEK_BASE_URL = "https://api.deepseek.com"


def is_deepseek_model(model_name: str) -> bool:
    """Return True if model_name should be routed to the DeepSeek API."""
    return model_name.lower().startswith("deepseek")


def call_deepseek(system_prompt: str, user_prompt: str, model: str) -> str:
    """Call DeepSeek via its OpenAI-compatible API.

    Required env var: DEEPSEEK_API_KEY
    """
    try:
        from openai import OpenAI
    except ImportError:
        sys.exit(
            "ERROR: openai package not found.\n"
            "Install with: pip install openai"
        )

    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        sys.exit(
            "ERROR: DEEPSEEK_API_KEY environment variable is not set.\n"
            "Set it with: export DEEPSEEK_API_KEY=sk-..."
        )

    client = OpenAI(api_key=api_key, base_url=DEEPSEEK_BASE_URL)

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=DEEPSEEK_MAX_TOKENS,
            temperature=TEMPERATURE,
        )
    except Exception as exc:
        exc_str = str(exc)
        if "model" in exc_str.lower() and ("not found" in exc_str.lower() or "404" in exc_str.lower()):
            raise RuntimeError(
                f"DeepSeek model '{model}' not found or not accessible.\n"
                f"Check the model name and your API key.\n"
                f"Original error: {exc}"
            ) from exc
        raise

    choice = response.choices[0]
    content = choice.message.content
    finish = getattr(choice, "finish_reason", "unknown")

    if content is None:
        raise RuntimeError(
            f"DeepSeek returned content=None (finish_reason={finish!r}). "
            f"This may indicate a content filter refusal."
        )
    if not content.strip():
        raise RuntimeError(
            f"DeepSeek returned empty content (finish_reason={finish!r}). "
            f"This may indicate output truncation or a silent content filter."
        )
    return content.strip()


# ---------------------------------------------------------------------------
# Model router
# ---------------------------------------------------------------------------

def get_backend_label(model_name: str) -> str:
    """Return a human-readable backend label for display."""
    if is_gemini_model(model_name):
        return "Vertex/Gemini"
    if is_claude_model(model_name):
        return "Anthropic"
    if is_deepseek_model(model_name):
        return "DeepSeek"
    return "OpenAI"


def call_model(system_prompt: str, user_prompt: str, model_name: str) -> str:
    """Route to the correct backend based on model name."""
    if is_gemini_model(model_name):
        return call_vertex_gemini(system_prompt, user_prompt, model_name)
    if is_claude_model(model_name):
        return call_anthropic(system_prompt, user_prompt, model_name)
    if is_deepseek_model(model_name):
        return call_deepseek(system_prompt, user_prompt, model_name)
    return call_openai(system_prompt, user_prompt, model_name)


# ---------------------------------------------------------------------------
# Build generation prompts
# ---------------------------------------------------------------------------

def build_prompts(
    skeleton: Dict[str, Any],
    sip: Dict[str, Any],
    condition: str,
) -> tuple[str, str]:
    """Return (system_prompt, user_prompt) for the given condition."""
    skeleton_text = render_skeleton(skeleton)

    if condition == "skeleton_only":
        user_prompt = USER_PROMPT_SKELETON_ONLY.format(skeleton_text=skeleton_text)
    elif condition == "skeleton_plus_sip":
        sip_text = render_sip(sip)
        user_prompt = USER_PROMPT_SKELETON_PLUS_SIP.format(
            skeleton_text=skeleton_text,
            sip_text=sip_text,
        )
    else:
        raise ValueError(f"Unknown condition: {condition!r}. Use: {CONDITIONS}")

    return SYSTEM_PROMPT, user_prompt


# ---------------------------------------------------------------------------
# Per-article generation
# ---------------------------------------------------------------------------

def generate_one(
    final_id: str,
    mapping: Dict[str, Dict],
    model_name: str,
    model_key: str,
    conditions: List[str],
    dry_run: bool,
    force: bool,
) -> bool:
    """
    Generate articles for one final_id under each requested condition.
    Returns True if all conditions succeeded (or were skipped), False if any failed.
    """
    print(f"\n{'='*60}")
    print(f"  Generating: {final_id}")

    row = mapping.get(final_id)
    if row is None:
        print(f"  ERROR: {final_id} not found in mapping table.")
        return False

    topic = row.get("topic", "").strip()
    outlet = row.get("outlet", "").strip()
    print(f"  topic={topic}  outlet={outlet}")

    # Load extraction files from canonical split layout
    skeleton = load_json(SKELETONS_DIR / f"{final_id}.json", "event_skeleton JSON")
    sip = load_json(SIPS_DIR / f"{final_id}.json", "shared_information_package JSON")

    all_ok = True

    for i, condition in enumerate(conditions):
        out_dir = GENERATIONS_DIR / condition / model_key
        out_path = out_dir / f"{final_id}.txt"

        if not force and out_path.exists():
            print(f"  [{condition}] SKIP: output exists. Use --force to overwrite.")
            continue

        system_prompt, user_prompt = build_prompts(skeleton, sip, condition)
        prompt_chars = len(system_prompt) + len(user_prompt)

        if dry_run:
            print(
                f"  [{condition}] DRY RUN: model={model_name}  "
                f"prompt={prompt_chars} chars"
            )
            print(f"    Would write: {out_path.relative_to(PROJECT_ROOT)}")
            continue

        # API call — routed based on model name prefix
        backend = get_backend_label(model_name)
        print(f"  [{condition}] Calling {model_name} ({backend})...", end="", flush=True)
        try:
            generated_text = call_model(system_prompt, user_prompt, model_name)
        except (RuntimeError, Exception) as exc:
            print(f" ERROR: {exc}")
            all_ok = False
            continue

        word_count = len(generated_text.split())
        print(f" OK ({word_count} words)")

        # Write output
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path.write_text(generated_text, encoding="utf-8")
        print(f"    Written: {out_path.relative_to(PROJECT_ROOT)}")

        # Delay between conditions (not after the last one)
        if i < len(conditions) - 1:
            time.sleep(API_DELAY)

    return all_ok


# ---------------------------------------------------------------------------
# Batch runner
# ---------------------------------------------------------------------------

def run_batch(
    ids: List[str],
    mapping: Dict[str, Dict],
    model_name: str,
    model_key: str,
    conditions: List[str],
    dry_run: bool,
    force: bool,
) -> None:
    n_total = len(ids)
    n_cond = len(conditions)
    backend = get_backend_label(model_name)
    print(f"\nGeneration pipeline")
    print(f"  Model:      {model_name}")
    print(f"  Backend:    {backend}")
    print(f"  Model key:  {model_key}")
    print(f"  Conditions: {', '.join(conditions)}")
    print(f"  Articles:   {n_total}")
    print(f"  Calls max:  {n_total * n_cond}")
    print(f"  Force:      {force}")
    print(f"  Dry run:    {dry_run}")

    results: Dict[str, bool] = {}
    for i, final_id in enumerate(ids, 1):
        print(f"\n[{i}/{n_total}] {final_id}")
        ok = generate_one(
            final_id=final_id,
            mapping=mapping,
            model_name=model_name,
            model_key=model_key,
            conditions=conditions,
            dry_run=dry_run,
            force=force,
        )
        results[final_id] = ok

        # Delay between articles (not after the last one)
        if not dry_run and i < n_total:
            time.sleep(API_DELAY)

    # Summary
    print(f"\n{'='*60}")
    print("Summary:")
    for fid, ok in results.items():
        status = "OK" if ok else "FAILED"
        print(f"  {fid}: {status}")

    n_failed = sum(1 for ok in results.values() if not ok)
    if n_failed:
        sys.exit(f"\n{n_failed} article(s) had failures.")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate LLM news articles under two information conditions.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent(f"""\
            Output structure:
              data/generations/skeleton_only/{{model_key}}/{{final_id}}.txt
              data/generations/skeleton_plus_sip/{{model_key}}/{{final_id}}.txt

            The model_key is auto-derived from --model (non-alphanumeric chars
            stripped) unless overridden with --model-key.

            Both conditions are run by default. Use --condition to run one only.

            Pilot articles: {', '.join(PILOT_IDS)}

            Examples:
              python scripts/generation/run_generation.py --article HEA_001 --model gpt-5.4 --dry-run
              python scripts/generation/run_generation.py --article HEA_001 --model gpt-5.4
              python scripts/generation/run_generation.py --pilot --model gpt-5.4
              python scripts/generation/run_generation.py --pilot --model gpt-5.4 --model-key gpt54
              python scripts/generation/run_generation.py --article HEA_001 --model gpt-5.4 --condition skeleton_only
              python scripts/generation/run_generation.py --batch articles.txt --model gpt-5.4
              python scripts/generation/run_generation.py --article HEA_001 --model gpt-5.4 --force
        """),
    )

    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--article",
        nargs="+",
        metavar="FINAL_ID",
        help="One or more final_ids to generate (e.g. HEA_001 POL_001)",
    )
    mode.add_argument(
        "--pilot",
        action="store_true",
        help=f"Run the 4 pilot articles: {', '.join(PILOT_IDS)}",
    )
    mode.add_argument(
        "--batch",
        metavar="FILE",
        help="Text file with one final_id per line (# lines are comments)",
    )

    parser.add_argument(
        "--model",
        required=True,
        metavar="MODEL_NAME",
        help="Model name (e.g. gpt-5.4, gemini-3.1-pro-preview, claude-sonnet-4-6, claude-opus-4-7)",
    )
    parser.add_argument(
        "--model-key",
        dest="model_key",
        default=None,
        metavar="KEY",
        help=(
            "Short folder-safe string for the output directory "
            "(default: derived from --model, e.g. gpt-5.4 → gpt54)"
        ),
    )
    parser.add_argument(
        "--condition",
        choices=CONDITIONS,
        default=None,
        metavar="CONDITION",
        help=(
            f"Run a single condition only: {' | '.join(CONDITIONS)}. "
            "Default: run both conditions."
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print what would be done without calling the API",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-generate even if output files already exist",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    # Resolve model key
    model_key = args.model_key if args.model_key else derive_model_key(args.model)

    # Resolve conditions
    conditions = [args.condition] if args.condition else list(CONDITIONS)

    # Collect article IDs
    if args.article:
        ids = args.article
    elif args.pilot:
        ids = list(PILOT_IDS)
    else:  # --batch
        batch_path = Path(args.batch)
        if not batch_path.exists():
            sys.exit(f"ERROR: Batch file not found: {batch_path}")
        ids = [
            line.strip()
            for line in batch_path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")
        ]

    if not ids:
        sys.exit("ERROR: No article IDs to process.")

    mapping = load_mapping()

    run_batch(
        ids=ids,
        mapping=mapping,
        model_name=args.model,
        model_key=model_key,
        conditions=conditions,
        dry_run=args.dry_run,
        force=args.force,
    )


if __name__ == "__main__":
    main()
