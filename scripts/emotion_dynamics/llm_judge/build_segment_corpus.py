"""Build corpus_inventory.csv and segments_K8.jsonl for all 1,170 articles.

Sources:
  - 90 human articles at data/human_articles/texts/{article_id}.txt
  - 6 LLMs × 2 conditions × 90 = 1080 LLM articles at
    data/generations/{condition}/{model}/{article_id}.txt
  Total: 1,170 articles.

Naming:
  - article_uid: 'human__{aid}' or '{model}__{condition}__{aid}'
  - segment_uid: '{article_uid}__seg{idx}' where idx is 1..K
  - Gemini 3.1 Pro uses the on-disk directory name 'gemini31'.

Consistency check: for the 90 human articles, segment_word_count produced here must
match the existing results/emotion_dynamics/bert_inference/K8_human_corpus/emotion_dynamics_segment_level_K8.csv
exactly. Mismatch → halt and report.

Usage:
  python3 scripts/emotion_dynamics/llm_judge/build_segment_corpus.py
"""
from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

RELEASE_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from utils.segmentation import segment_article  # noqa: E402  (path setup above)

LLM_JUDGE_SEGMENTS_DIR = RELEASE_ROOT / "results" / "emotion_dynamics" / "llm_judge" / "segments"
HUMAN_TEXTS_DIR = RELEASE_ROOT / "data" / "human_articles" / "texts"
HUMAN_SOURCES_CSV = RELEASE_ROOT / "data" / "human_articles" / "sources.csv"
GENERATIONS_DIR = RELEASE_ROOT / "data" / "generations"
PHASE1_HUMAN_SEGMENTS = (
    RELEASE_ROOT
    / "results"
    / "emotion_dynamics"
    / "bert_inference"
    / "K8_human_corpus"
    / "emotion_dynamics_segment_level_K8.csv"
)

# Order matters for deterministic output: human first, then LLMs alphabetically.
LLM_MODELS = ["deepseek", "gemini31", "gpt54", "opus47", "qwen3max", "sonnet46"]
CONDITIONS = ["skeleton_only", "skeleton_plus_sip"]
K = 8

OUT_INVENTORY = LLM_JUDGE_SEGMENTS_DIR / "corpus_inventory.csv"
OUT_SEGMENTS = LLM_JUDGE_SEGMENTS_DIR / "segments_K8.jsonl"
OUT_META = LLM_JUDGE_SEGMENTS_DIR / "corpus_build_summary.json"


def word_count(text: str) -> int:
    """Rough whitespace word count for inventory; spaCy-based count happens in segmentation."""
    return len(text.split())


def load_topic_map() -> dict:
    """article_id -> topic_code (e.g. 'HEA_003' -> 'HEA')."""
    out = {}
    with HUMAN_SOURCES_CSV.open() as f:
        for row in csv.DictReader(f):
            out[row["final_id"]] = row["topic_code"]
    return out


def discover_articles(topic_map: dict) -> list:
    """Return a list of inventory dicts for all 1,170 articles (no segmentation yet)."""
    inventory = []

    # 1. human (90 articles)
    for txt in sorted(HUMAN_TEXTS_DIR.glob("*.txt")):
        aid = txt.stem
        topic = topic_map.get(aid)
        if topic is None:
            raise RuntimeError(f"Human article {aid} not found in sources.csv")
        inventory.append({
            "article_uid": f"human__{aid}",
            "source": "human",
            "condition": "",
            "original_article_id": aid,
            "topic_code": topic,
            "text_path": str(txt.relative_to(RELEASE_ROOT)),
        })

    # 2. LLM generations (6 models × 2 conditions × 90 = 1,080)
    for condition in CONDITIONS:
        for model in LLM_MODELS:
            model_dir = GENERATIONS_DIR / condition / model
            if not model_dir.is_dir():
                raise RuntimeError(f"Missing generation dir: {model_dir}")
            txts = sorted(model_dir.glob("*.txt"))
            if len(txts) != 90:
                raise RuntimeError(
                    f"Expected 90 articles in {model_dir}, found {len(txts)}"
                )
            for txt in txts:
                aid = txt.stem
                topic = topic_map.get(aid)
                if topic is None:
                    raise RuntimeError(
                        f"LLM article {aid} (model={model} cond={condition}) "
                        "not found in human sources.csv"
                    )
                inventory.append({
                    "article_uid": f"{model}__{condition}__{aid}",
                    "source": model,
                    "condition": condition,
                    "original_article_id": aid,
                    "topic_code": topic,
                    "text_path": str(txt.relative_to(RELEASE_ROOT)),
                })

    return inventory


def load_phase1_human_segments() -> dict:
    """Return {(article_id, segment_idx): segment_word_count} from the existing BERT human-baseline output."""
    out = {}
    with PHASE1_HUMAN_SEGMENTS.open() as f:
        for rec in csv.DictReader(f):
            out[(rec["article_id"], int(rec["segment_idx"]))] = int(rec["segment_word_count"])
    return out


