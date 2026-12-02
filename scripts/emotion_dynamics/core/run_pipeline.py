"""Orchestrator for BERT 28-class inference + segmentation on a corpus.

Reads a directory of .txt articles (+ optional metadata CSV), runs:
  segment -> RoBERTa/DeBERTa 28-class classify
Writes one long-format CSV: segment-level (article_id, source, condition,
news_type, K, segment_idx, segment_word_count + 28 roberta_* + 28 deberta_*).

The article-level arc metrics (peak_position_{V,A,D}, peak_count_A,
rise_rate_A, recovery_rate_A, variability_{V,A,D}) are produced separately
by core/recompute_arc_metrics_llm_judge.py, which consumes LLM-judge
consensus VAD. The Top-A artifacts are produced by core/topA.py and
cross_condition_analysis/topA_distribution.py.

Usage:
  python run_pipeline.py \
      --source human \
      --condition original \
      --texts_dir /path/to/texts \
      --metadata_csv /path/to/sources.csv \
      --output_dir /path/to/bert_inference/K8_human_corpus \
      --K 8
"""
from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import platform
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Any, Tuple

import numpy as np
import pandas as pd



TOPIC_CODE_TO_NAME = {
    "POL": "Politics",
    "HEA": "Health",
    "ENV": "Environmental Issues",
    "EBF": "Economy, Business and Finance",
    "CLJ": "Crime, Law and Justice",
    "DAA": "Disasters and Accidents",
    "SAT": "Science and Technology",
    "SOC": "Social Issues",
    "UCW": "Unrest, Conflicts and War",
}


PROJECT = Path(__file__).resolve().parents[3]

ROBERTA_ID = "SamLowe/roberta-base-go_emotions"
DEBERTA_ID = "mrm8488/deberta-v3-small-goemotions"

# Run-output root. Defaults to the release layout (results/emotion_dynamics/);
# set ED_RUN_DIR to point elsewhere (e.g. a local working directory).
RUN_DIR = Path(os.environ.get("ED_RUN_DIR", str(PROJECT / "results/emotion_dynamics")))

# Run log goes to the top of RUN_DIR. Override with RUN_LOG_PATH if needed.
RUN_LOG_PATH = os.environ.get("RUN_LOG_PATH", str(RUN_DIR / "run.log"))

def setup_logger(run_tag: str) -> logging.Logger:
    logger = logging.getLogger(f"pipeline_{run_tag}")
    logger.setLevel(logging.INFO)
    # Clear existing handlers on re-import
    for h in list(logger.handlers):
        logger.removeHandler(h)
    fmt = logging.Formatter(
        "[%(asctime)s.%(msecs)03d+08:00] [%(name)s] [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    fh = logging.FileHandler(RUN_LOG_PATH, mode="a")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    logger.addHandler(fh)
    logger.addHandler(sh)
    logger.propagate = False
    return logger


def topic_name_from_article_id(article_id: str, metadata: Dict[str, Dict[str, str]] | None) -> str:
    """Prefer metadata if article_id present; else derive from prefix."""
    if metadata and article_id in metadata:
        t = metadata[article_id].get("topic")
        if t:
            return t
    prefix = article_id.split("_")[0]
    return TOPIC_CODE_TO_NAME.get(prefix, prefix)


def load_metadata_csv(path: str | None) -> Dict[str, Dict[str, str]] | None:
    if not path or not os.path.exists(path):
        return None
    md = {}
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            art_id = row.get("final_id") or row.get("article_id") or row.get("id")
            if art_id:
                md[art_id] = row
    return md


def discover_articles(texts_dir: str) -> List[Tuple[str, str]]:
    """Return list of (article_id, full_path) for .txt files in the directory."""
    files = sorted(Path(texts_dir).glob("*.txt"))
    return [(p.stem, str(p)) for p in files]


def _git_hash() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=str(PROJECT),
        ).decode().strip()
    except Exception:
        return "unknown"


def _pip_freeze(venv_python: str = sys.executable) -> List[str]:
    try:
        out = subprocess.check_output(
            [venv_python, "-m", "pip", "freeze", "--disable-pip-version-check"],
            stderr=subprocess.DEVNULL,
        ).decode().strip().splitlines()
        return out
    except Exception:
        return []


