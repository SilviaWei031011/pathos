"""
Generate the cross-model × cross-topic report tables and the cross-track
correlation table for the Pathos benchmark paper.

Output files:
- results/emotion_dynamics/by_model_by_topic.csv
- results/distance_evaluation/by_model_by_topic.csv
- results/cross_track_correlation.csv
"""
import pandas as pd
import numpy as np
from pathlib import Path
from collections import Counter
from scipy import stats

RELEASE_ROOT = Path(__file__).resolve().parents[2]
RESULTS = RELEASE_ROOT / "results"
EM_FULL = RESULTS / "emotion_dynamics" / "cross_method" / "article_metrics" / "K8_full_corpus" / "emotion_dynamics_article_level_K8.csv"
EM_HUM = RESULTS / "emotion_dynamics" / "cross_method" / "article_metrics" / "K8_human_corpus" / "emotion_dynamics_article_level_K8.csv"
EM_ENTROPY = RESULTS / "emotion_dynamics" / "llm_judge" / "by_source_headline_K8.csv"
DIST = RESULTS / "distance_evaluation" / "scores" / "distance_scores_final.csv"

OUT_EM = RESULTS / "emotion_dynamics" / "by_model_by_topic.csv"
OUT_DIST = RESULTS / "distance_evaluation" / "by_model_by_topic.csv"
OUT_CROSS = RESULTS / "cross_track_correlation.csv"

EMOTION_METRICS = [
    "peak_position_V", "peak_position_A", "peak_position_D",
    "peak_count_A", "rise_rate_A", "recovery_rate_A",
    "variability_V", "variability_A", "variability_D",
    "emotional_entropy",
]

DISTANCE_METRICS = ["D1_positioning", "D2_abstraction", "D3_temporal", "D4_framing"]

MODEL_MAP = {"gemini31": "gemini31pro", "deepseekchat": "deepseek_v3_2", "qwen3max": "qwen3_max"}

# Map llm_judge file's source names → em canonical source names
ENTROPY_SOURCE_MAP = {"deepseek": "deepseek_v3_2", "gemini31": "gemini31pro", "qwen3max": "qwen3_max"}


def cohens_d(a, b):
    a, b = np.asarray(a), np.asarray(b)
    a = a[~np.isnan(a)]
    b = b[~np.isnan(b)]
    if len(a) < 2 or len(b) < 2:
        return np.nan
    s1, s2 = a.std(ddof=1), b.std(ddof=1)
    n1, n2 = len(a), len(b)
    pooled = np.sqrt(((n1 - 1) * s1**2 + (n2 - 1) * s2**2) / (n1 + n2 - 2))
    if pooled == 0:
        return np.nan
    return (a.mean() - b.mean()) / pooled


def load_emotion():
    em_llm = pd.read_csv(EM_FULL)
    em_hum = pd.read_csv(EM_HUM)
    em = pd.concat([em_llm, em_hum], ignore_index=True)
    em["topic"] = em["article_id"].str.split("_").str[0]

    # Merge in emotional_entropy from the llm_judge file (the 10th metric; see docs/emotion_dynamics_methodology.md §6)
    ent = pd.read_csv(EM_ENTROPY)[["article_uid", "source", "condition", "emotional_entropy"]]
    # Parse article_id from article_uid: last "__"-separated chunk
    # LLM: "{source}__{condition}__{article_id}"; human: "human__{article_id}"
    ent["article_id"] = ent["article_uid"].str.rsplit("__", n=1).str[1]
    ent["source_norm"] = ent["source"].replace(ENTROPY_SOURCE_MAP)
    ent["condition_norm"] = ent["condition"].fillna("original")
    ent_keys = ent[["article_id", "source_norm", "condition_norm", "emotional_entropy"]].rename(
        columns={"source_norm": "source", "condition_norm": "condition"}
    )
    em = em.merge(ent_keys, on=["article_id", "source", "condition"], how="left", validate="one_to_one")
    missing = em["emotional_entropy"].isna().sum()
    if missing > 0:
        print(f"[WARN] {missing} rows missing emotional_entropy after merge")
    return em