def main() -> int:
    print("[build_segment_corpus] starting")
    topic_map = load_topic_map()
    print(f"  loaded topic map for {len(topic_map)} articles")

    inventory = discover_articles(topic_map)
    print(f"  discovered {len(inventory)} articles")
    if len(inventory) != 1170:
        print(f"  ERROR: expected 1170 articles, found {len(inventory)}")
        return 1

    # Tally per-source counts
    per_source = defaultdict(int)
    for row in inventory:
        if row["source"] == "human":
            per_source["human"] += 1
        else:
            per_source[f"{row['source']}__{row['condition']}"] += 1
    print("  per-source counts:")
    for k in sorted(per_source):
        print(f"    {k}: {per_source[k]}")

    # Segment each article
    print(f"  segmenting at K={K} (this may take a minute)...")
    inventory_with_segments = []
    segments_jsonl_rows = []

    phase1_human = load_phase1_human_segments()
    print(f"  loaded {len(phase1_human)} existing human-baseline segment word counts")

    human_mismatches = []
    too_short_articles = []

    for i, row in enumerate(inventory):
        text_full_path = RELEASE_ROOT / row["text_path"]
        text = text_full_path.read_text(encoding="utf-8")
        wc = word_count(text)
        row_out = dict(row)
        row_out["word_count"] = wc

        try:
            seg_result = segment_article(text, K=K)
        except ValueError as e:
            too_short_articles.append({"article_uid": row["article_uid"], "error": str(e)})
            row_out["segmentation_status"] = f"error: {e}"
            inventory_with_segments.append(row_out)
            continue

        row_out["segmentation_status"] = "ok"
        row_out["total_word_count_spacy"] = seg_result["total_word_count"]
        row_out["total_sentence_count_spacy"] = seg_result["total_sentence_count"]
        inventory_with_segments.append(row_out)

        for seg in seg_result["segments"]:
            seg_idx = seg["segment_idx"]
            segment_uid = f"{row['article_uid']}__seg{seg_idx}"
            seg_row = {
                "segment_uid": segment_uid,
                "article_uid": row["article_uid"],
                "source": row["source"],
                "condition": row["condition"],
                "original_article_id": row["original_article_id"],
                "topic_code": row["topic_code"],
                "K": K,
                "segment_idx": seg_idx,
                "segment_word_count": seg["word_count"],
                "segment_text": seg["text"],
            }
            segments_jsonl_rows.append(seg_row)

            # Consistency check for human articles vs the existing BERT human-baseline output.
            if row["source"] == "human":
                key = (row["original_article_id"], seg_idx)
                expected = phase1_human.get(key)
                if expected is None:
                    human_mismatches.append({
                        "segment_uid": segment_uid,
                        "kind": "missing_in_phase1",
                    })
                elif expected != seg["word_count"]:
                    human_mismatches.append({
                        "segment_uid": segment_uid,
                        "kind": "word_count_mismatch",
                        "phase1": expected,
                        "new": seg["word_count"],
                    })

        if (i + 1) % 100 == 0:
            print(f"    segmented {i+1}/{len(inventory)}")

    # Write outputs (inventory CSV)
    fieldnames = [
        "article_uid", "source", "condition", "original_article_id", "topic_code",
        "text_path", "word_count", "segmentation_status",
        "total_word_count_spacy", "total_sentence_count_spacy",
    ]
    OUT_INVENTORY.parent.mkdir(parents=True, exist_ok=True)
    with OUT_INVENTORY.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for r in inventory_with_segments:
            w.writerow(r)
    print(f"  wrote inventory: {OUT_INVENTORY} ({len(inventory_with_segments)} rows)")

    # Segments JSONL
    OUT_SEGMENTS.parent.mkdir(parents=True, exist_ok=True)
    with OUT_SEGMENTS.open("w") as f:
        for s in segments_jsonl_rows:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")
    print(f"  wrote segments: {OUT_SEGMENTS} ({len(segments_jsonl_rows)} rows)")

    # Build summary metadata
    summary = {
        "K": K,
        "n_articles_total": len(inventory_with_segments),
        "n_articles_human": sum(1 for r in inventory_with_segments if r["source"] == "human"),
        "n_articles_llm": sum(1 for r in inventory_with_segments if r["source"] != "human"),
        "n_segments_total": len(segments_jsonl_rows),
        "per_source_articles": dict(per_source),
        "too_short_articles": too_short_articles,
        "human_phase1_mismatches": human_mismatches,
        "segment_word_count_stats": _wc_stats([s["segment_word_count"] for s in segments_jsonl_rows]),
    }
    OUT_META.parent.mkdir(parents=True, exist_ok=True)
    with OUT_META.open("w") as f:
        json.dump(summary, f, indent=2)
    print(f"  wrote summary: {OUT_META}")

    # Final verdict
    print()
    print(f"  too_short_articles (< K sentences): {len(too_short_articles)}")
    print(f"  human baseline segment mismatches: {len(human_mismatches)}")
    if too_short_articles:
        print("    ERROR: some articles could not be segmented; halt.")
        for t in too_short_articles[:10]:
            print(f"      {t}")
        return 2
    if human_mismatches:
        print("    ERROR: human segmentation diverged from the BERT human-baseline output; halt.")
        for m in human_mismatches[:10]:
            print(f"      {m}")
        return 3
    print("  ALL OK.")
    return 0


def _wc_stats(values):
    if not values:
        return {}
    s = sorted(values)
    n = len(s)
    return {
        "count": n,
        "min": s[0],
        "p25": s[n // 4],
        "median": s[n // 2],
        "p75": s[(3 * n) // 4],
        "max": s[-1],
        "mean": round(sum(s) / n, 2),
    }


if __name__ == "__main__":
    sys.exit(main())