def run_pipeline(
    source: str,
    condition: str,
    texts_dir: str,
    metadata_csv: str | None,
    output_dir: str,
    K: int,
    run_tag: str,
    seed: int = 42,
    batch_size: int = 16,
) -> Dict[str, Any]:
    """Main entry. Returns metadata dict for JSON sidecar."""
    from segment import segment_article, get_nlp
    from classify_emotions import GoEmotionsClassifier, GOEMOTIONS_LABELS
    log = setup_logger(run_tag)
    t_start = time.time()
    start_iso = time.strftime("%Y-%m-%dT%H:%M:%S+08:00", time.localtime(t_start))

    log.info(f"[{run_tag}] START source={source} condition={condition} K={K} texts_dir={texts_dir} output_dir={output_dir}")

    os.makedirs(output_dir, exist_ok=True)

    # Seed for reproducibility (classifiers are deterministic at eval but seed numpy for any shuffling/sampling)
    np.random.seed(seed)

# Preload spaCy
    get_nlp()
    log.info(f"[{run_tag}] spaCy en_core_web_sm loaded")

    # Load classifiers
    log.info(f"[{run_tag}] Loading RoBERTa classifier {ROBERTA_ID}...")
    roberta = GoEmotionsClassifier(ROBERTA_ID, device="cpu", batch_size=batch_size)
    log.info(f"[{run_tag}] RoBERTa loaded, revision={roberta.revision[:16]}...")
    log.info(f"[{run_tag}] Loading DeBERTa classifier {DEBERTA_ID}...")
    deberta = GoEmotionsClassifier(DEBERTA_ID, device="cpu", batch_size=batch_size)
    log.info(f"[{run_tag}] DeBERTa loaded, revision={deberta.revision[:16]}...")

    # Load metadata + article list
    metadata = load_metadata_csv(metadata_csv)
    articles = discover_articles(texts_dir)
    log.info(f"[{run_tag}] Discovered {len(articles)} articles")

    # Collect all segments across all articles (for batch classification)
    # Each entry: dict {article_id, news_type, article_word_count, segment_idx, text, tokens}
    all_segment_rows: List[Dict[str, Any]] = []
    # Per-article info
    article_index: Dict[str, Dict[str, Any]] = {}
    for i, (aid, path) in enumerate(articles):
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
            seg_result = segment_article(text, K=K)
            nt = topic_name_from_article_id(aid, metadata)
            article_index[aid] = {
                "article_word_count": seg_result["total_word_count"],
                "news_type": nt,
                "n_sentences": seg_result["total_sentence_count"],
            }
            for seg in seg_result["segments"]:
                all_segment_rows.append({
                    "article_id": aid,
                    "source": source,
                    "condition": condition,
                    "news_type": nt,
                    "K": K,
                    "segment_idx": seg["segment_idx"],
                    "segment_word_count": seg["word_count"],
                    "segment_text": seg["text"],
                })
        except Exception as e:
            log.error(f"[{run_tag}] FAIL article {aid}: {e}")
            raise

        if (i + 1) % 10 == 0:
            log.info(f"[{run_tag}] Segmented: {i+1}/{len(articles)} articles")

    log.info(f"[{run_tag}] Segmentation complete: {len(all_segment_rows)} segments total")

    # Batch classify with RoBERTa then DeBERTa
    texts_for_clf = [r["segment_text"] for r in all_segment_rows]
    log.info(f"[{run_tag}] Running RoBERTa on {len(texts_for_clf)} segments (batch={batch_size})...")
    roberta_probs = roberta.classify_batch(texts_for_clf)  # (N, 28)
    log.info(f"[{run_tag}] RoBERTa done, shape={roberta_probs.shape}")
    log.info(f"[{run_tag}] Running DeBERTa on {len(texts_for_clf)} segments (batch={batch_size})...")
    deberta_probs = deberta.classify_batch(texts_for_clf)  # (N, 28)
    log.info(f"[{run_tag}] DeBERTa done, shape={deberta_probs.shape}")

    # Attach classifier outputs to segment rows
    for i, row in enumerate(all_segment_rows):
        for j, lab in enumerate(GOEMOTIONS_LABELS):
            row[f"roberta_{lab}"] = float(roberta_probs[i, j])
        for j, lab in enumerate(GOEMOTIONS_LABELS):
            row[f"deberta_{lab}"] = float(deberta_probs[i, j])

    article_rows: List[Dict[str, Any]] = []
    topA_rows: List[Dict[str, Any]] = []

    # Article-level arc metrics are produced by core/recompute_arc_metrics_llm_judge.py.
    # Top-A is produced by core/topA.py.

    # Build DataFrames and write CSVs
    seg_cols = [
        "article_id", "source", "condition", "news_type", "K", "segment_idx", "segment_word_count",
    ] + [f"roberta_{lab}" for lab in GOEMOTIONS_LABELS] + \
        [f"deberta_{lab}" for lab in GOEMOTIONS_LABELS]
    # Note: segment_text excluded from CSV to keep it compact; logged in text inventory instead.

    df_seg = pd.DataFrame(all_segment_rows)[seg_cols]
    df_article = pd.DataFrame(article_rows)
    df_topA = pd.DataFrame(topA_rows)

    seg_out = os.path.join(output_dir, f"emotion_dynamics_segment_level_K{K}.csv")
    art_out = os.path.join(output_dir, f"emotion_dynamics_article_level_K{K}.csv")
    topA_out = os.path.join(output_dir, f"emotion_dynamics_topA_K{K}.csv")
    seg_text_out = os.path.join(output_dir, "segment_texts.jsonl")
    df_seg.to_csv(seg_out, index=False)
    df_article.to_csv(art_out, index=False)
    df_topA.to_csv(topA_out, index=False)
    # Standard output for all K8/K16 runs: per-segment text sidecar.
    with open(seg_text_out, "w", encoding="utf-8") as f:
        for row in all_segment_rows:
            rec = {
                "article_id": row["article_id"],
                "source": row["source"],
                "condition": row["condition"],
                "news_type": row["news_type"],
                "K": row["K"],
                "segment_idx": row["segment_idx"],
                "segment_text": row["segment_text"],
                "segment_word_count": row["segment_word_count"],
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    log.info(f"[{run_tag}] Wrote {seg_out} ({len(df_seg)} rows)")
    log.info(f"[{run_tag}] Wrote {art_out} ({len(df_article)} rows)")
    log.info(f"[{run_tag}] Wrote {topA_out} ({len(df_topA)} rows)")
    log.info(f"[{run_tag}] Wrote {seg_text_out} ({len(all_segment_rows)} records)")

    # Summary diagnostics
    summary = {
        "n_articles_processed": len(article_rows),
        "n_articles_failed": 0,
        "n_segments": len(df_seg),
        "structural_metrics_stats": {
            col: {
                "mean": float(df_article[col].mean(skipna=True)) if not df_article[col].isna().all() else None,
                "std": float(df_article[col].std(skipna=True)) if not df_article[col].isna().all() else None,
                "min": float(df_article[col].min(skipna=True)) if not df_article[col].isna().all() else None,
                "max": float(df_article[col].max(skipna=True)) if not df_article[col].isna().all() else None,
            }
            for col in ["peak_position_A", "peak_count_A", "rise_rate_A", "recovery_rate_A",
                        "variability_A", "variability_V", "variability_D"]
        },
        "runtime_seconds": time.time() - t_start,
    }

    t_end = time.time()
    meta = {
        "phase": run_tag,
        "source": source,
        "condition": condition,
        "K": K,
        "start_iso": start_iso,
        "end_iso": time.strftime("%Y-%m-%dT%H:%M:%S+08:00", time.localtime(t_end)),
        "elapsed_wall_seconds": t_end - t_start,
        "git_commit_hash": _git_hash(),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "seed": seed,
        "roberta_model_id": ROBERTA_ID,
        "roberta_revision": roberta.revision,
        "deberta_model_id": DEBERTA_ID,
        "deberta_revision": deberta.revision,
        "goemotions_labels": GOEMOTIONS_LABELS,
        "peak_threshold_delta_formula": "0.5 * std(A)",
        "inputs": {
            "texts_dir": texts_dir,
            "metadata_csv": metadata_csv,
            "output_dir": output_dir,
        },
        "diagnostics": summary,
        "pip_freeze": _pip_freeze(),
    }

    log.info(f"[{run_tag}] DONE in {meta['elapsed_wall_seconds']:.1f}s")
    return meta


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--source", required=True)
    p.add_argument("--condition", required=True)
    p.add_argument("--texts_dir", required=True)
    p.add_argument("--metadata_csv", default=None)
    p.add_argument("--output_dir", required=True)
    p.add_argument("--K", type=int, default=8)
    p.add_argument("--run_tag", default="UNKNOWN",
                   help="Run label written into output metadata (e.g. K8_HUMAN, K8_GPT_GEMINI, K16_ROBUSTNESS).")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--batch_size", type=int, default=16)
    p.add_argument("--meta_out", default=None, help="Optional path to write metadata JSON")
    args = p.parse_args()

    meta = run_pipeline(
        source=args.source,
        condition=args.condition,
        texts_dir=args.texts_dir,
        metadata_csv=args.metadata_csv,
        output_dir=args.output_dir,
        K=args.K,
        run_tag=args.run_tag,
        seed=args.seed,
        batch_size=args.batch_size,
    )
    if args.meta_out:
        with open(args.meta_out, "w") as f:
            json.dump(meta, f, indent=2, default=str)


if __name__ == "__main__":
    main()
