"""Append-only ledger for every API call.

Each record is one JSON line in logs/api_call_ledger.jsonl. Failed calls also go to
logs/failed_calls.jsonl. Resumability: scan the ledger and build the set of
(segment_uid, task_id, judge_id, sample_idx) tuples that already have status=success.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import threading
from pathlib import Path
from typing import Dict, Iterable, Optional, Set, Tuple

# Module-level locks so concurrent writers from a ThreadPoolExecutor do not interleave lines.
_LEDGER_LOCK = threading.Lock()
_FAILED_LOCK = threading.Lock()


def utc_now_iso() -> str:
    """UTC timestamp with microseconds, suffix 'Z' (e.g. 2026-05-11T14:23:45.123456Z)."""
    return _dt.datetime.utcnow().isoformat(timespec="microseconds") + "Z"


def _atomic_append_line(path: Path, line: str, lock: threading.Lock) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with lock:
        with path.open("a", encoding="utf-8") as f:
            f.write(line.rstrip("\n") + "\n")


def append_ledger(record: Dict, ledger_path: Path) -> None:
    """Append one JSON record to the main ledger."""
    line = json.dumps(record, ensure_ascii=False, sort_keys=True)
    _atomic_append_line(ledger_path, line, _LEDGER_LOCK)


def append_failure(record: Dict, failed_path: Path) -> None:
    """Append one JSON record to failed_calls.jsonl (a separate audit log)."""
    line = json.dumps(record, ensure_ascii=False, sort_keys=True)
    _atomic_append_line(failed_path, line, _FAILED_LOCK)


def load_completed_set(ledger_path: Path) -> Set[Tuple[str, str, str, int]]:
    """Return the set of (segment_uid, task_id, judge_id, sample_idx) tuples that
    have at least one status=success record in the ledger.

    Used by runners to skip already-completed work on restart.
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


def save_raw_response(
    raw_response: Dict,
    raw_path: Path,
) -> None:
    """Write the full SDK response (model_dump()) to disk as pretty JSON."""
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    with raw_path.open("w", encoding="utf-8") as f:
        json.dump(raw_response, f, ensure_ascii=False, indent=2, default=str)


def make_raw_response_path(
    project_root: Path,
    judge_id: str,
    task_id: str,
    stage_subdir: str,
    segment_uid: str,
    sample_idx: int,
) -> Path:
    """Compose the canonical raw-response path.

    stage_subdir is one of: "stage1", "stage2_K8", "stage3_K16".
    """
    return (
        project_root
        / "outputs"
        / "raw_responses"
        / judge_id
        / task_id
        / stage_subdir
        / f"{segment_uid}__sample{sample_idx}.json"
    )