def load_distance():
    dist = pd.read_csv(DIST)
    dist["source_norm"] = dist["model"].replace(MODEL_MAP)
    dist["condition_norm"] = dist["condition"].apply(
        lambda c: "original" if pd.isna(c) or str(c) in ("na", "NA", "", "nan") else c
    )
    # Drop dist's source/condition/topic/article_id to avoid suffix collision with em on merge.
    # The right-side join keys are source_norm/condition_norm/event_id.
    dist = dist.drop(columns=["source", "condition", "topic", "article_id"])
    return dist


def verify_join():
    print("=" * 60)
    print("PRE-CHECK: JOIN VERIFICATION")
    print("=" * 60)
    em = load_emotion()
    dist = load_distance()
    print(f"em rows (LLM + human): {len(em)}")
    print(f"dist rows: {len(dist)}")

    joined = em.merge(
        dist,
        left_on=["article_id", "source", "condition"],
        right_on=["event_id", "source_norm", "condition_norm"],
        how="outer",
        indicator=True,
        suffixes=("_em", "_dist"),
    )
    print(f"\nJoin indicator distribution:")
    print(joined["_merge"].value_counts())

    unmatched_em = joined[joined["_merge"] == "left_only"]
    unmatched_dist = joined[joined["_merge"] == "right_only"]
    if len(unmatched_em) > 0:
        print(f"\n[WARN]  Unmatched em side ({len(unmatched_em)} rows):")
        print(unmatched_em[["article_id", "source", "condition"]].head(10).to_string())
    if len(unmatched_dist) > 0:
        print(f"\n[WARN]  Unmatched dist side ({len(unmatched_dist)} rows):")
        print(unmatched_dist[["event_id", "source_norm", "condition_norm"]].head(10).to_string())

    matched = joined[joined["_merge"] == "both"].copy()
    topic_col = "topic_em" if "topic_em" in matched.columns else "topic"
    cell_sizes = matched.groupby(["source", "condition", topic_col]).size()
    size_dist = Counter(cell_sizes.values)
    print(f"\nMatched rows: {len(matched)} (expect 1170)")
    print(f"Cell size distribution: {dict(size_dist)}")
    print(f"Total cells: {len(cell_sizes)} (expect 117 = 13 x 9)")

    non_10 = cell_sizes[cell_sizes != 10]
    if len(non_10) > 0:
        print(f"\n[WARN]  Cells with N != 10:\n{non_10}")
    else:
        print("\n[OK] ALL CELLS uniform N=10")

    return matched, topic_col


def report_a_emotion(em):
    print("\n" + "=" * 60)
    print("REPORT A: emotion_dynamics/by_model_by_topic.csv")
    print("=" * 60)

    em["condition_view"] = em["condition"]
    rows = []

    for source in sorted(em["source"].unique()):
        for cond in sorted(em[em["source"] == source]["condition_view"].unique()):
            cell_df = em[(em["source"] == source) & (em["condition_view"] == cond)]
            for topic in sorted(cell_df["topic"].unique()):
                topic_cell = cell_df[cell_df["topic"] == topic]
                human_topic = em[(em["source"] == "human") & (em["topic"] == topic)]
                for metric in EMOTION_METRICS:
                    cell_vals = pd.to_numeric(topic_cell[metric], errors="coerce")
                    human_vals = pd.to_numeric(human_topic[metric], errors="coerce")
                    if source == "human":
                        d = np.nan
                    else:
                        d = cohens_d(cell_vals.dropna().values, human_vals.dropna().values)
                    rows.append({
                        "source": source,
                        "condition_view": cond,
                        "topic": topic,
                        "metric": metric,
                        "mean": cell_vals.mean(),
                        "std": cell_vals.std(ddof=1),
                        "n": int(cell_vals.notna().sum()),
                        "human_mean": human_vals.mean(),
                        "human_std": human_vals.std(ddof=1),
                        "cohens_d_vs_human_same_topic": d,
                    })

    df = pd.DataFrame(rows)
    OUT_EM.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT_EM, index=False, float_format="%.6f")
    print(f"Wrote: {OUT_EM}")
    print(f"Rows: {len(df)} (expect 13 source-cond x 9 topic x 10 metric = 1170)")
    print(f"\nSample (first 5 rows):")
    print(df.head().to_string(index=False))


