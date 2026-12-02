#!/usr/bin/env python3
"""Compute core intermediate statistics from the released numerical results.

The output paper_tables/stats.json contains descriptive means, within-model SIP
comparisons, cross-track summaries, case studies, agreement statistics, self-bias
results, and unpaired comparison diagnostics. Reference-paired inference and the
supplementary robustness analyses are supplied by results/robustness/ and are
read directly by the corresponding table generators.
"""
import csv
import json
import math
import os
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stats.json")

# Canonical model order used throughout the paper.
MODELS = ["gpt54", "opus47", "sonnet46", "gemini31", "deepseek", "qwen3max"]
PRETTY = {
    "gpt54": "GPT-5.4", "opus47": "Opus 4.7", "sonnet46": "Sonnet 4.6",
    "gemini31": "Gemini 3.1 Pro", "deepseek": "DeepSeek-V3.2", "qwen3max": "Qwen3-Max",
}
# Per-subsystem identifier spellings (see top-level README).
ID_ARC = {"gpt54": "gpt54", "opus47": "opus47", "sonnet46": "sonnet46",
          "gemini31": "gemini31pro", "deepseek": "deepseek_v3_2", "qwen3max": "qwen3_max"}
ID_ENT = {"gpt54": "gpt54", "opus47": "opus47", "sonnet46": "sonnet46",
          "gemini31": "gemini31", "deepseek": "deepseek", "qwen3max": "qwen3max"}
ID_DIST = {"gpt54": "gpt54", "opus47": "opus47", "sonnet46": "sonnet46",
           "gemini31": "gemini31", "deepseek": "deepseekchat", "qwen3max": "qwen3max"}

DIMS = ["D1_positioning", "D2_abstraction", "D3_temporal", "D4_framing"]
DIST_JUDGES = ["gpt54", "sonnet46", "deepseek_v4_pro"]
ARC_METRICS = ["variability_V", "variability_A", "variability_D",
               "peak_position_V", "peak_position_A", "peak_position_D"]
METRIC_ORDER = ["emotional_entropy"] + ARC_METRICS  # 7 paper metrics


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def mean(xs):
    return sum(xs) / len(xs)


def sd(xs, ddof=1):
    m = mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - ddof))


def cohens_d(a, b):
    """Unpaired Cohen's d with pooled SD (a = LLM, b = human)."""
    na, nb = len(a), len(b)
    va, vb = sd(a) ** 2, sd(b) ** 2
    sp = math.sqrt(((na - 1) * va + (nb - 1) * vb) / (na + nb - 2))
    return (mean(a) - mean(b)) / sp


def welch_t(a, b):
    na, nb = len(a), len(b)
    va, vb = sd(a) ** 2 / na, sd(b) ** 2 / nb
    t = (mean(a) - mean(b)) / math.sqrt(va + vb)
    df = (va + vb) ** 2 / (va ** 2 / (na - 1) + vb ** 2 / (nb - 1))
    return t, df


def t_sf(t, df):
    """Two-sided p-value for Student t via SciPy."""
    from scipy.stats import t as student_t
    return float(2 * student_t.sf(abs(t), df))


