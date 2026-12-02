"""Load only OPENAI_API_KEY, ANTHROPIC_API_KEY, and OPENROUTER_API_KEY from the
project .env file.

The path is relative to the release root; a whitelist of allowed keys ensures other
secrets in the same .env are never loaded into this process.

OPENROUTER_API_KEY is accepted for compatibility with the shipped judge
ledger, which records a subset of Sonnet 4.6 calls routed through an
OpenRouter Anthropic-compatible endpoint (see docs/emotion_dynamics_methodology.md
§11 and results/emotion_dynamics/llm_judge/judge_ledger/decisions.md).
make_anthropic_client() in api_clients.py uses the direct Anthropic API and
does not read this variable.
"""
from pathlib import Path
import os

ENV_FILE_PATH = Path(__file__).resolve().parents[4] / ".env"
ALLOWED_KEYS = frozenset({"OPENAI_API_KEY", "ANTHROPIC_API_KEY", "OPENROUTER_API_KEY"})


def load_dotenv() -> dict:
    """Load whitelisted keys from .env into os.environ if not already set.

    Returns: dict of {key_name: "configured"} for the keys actually loaded.
    Format expected: bare KEY=value, no quotes, no export prefix.
    """
    if not ENV_FILE_PATH.exists():
        return {}

    loaded = {}
    for line in ENV_FILE_PATH.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        # Strip optional quotes defensively (this file doesn't use them,
        # but it's cheap to be tolerant).
        if (value.startswith('"') and value.endswith('"')) or \
           (value.startswith("'") and value.endswith("'")):
            value = value[1:-1]
        if key in ALLOWED_KEYS and key not in os.environ:
            os.environ[key] = value
            loaded[key] = "configured"
    return loaded