def report_a_distance(matched, topic_col):
    print("\n" + "=" * 60)
    print("REPORT A: distance_evaluation/by_model_by_topic.csv")
    print("=" * 60)

    rows = []
    for source in sorted(matched["source"].unique()):
        cond_col = "condition_em" if "condition_em" in matched.columns else "condition"
        for cond in sorted(matched[matched["source"] == source][cond_col].unique()):
            cell_df = matched[(matched["source"] == source) & (matched[cond_col] == cond)]
            for topic in sorted(cell_df[topic_col].unique()):
                topic_cell = cell_df[cell_df[topic_col] == topic]
                human_topic = matched[(matched["source"] == "human") & (matched[topic_col] == topic)]
                for metric in DISTANCE_METRICS:
                    cell_vals = pd.to_numeric(topic_cell[metric], errors="coerce")
                    human_vals = pd.to_numeric(human_topic[metric], errors="coerce")
                    if source == "human":
                        d = np.nan
                    else:
                        d = cohens_d(cell_vals.dropna().values, human_vals.dropna().values)
                    rows.append({
                        "source": source,
                        "condition_view": cond,
                        "topic": topic,
                        "metric": metric,
                        "mean": cell_vals.mean(),
                        "std": cell_vals.std(ddof=1),
                        "n": int(cell_vals.notna().sum()),
                        "human_mean": human_vals.mean(),
                        "human_std": human_vals.std(ddof=1),
                        "cohens_d_vs_human_same_topic": d,
                    })

    df = pd.DataFrame(rows)
    OUT_DIST.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT_DIST, index=False, float_format="%.6f")
    print(f"Wrote: {OUT_DIST}")
    print(f"Rows: {len(df)} (expect 13 source-cond x 9 topic x 4 metric = 468)")
    print(f"\nSample (first 5 rows):")
    print(df.head().to_string(index=False))


def report_b_cross_track(matched, topic_col):
    print("\n" + "=" * 60)
    print("REPORT B: cross_track_correlation.csv")
    print("=" * 60)

    rows = []
    cond_col = "condition_em" if "condition_em" in matched.columns else "condition"
    
    for source in sorted(matched["source"].unique()):
        src_df = matched[matched["source"] == source]
        for cond in sorted(src_df[cond_col].unique()):
            group_df = src_df[src_df[cond_col] == cond]
            n = len(group_df)
            for em_metric in EMOTION_METRICS:
                for dist_metric in DISTANCE_METRICS:
                    x = pd.to_numeric(group_df[em_metric], errors="coerce")
                    y = pd.to_numeric(group_df[dist_metric], errors="coerce")
                    valid = x.notna() & y.notna()
                    x_v, y_v = x[valid].values, y[valid].values
                    if len(x_v) < 3:
                        pearson_r = pearson_p = spearman_r = spearman_p = np.nan
                    else:
                        try:
                            pearson_r, pearson_p = stats.pearsonr(x_v, y_v)
                            spearman_r, spearman_p = stats.spearmanr(x_v, y_v)
                        except Exception:
                            pearson_r = pearson_p = spearman_r = spearman_p = np.nan
                    rows.append({
                        "source": source,
                        "condition": cond,
                        "emotion_metric": em_metric,
                        "distance_dimension": dist_metric,
                        "n": int(valid.sum()),
                        "pearson_r": pearson_r,
                        "pearson_p": pearson_p,
                        "spearman_r": spearman_r,
                        "spearman_p": spearman_p,
                    })

    df = pd.DataFrame(rows)
    OUT_CROSS.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT_CROSS, index=False, float_format="%.6f")
    print(f"Wrote: {OUT_CROSS}")
    print(f"Rows: {len(df)} (expect 13 source-cond x 10 emotion x 4 distance = 520)")
    print(f"\nSample (first 5 rows):")
    print(df.head().to_string(index=False))


def main():
    matched, topic_col = verify_join()
    if len(matched) != 1170:
        print(f"\n[WARN]  Aborting reports - matched rows {len(matched)} != 1170")
        return
    
    em_full = load_emotion()
    report_a_emotion(em_full)
    report_a_distance(matched, topic_col)
    report_b_cross_track(matched, topic_col)

    print("\n" + "=" * 60)
    print("ALL REPORTS GENERATED")
    print("=" * 60)
    for p in [OUT_EM, OUT_DIST, OUT_CROSS]:
        print(f"  {p}")


if __name__ == "__main__":
    main()