def betainc(a, b, x):
    """Regularized incomplete beta I_x(a,b) by continued fraction."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lbeta = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    front = math.exp(a * math.log(x) + b * math.log(1 - x) - lbeta) / a
    # Lentz continued fraction
    f, c, d = 1.0, 1.0, 0.0
    for i in range(200):
        m = i // 2
        if i == 0:
            num = 1.0
        elif i % 2 == 0:
            num = m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m))
        else:
            num = -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))
        d = 1.0 + num * d
        d = 1.0 / (d if abs(d) > 1e-30 else 1e-30)
        c = 1.0 + num / (c if abs(c) > 1e-30 else 1e-30)
        f *= c * d
        if abs(1.0 - c * d) < 1e-12:
            break
    val = front * (f - 1.0)
    return val if a / (a + b) > x or val <= 1 else min(val, 1.0)


def welch_p(a, b):
    t, df = welch_t(a, b)
    return t, df, t_sf(abs(t), df)


def bh_fdr(pvals):
    """Benjamini-Hochberg adjusted q-values."""
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    q = [0.0] * m
    prev = 1.0
    for rank_from_top in range(m - 1, -1, -1):
        i = order[rank_from_top]
        val = pvals[i] * m / (rank_from_top + 1)
        prev = min(prev, val)
        q[i] = prev
    return q


def wilcoxon_signed_rank(diffs):
    """Paired Wilcoxon signed-rank with normal approximation (ties handled)."""
    d = [x for x in diffs if x != 0]
    n = len(d)
    if n == 0:
        return 0.0, 1.0
    ranked = sorted(range(n), key=lambda i: abs(d[i]))
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and abs(d[ranked[j + 1]]) == abs(d[ranked[i]]):
            j += 1
        r = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[ranked[k]] = r
        i = j + 1
    w_plus = sum(r for r, x in zip(ranks, d) if x > 0)
    mu = n * (n + 1) / 4.0
    sigma = math.sqrt(n * (n + 1) * (2 * n + 1) / 24.0)
    z = (w_plus - mu) / sigma
    from scipy.stats import wilcoxon
    p = float(wilcoxon(diffs, zero_method="wilcox", correction=False,
                       alternative="two-sided", method="auto").pvalue)
    return z, p


def dz(diffs):
    return mean(diffs) / sd(diffs)


stats = {"models": MODELS, "pretty": PRETTY}

# ---------------------------------------------------------------- Track 1 ---
arc_full = read_csv(os.path.join(
    RES, "emotion_dynamics/cross_method/article_metrics/K8_full_corpus/emotion_dynamics_article_level_K8.csv"))
arc_hum = read_csv(os.path.join(
    RES, "emotion_dynamics/cross_method/article_metrics/K8_human_corpus/emotion_dynamics_article_level_K8.csv"))
ent_rows = read_csv(os.path.join(RES, "emotion_dynamics/llm_judge/by_source_headline_K8.csv"))

ent_by_uid = {r["article_uid"]: float(r["emotional_entropy"]) for r in ent_rows}
hum_vals = {m: [float(r[m]) for r in arc_hum] for m in ARC_METRICS}
hum_vals["emotional_entropy"] = [float(r["emotional_entropy"]) for r in ent_rows if r["source"] == "human"]

so_vals, sip_vals = {}, {}
for model in MODELS:
    for cond, store in (("skeleton_only", so_vals), ("skeleton_plus_sip", sip_vals)):
        rows = sorted((r for r in arc_full if r["source"] == ID_ARC[model] and r["condition"] == cond),
                      key=lambda r: r["article_id"])
        store[model] = {m: [float(r[m]) for r in rows] for m in ARC_METRICS}
        store[model]["emotional_entropy"] = [
            ent_by_uid[f"{ID_ENT[model]}__{cond}__{r['article_id']}"] for r in rows]
        store[model]["_ids"] = [r["article_id"] for r in rows]

# H-vs-LLM Welch t on 7 metrics x 6 LLMs under SO, BH-FDR within the group.
tests = []
for metric in METRIC_ORDER:
    for model in MODELS:
        a, b = so_vals[model][metric], hum_vals[metric]
        t, df, p = welch_p(a, b)
        tests.append({"metric": metric, "model": model, "d": cohens_d(a, b),
                      "mean_llm": mean(a), "mean_human": mean(b), "t": t, "df": df, "p": p})
qs = bh_fdr([x["p"] for x in tests])
for x, q in zip(tests, qs):
    x["q"] = q
    x["sig"] = q < 0.05
stats["track1_h_vs_llm_SO"] = tests

# SO-vs-SIP paired Wilcoxon, 7 metrics x 6 LLMs, BH-FDR within the group.
sip_tests = []
for metric in METRIC_ORDER:
    for model in MODELS:
        a = so_vals[model][metric]
        b = sip_vals[model][metric]
        diffs = [y - x for x, y in zip(a, b)]  # SIP - SO
        z, p = wilcoxon_signed_rank(diffs)
        sip_tests.append({"metric": metric, "model": model, "dz": dz(diffs), "z": z, "p": p})
qs = bh_fdr([x["p"] for x in sip_tests])
for x, q in zip(sip_tests, qs):
    x["q"] = q
    x["sig"] = q < 0.05
stats["track1_so_vs_sip"] = sip_tests
stats["track1_so_vs_sip_min_raw_p"] = min(x["p"] for x in sip_tests)
stats["track1_so_vs_sip_n_sig"] = sum(x["sig"] for x in sip_tests)

# Per-topic entropy under SO (Section 5.2).
topic_of = {}
for r in arc_full:
    topic_of[r["article_id"]] = r["article_id"][:3]
ent_topic = defaultdict(list)
for r in ent_rows:
    aid = r["article_uid"].split("__")[-1]
    src = r["source"]
    if src == "human" or r["condition"] == "skeleton_only":
        ent_topic[(src, aid[:3])].append(float(r["emotional_entropy"]))
stats["entropy_by_topic"] = {f"{s}|{t}": round(mean(v), 4)
                             for (s, t), v in sorted(ent_topic.items())}

# Case A: DAA peak positions, Sonnet 4.6 SIP vs human (Figure 5a/c).
cons = read_csv(os.path.join(RES, "emotion_dynamics/llm_judge/consensus_vad_K8.csv"))
by_article = defaultdict(dict)
for r in cons:
    by_article[r["article_uid"]][int(r["segment_idx"])] = float(r["arousal"])
def peak_seg(uid):
    segs = by_article[uid]
    return max(segs, key=lambda k: segs[k])
daa_ids = [f"DAA_{i:03d}" for i in range(1, 11)]
stats["caseA"] = {
    "human_peaks": {a: peak_seg(f"human__{a}") for a in daa_ids},
    "sonnet_sip_peaks": {a: peak_seg(f"sonnet46__skeleton_plus_sip__{a}") for a in daa_ids},
    "sonnet_so_peaks": {a: peak_seg(f"sonnet46__skeleton_only__{a}") for a in daa_ids},
    "daa007_human": [by_article["human__DAA_007"][k] for k in range(1, 9)],
    "daa007_sonnet_sip": [by_article["sonnet46__skeleton_plus_sip__DAA_007"][k] for k in range(1, 9)],
    "daa_heatmap_human": {a: [by_article[f"human__{a}"][k] for k in range(1, 9)] for a in daa_ids},
    "daa_heatmap_sonnet": {a: [by_article[f"sonnet46__skeleton_plus_sip__{a}"][k] for k in range(1, 9)]
                            for a in daa_ids},
}

# ---------------------------------------------------------------- Track 2 ---
dist = read_csv(os.path.join(RES, "distance_evaluation/scores/combined_dimensions.csv"))
for r in dist:
    for d in DIMS:
        r[d] = float(r[d])

hum_dist = [r for r in dist if r["source"] == "human"]
stats["dist_human_dim_means"] = {d: round(mean([r[d] for r in hum_dist]), 3) for d in DIMS}
stats["dist_human_overall"] = round(mean([r[d] for r in hum_dist for d in DIMS]), 3)

per_model = {}
for model in MODELS:
    rows = [r for r in dist if r["model"] == ID_DIST[model] and r["condition"] == "skeleton_only"]
    per_model[model] = {
        "overall": round(mean([r[d] for r in rows for d in DIMS]), 3),
        "dims": {d: round(mean([r[d] for r in rows]), 3) for d in DIMS},
        "dims_d": {d: round(cohens_d([r[d] for r in rows], [r[d] for r in hum_dist]), 3) for d in DIMS},
    }
stats["dist_per_model_SO"] = per_model

# H-vs-LLM per dimension per judge (LLM pooled over 6 models, SO),
# plus one all-judge overall test.
dist_tests = []
for judge in DIST_JUDGES:
    for d in DIMS:
        llm = [r[d] for r in dist if r["source"] == "llm" and r["condition"] == "skeleton_only"
               and r["judge"] == judge]
        hum = [r[d] for r in hum_dist if r["judge"] == judge]
        t, df, p = welch_p(llm, hum)
        dist_tests.append({"dim": d, "judge": judge, "d": cohens_d(llm, hum),
                           "mean_llm": mean(llm), "mean_human": mean(hum), "p": p})
overall_llm = [r[d] for r in dist if r["source"] == "llm" and r["condition"] == "skeleton_only" for d in DIMS]
overall_hum = [r[d] for r in hum_dist for d in DIMS]
t, df, p = welch_p(overall_llm, overall_hum)
dist_tests.append({"dim": "overall", "judge": "all", "d": cohens_d(overall_llm, overall_hum),
                   "mean_llm": mean(overall_llm), "mean_human": mean(overall_hum), "p": p})
qs = bh_fdr([x["p"] for x in dist_tests])
for x, q in zip(dist_tests, qs):
    x["q"] = q
    x["sig"] = q < 0.05
stats["track2_h_vs_llm_SO"] = dist_tests

# SO-vs-SIP paired Wilcoxon per dimension per judge (n = 540 model x event pairs).
dist_sip_tests = []
key = lambda r: (r["model"], r["event_id"], r["judge"])
so_map = {key(r): r for r in dist if r["condition"] == "skeleton_only"}
sip_map = {key(r): r for r in dist if r["condition"] == "skeleton_plus_sip"}
for judge in DIST_JUDGES:
    for d in DIMS:
        pairs = [(so_map[k][d], sip_map[k][d]) for k in so_map
                 if k in sip_map and k[2] == judge]
        diffs = [b - a for a, b in pairs]
        z, p = wilcoxon_signed_rank(diffs)
        dist_sip_tests.append({"dim": d, "judge": judge, "dz": dz(diffs), "n": len(diffs),
                               "mean_so": mean([a for a, _ in pairs]),
                               "mean_sip": mean([b for _, b in pairs]), "p": p})
qs = bh_fdr([x["p"] for x in dist_sip_tests])
for x, q in zip(dist_sip_tests, qs):
    x["q"] = q
    x["sig"] = q < 0.05
stats["track2_so_vs_sip"] = dist_sip_tests

# Gap closure per dimension: (SO - SIP) / (SO - human), LLM-pooled, judges pooled.
closure = {}
for d in DIMS:
    so_m = mean([r[d] for r in dist if r["source"] == "llm" and r["condition"] == "skeleton_only"])
    sip_m = mean([r[d] for r in dist if r["source"] == "llm" and r["condition"] == "skeleton_plus_sip"])
    h_m = mean([r[d] for r in hum_dist])
    closure[d] = {"so": round(so_m, 3), "sip": round(sip_m, 3), "human": round(h_m, 3),
                  "closure": round((so_m - sip_m) / (so_m - h_m), 3)}
stats["sip_gap_closure"] = closure

per_model_closure = {}
for model in MODELS:
    so_m = mean([r[d] for r in dist if r["model"] == ID_DIST[model]
                 and r["condition"] == "skeleton_only" for d in DIMS])
    sip_m = mean([r[d] for r in dist if r["model"] == ID_DIST[model]
                  and r["condition"] == "skeleton_plus_sip" for d in DIMS])
    h_m = stats["dist_human_overall"]
    per_model_closure[model] = round((so_m - sip_m) / (so_m - h_m), 3)
stats["sip_gap_closure_per_model"] = per_model_closure

# Judge self-bias (from released significance file, which stores the 8 tests).
selfbias = read_csv(os.path.join(RES, "distance_evaluation/significance/significance_results.csv"))
stats["self_bias"] = [
    {"comparison": r["comparison"], "dim": r["dimension"], "judge": r["judge"],
     "d": float(r["effect_size"]), "fdr_p": float(r["fdr_p"]),
     "mean_self": float(r["mean_llm"]), "mean_other": float(r["mean_human"])}
    for r in selfbias if r["comparison_group"] == "judge_self_bias"]

# Case B: UCW_007 Likert profile (judges pooled), human vs Qwen SO vs Qwen SIP.
def dim_profile(rows):
    return {d: round(mean([r[d] for r in rows]), 3) for d in DIMS}
stats["caseB"] = {
    "human": dim_profile([r for r in hum_dist if r["event_id"] == "UCW_007"]),
    "qwen_so": dim_profile([r for r in dist if r["model"] == "qwen3max"
                            and r["condition"] == "skeleton_only" and r["event_id"] == "UCW_007"]),
    "qwen_sip": dim_profile([r for r in dist if r["model"] == "qwen3max"
                             and r["condition"] == "skeleton_plus_sip" and r["event_id"] == "UCW_007"]),
}

# ------------------------------------------------------------ Cross-track ---
xt = read_csv(os.path.join(RES, "cross_track_correlation.csv"))
XT_ID = {"gpt54": "gpt54", "opus47": "opus47", "sonnet46": "sonnet46",
         "gemini31": "gemini31pro", "deepseek": "deepseek_v3_2", "qwen3max": "qwen3_max"}
XT_METRICS = {"emotional_entropy", "variability_V", "variability_A", "variability_D",
              "peak_position_V", "peak_position_A", "peak_position_D"}
coupling = {}
pair_signs = defaultdict(list)
for label, src, cond in ([("human", "human", "original")] +
                         [(m, XT_ID[m], "skeleton_only") for m in MODELS]):
    cell = [r for r in xt if r["source"] == src and r["condition"] == cond
            and r["emotion_metric"] in XT_METRICS]
    sig = [r for r in cell if float(r["spearman_p"]) < 0.05]
    coupling[label] = {
        "n_pairs": len(cell),
        "n_sig": len(sig),
        "max_abs_rho": round(max(abs(float(r["spearman_r"])) for r in cell), 3),
        "sig_pairs": [{"em": r["emotion_metric"], "dd": r["distance_dimension"],
                       "rho": round(float(r["spearman_r"]), 3)} for r in sig],
    }
    if label != "human":
        for r in sig:
            pair_signs[(r["emotion_metric"], r["distance_dimension"])].append(
                (label, 1 if float(r["spearman_r"]) > 0 else -1))
stats["cross_track"] = coupling
stats["recurring_pairs"] = {f"{em}|{dd}": v for (em, dd), v in pair_signs.items()
                            if len(v) >= 4 and abs(sum(s for _, s in v)) == len(v)}

# Figure 7 panels: rho for peak_position_A x D3 and emotional_entropy x D3, per source.
fig7 = {}
for label, src, cond in ([("human", "human", "original")] +
                         [(m, XT_ID[m], "skeleton_only") for m in MODELS]):
    row = {}
    for em in ("peak_position_A", "emotional_entropy"):
        r = next(r for r in xt if r["source"] == src and r["condition"] == cond
                 and r["emotion_metric"] == em and r["distance_dimension"] == "D3_temporal")
        row[em] = {"rho": round(float(r["spearman_r"]), 3), "p": float(r["spearman_p"])}
    fig7[label] = row
stats["fig7_D3_couplings"] = fig7

# --------------------------------------------------------------- Agreement --
irr8 = read_csv(os.path.join(RES, "emotion_dynamics/llm_judge/irr_K8.csv"))
irr16 = read_csv(os.path.join(RES, "emotion_dynamics/llm_judge/irr_K16.csv"))
irr8_overall_path = os.path.join(RES, "emotion_dynamics/llm_judge/irr_K8_three_judge_overall.csv")
def irr_table(rows):
    out = {}
    for r in rows:
        key = f"{r.get('task', r.get('family', ''))}|{r.get('dimension', r.get('name', ''))}"
        out[key] = {k: r[k] for k in r}
    return out
stats["irr_K8_raw"] = irr_table(irr8)
stats["irr_K16_raw"] = irr_table(irr16)
if os.path.exists(irr8_overall_path):
    stats["irr_K8_three_judge_overall"] = irr_table(read_csv(irr8_overall_path))

with open(OUT, "w") as f:
    json.dump(stats, f, indent=1)

# Print the core statistics for inspection.
print("== entropy means (SO) ==")
for model in ["gpt54", "opus47", "sonnet46", "gemini31", "deepseek", "qwen3max"]:
    print(f"  {model}: {mean(so_vals[model]['emotional_entropy']):.3f}")
print(f"  human: {mean(hum_vals['emotional_entropy']):.3f}")
print("== Fig2 d + q (SO) ==")
for metric in METRIC_ORDER:
    row = [x for x in tests if x["metric"] == metric]
    print(f"  {metric:22s} " + " ".join(
        f"{x['d']:+.2f}{'*' if x['sig'] else ' '}" for x in row))
print("== per-model FDR-sig counts ==")
for model in MODELS:
    n = sum(1 for x in tests if x["model"] == model and x["sig"])
    print(f"  {model}: {n}/7")
print("== dist overall SO ==", {m: per_model[m]["overall"] for m in MODELS})
print("== track2 H-vs-LLM ==")
for x in dist_tests:
    print(f"  {x['dim']:15s} {x['judge']:8s} d={x['d']:+.2f} q={x['q']:.2e}")
print("== track2 SO-vs-SIP dz ==")
for x in dist_sip_tests:
    print(f"  {x['dim']:15s} {x['judge']:8s} dz={x['dz']:+.3f} q={x['q']:.2e}")
print("== gap closure ==", {d: closure[d]["closure"] for d in DIMS})
print("== per-model closure ==", per_model_closure)
print("== cross-track ==")
for k, v in coupling.items():
    print(f"  {k}: {v['n_sig']}/{v['n_pairs']} max|rho|={v['max_abs_rho']}")
print("== recurring pairs (>=4 LLMs, same sign) ==")
for k, v in stats["recurring_pairs"].items():
    print(f"  {k}: {[m for m, _ in v]}")
print("== caseA sonnet SIP peaks ==", stats["caseA"]["sonnet_sip_peaks"])
print("== caseA human peaks ==", stats["caseA"]["human_peaks"])
print("== caseB ==", stats["caseB"])
print("== SIP wilcoxon: n FDR-sig ==", stats["track1_so_vs_sip_n_sig"],
      "min raw p =", round(stats["track1_so_vs_sip_min_raw_p"], 4))
