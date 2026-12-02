#!/usr/bin/env python3
"""Offline article-cluster analysis of the frozen 18-article stability study.

Uses existing consensus article metrics at their saved precision. No API,
credentials, main-study recomputation, or Git operations are performed. Outputs
are created together after validation; a rerun only verifies identical bytes.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import platform
import sys
import warnings

sys.dont_write_bytecode = True
import numpy as np
import pandas as pd
import scipy
from scipy.stats import bootstrap, t

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "results/robustness/generation_stability"
OUTPUT = BASE / "analysis"
MODELS = ("qwen3max", "gpt54")
SIX_MODELS = ("qwen3max", "gpt54", "gemini31", "deepseekchat", "sonnet46", "opus47")
JUDGES = ("gpt54", "sonnet46", "deepseek_v4_pro")
EMOTION = ("peak_position_V", "peak_position_A", "peak_position_D",
           "variability_V", "variability_A", "variability_D", "emotional_entropy")
DISTANCE = ("D1_positioning", "D2_abstraction", "D3_temporal", "D4_framing")
METRICS = EMOTION + DISTANCE
SOURCE_MAP = {
    "qwen3max": ("qwen3_max", "qwen3max"),
    "gpt54": ("gpt54", "gpt54"),
    "gemini31": ("gemini31pro", "gemini31"),
    "deepseekchat": ("deepseek_v3_2", "deepseek"),
    "sonnet46": ("sonnet46", "sonnet46"),
    "opus47": ("opus47", "opus47"),
    "human": ("human", "human"),
}
SEED, N_BOOT, CONFIDENCE, K = 20260902, 10000, 0.95, 3
INPUTS = {}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def track(path):
    path = Path(path).resolve()
    data = path.read_bytes()
    name = str(path.relative_to(ROOT))
    entry = {"sha256": sha(data), "bytes": len(data)}
    if name in INPUTS and INPUTS[name] != entry:
        raise RuntimeError("Input changed during analysis: " + name)
    INPUTS[name] = entry
    return path


def read_csv(path, **kwargs):
    return pd.read_csv(track(path), float_precision="round_trip", **kwargs)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_inputs():
    subset = read_csv(ROOT / "results/robustness/subset_18/subset_ids.csv", comment="#")
    ids = subset.article_id.tolist()
    require(len(ids) == len(set(ids)) == 18, "Expected 18 unique frozen article IDs")
    data = read_csv(BASE / "scoring/metrics/article_metrics.csv")
    require(list(data.columns) == ["model_key", "article_id", "draft_no"] + list(METRICS),
            "Stability metric columns changed")
    require(len(data) == 108 and not data.duplicated(["model_key", "article_id", "draft_no"]).any(),
            "Expected 108 unique draft metric rows")
    expected = {(m, a, d) for m in MODELS for a in ids for d in (1, 2, 3)}
    require(set(data[["model_key", "article_id", "draft_no"]].itertuples(index=False, name=None)) == expected,
            "Stability article/model/draft grid changed")
    index = data.set_index(["model_key", "article_id", "draft_no"])
    drafts = np.array([[[index.loc[(m, a, d), list(METRICS)].to_numpy(float)
                        for d in (1, 2, 3)] for a in ids] for m in MODELS])

    article_base = ROOT / "results/emotion_dynamics/cross_method/article_metrics"
    arcs_full = read_csv(article_base / "K8_full_corpus/emotion_dynamics_article_level_K8.csv")
    arcs_human = read_csv(article_base / "K8_human_corpus/emotion_dynamics_article_level_K8.csv")
    entropy = read_csv(ROOT / "results/emotion_dynamics/llm_judge/by_source_headline_K8.csv")
    require(entropy.article_uid.is_unique, "Duplicate main entropy article ID")
    entropy = entropy.set_index("article_uid")
    distance = read_csv(ROOT / "results/distance_evaluation/scores/combined_dimensions.csv")
    references = []
    for model in SIX_MODELS + ("human",):
        arc_source, entropy_source = SOURCE_MAP[model]
        condition = "original" if model == "human" else "skeleton_only"
        arcs = arcs_human if model == "human" else arcs_full
        arcs = arcs[(arcs.source == arc_source) & (arcs.condition == condition) & arcs.article_id.isin(ids)]
        require(len(arcs) == 18 and arcs.article_id.is_unique and set(arcs.article_id) == set(ids),
                "Main arc grid incomplete for " + model)
        require(set(arcs.K) == {8}, "Main arc K differs from 8")
        arcs = arcs.set_index("article_id")
        dist_cond = "na" if model == "human" else "skeleton_only"
        dist = distance[(distance.model == model) & (distance.condition == dist_cond) & distance.event_id.isin(ids)]
        require(len(dist) == 54 and not dist.duplicated(["event_id", "judge"]).any(),
                "Main distance grid incomplete for " + model)
        require(set(zip(dist.event_id, dist.judge)) == {(a, j) for a in ids for j in JUDGES},
                "Main distance judges differ from the three main-study raters")
        rows = []
        for aid in ids:
            uid = "human__" + aid if model == "human" else entropy_source + "__skeleton_only__" + aid
            require(uid in entropy.index, "Missing main entropy article")
            erow = entropy.loc[uid]
            require(erow.source == entropy_source and (model == "human" or erow.condition == "skeleton_only"),
                    "Main entropy source/condition mismatch")
            scores = dist[dist.event_id == aid].set_index("judge").loc[list(JUDGES), list(DISTANCE)]
            row = [float(arcs.loc[aid, m]) for m in EMOTION[:-1]]
            row += [float(erow.emotional_entropy)]
            row += scores.mean(axis=0).tolist()
            rows.append(row)
        references.append(rows)
    # Drafts are model × article × draft × metric; main/human begin with article.
    references = np.asarray(references, dtype=float)
    main = references[:6].transpose(1, 0, 2)
    human = references[6]
    require(drafts.shape == (2, 18, 3, 11) and main.shape == (18, 6, 11) and human.shape == (18, 11),
            "Unexpected analysis array shape")
    for values in (drafts, main, human):
        require(np.isfinite(values).all(), "Nonfinite metric input")
        require(((values[..., :3] >= 0.125) & (values[..., :3] <= 1)).all(), "Peak position outside K8 range")
        require((values[..., 3:6] >= 0).all(), "Negative variability")
        require(((values[..., 6] >= 0) & (values[..., 6] <= np.log2(7))).all(), "Entropy outside range")
        require(((values[..., 7:] >= 1) & (values[..., 7:] <= 5)).all(), "Distance outside raw 1–5 range")
    # These source files document why the saved metrics are canonical consensus
    # outputs. They are read/hash-tracked, never imported or executed.
    for source in ("scripts/emotion_dynamics/core/structural_metrics.py",
                   "scripts/emotion_dynamics/llm_judge/by_source_headline.py"):
        track(ROOT / source)
    return ids, drafts, main, human


def icc_components(y):
    """One-way random-effects single-measure ICC(1), article axis -2."""
    means = np.mean(y, axis=-1)
    ms_between = K * np.var(means, axis=-1, ddof=1)
    ms_within = np.mean(np.var(y, axis=-1, ddof=1), axis=-1)
    denominator = ms_between + (K - 1) * ms_within
    with np.errstate(invalid="ignore", divide="ignore"):
        icc = (ms_between - ms_within) / denominator
    return icc, ms_between, ms_within


def ratio_or_nan(numerator, denominator):
    """A zero reference gap/spread has no defined finite ratio."""
    numerator, denominator = np.broadcast_arrays(numerator, denominator)
    return np.divide(numerator, denominator, out=np.full(numerator.shape, np.nan), where=denominator != 0)


def make_statistic(drafts, main, human):
    """One resampled index vector selects every matched article observation.

    SciPy supplies an index array shaped (..., n_articles); the output has a
    leading statistic axis and any bootstrap-batch axes after it. Thus no draft,
    judge, or model is resampled independently of its article.
    """
    names = []
    for model in MODELS:
        for metric in METRICS:
            fields = ["within_sd", "between_sd", "icc", "main_mean", "draft_mean",
                      "main_minus_drafts", "between_model_sd", "within_to_models"]
            if metric in DISTANCE:
                fields += ["human_mean", "main_minus_human", "within_to_human_gap"]
            for draft_no in (1, 2, 3):
                fields += ["replicate_%d_mean" % draft_no, "replicate_%d_difference" % draft_no]
            names += [(model, metric, field) for field in fields]

    def statistic(indices, axis=-1):
        indices = np.moveaxis(np.asarray(indices, dtype=int), axis, -1)
        out = []
        for mi, model in enumerate(MODELS):
            for ci, metric in enumerate(METRICS):
                y = drafts[mi, indices, :, ci]
                main_y = main[indices, mi, ci]
                human_y = human[indices, ci]
                article_means = y.mean(axis=-1)
                within = np.sqrt(np.var(y, axis=-1, ddof=1).mean(axis=-1))
                between = np.std(article_means, axis=-1, ddof=1)
                icc, _, _ = icc_components(y)
                model_sd = np.std(main[indices, :, ci].mean(axis=-2), axis=-1, ddof=1)
                ratio = ratio_or_nan(within, model_sd)
                out += [within, between, icc, main_y.mean(axis=-1), article_means.mean(axis=-1),
                        (main_y - article_means).mean(axis=-1), model_sd, ratio]
                if metric in DISTANCE:
                    gap = (main_y - human_y).mean(axis=-1)
                    human_ratio = ratio_or_nan(within, np.abs(gap))
                    out += [human_y.mean(axis=-1), gap, human_ratio]
                comparator = human_y if metric in DISTANCE else main_y
                for d in range(K):
                    rep = y[..., d]
                    out += [rep.mean(axis=-1), (rep - comparator).mean(axis=-1)]
        return np.stack(out, axis=0)

    return names, statistic


def t_interval(differences):
    differences = np.asarray(differences, dtype=float)
    n = len(differences)
    center = float(differences.mean())
    margin = float(t.ppf((1 + CONFIDENCE) / 2, n - 1) * differences.std(ddof=1) / np.sqrt(n))
    return center - margin, center + margin


def direction(value):
    return "above" if value > 0 else "below" if value < 0 else "equal"


def calculate(ids, drafts, main, human):
    names, statistic = make_statistic(drafts, main, human)
    indices = np.arange(len(ids))
    values = statistic(indices)
    optional = {"icc", "within_to_models", "within_to_human_gap"}
    require(all(np.isfinite(value) or name[2] in optional for name, value in zip(names, values)),
            "Unexpected nonfinite observed statistic")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        boot = bootstrap((indices,), statistic, paired=True, vectorized=True,
                         axis=-1, n_resamples=N_BOOT, batch=500, method="BCa",
                         confidence_level=CONFIDENCE, random_state=np.random.default_rng(SEED))
    low, high = np.asarray(boot.confidence_interval.low), np.asarray(boot.confidence_interval.high)
    require(values.shape == low.shape == high.shape == (len(names),), "Bootstrap statistic shape mismatch")
    jackknife = statistic(np.stack([np.delete(indices, i) for i in indices]))
    stats = {}
    unavailable = []
    for pos, name in enumerate(names):
        ok = bool(np.isfinite(low[pos]) and np.isfinite(high[pos]))
        status = "undefined_estimand" if not np.isfinite(values[pos]) else "ok" if ok else "undefined_bca"
        stats[name] = (float(values[pos]), float(low[pos]), float(high[pos]), status)
        if not ok:
            unavailable.append({"model_key": name[0], "metric": name[1], "estimand": name[2],
                                "nonfinite_resamples": int((~np.isfinite(boot.bootstrap_distribution[pos])).sum()),
                                "nan_resamples": int(np.isnan(boot.bootstrap_distribution[pos]).sum()),
                                "infinite_resamples": int(np.isinf(boot.bootstrap_distribution[pos]).sum()),
                                "nonfinite_jackknife_replicates": int((~np.isfinite(jackknife[pos])).sum())})
    within, main_vs, replicates, ratios, iccs, table = [], [], [], [], [], []
    for mi, model in enumerate(MODELS):
        for ci, metric in enumerate(METRICS):
            key = {"model_key": model, "metric": metric, "n_articles": len(ids), "drafts_per_article": K}
            def fields(estimand, name=None):
                v, lo, hi, status = stats[(model, metric, estimand)]
                prefix = name or estimand
                return {prefix: v, prefix + "_bca_low": lo, prefix + "_bca_high": hi,
                        prefix + "_bca_status": status}
            y = drafts[mi, :, :, ci]
            main_y, human_y = main[:, mi, ci], human[:, ci]
            means = y.mean(axis=1)
            sds = y.std(axis=1, ddof=1)
            within.append(dict(key, row_type="summary", article_id="", **fields("within_sd"),
                               **fields("between_sd"), **fields("draft_mean")))
            for ai, aid in enumerate(ids):
                within.append(dict(key, row_type="article", article_id=aid,
                                   article_draft_mean=means[ai], article_sample_sd=sds[ai],
                                   draft_1=y[ai, 0], draft_2=y[ai, 1], draft_3=y[ai, 2]))
            lo, hi = t_interval(main_y - means)
            covered = (main_y >= y.min(axis=1)) & (main_y <= y.max(axis=1))
            bca = stats[(model, metric, "main_minus_drafts")]
            main_vs.append(dict(key, n_main_in_range=int(covered.sum()), proportion_main_in_range=covered.mean(),
                                article_ids_in_range=json.dumps([a for a, keep in zip(ids, covered) if keep]),
                                **fields("main_mean"), **fields("draft_mean"), **fields("main_minus_drafts"),
                                paired_t_low=lo, paired_t_high=hi, paired_t_df=len(ids)-1,
                                bca_excludes_zero=bool(bca[1] > 0 or bca[2] < 0) if bca[3] == "ok" else ""))
            icc, ms_between, ms_within = icc_components(y)
            iccs.append(dict(key, ms_between=float(ms_between), ms_within=float(ms_within), **fields("icc")))
            ratio = dict(key, **fields("within_sd"), **fields("between_model_sd"), **fields("within_to_models"))
            if metric in DISTANCE:
                gap_lo, gap_hi = t_interval(main_y - human_y)
                ratio.update(fields("human_mean"))
                ratio.update(fields("main_minus_human"))
                ratio.update(human_model_gap_abs=abs((main_y - human_y).mean()),
                             main_minus_human_paired_t_low=gap_lo, main_minus_human_paired_t_high=gap_hi)
                ratio.update(fields("within_to_human_gap"))
            ratios.append(ratio)
            for d in range(K):
                comparator = human_y if metric in DISTANCE else main_y
                delta = y[:, d] - comparator
                rep_lo, rep_hi = t_interval(delta)
                mean_lo, mean_hi = t_interval(y[:, d])
                rep = dict(key, draft_no=d + 1, comparison="human" if metric in DISTANCE else "main_study_model",
                           comparison_mean=comparator.mean(), **fields("replicate_%d_mean" % (d + 1), "replicate_mean"),
                           **fields("replicate_%d_difference" % (d + 1), "replicate_minus_comparison"),
                           paired_t_low=rep_lo, paired_t_high=rep_hi, paired_t_df=len(ids)-1,
                           mean_t_low=mean_lo, mean_t_high=mean_hi)
                if metric in DISTANCE:
                    original_direction = direction((main_y - human_y).mean())
                    rep_direction = direction(delta.mean())
                    rep.update(main_minus_human=(main_y - human_y).mean(), main_direction=original_direction,
                               replicate_direction=rep_direction, direction_matches_main=original_direction == rep_direction)
                replicates.append(rep)
    wb, mv, rp, rt, ic = map(pd.DataFrame, (within, main_vs, replicates, ratios, iccs))
    for metric in METRICS:
        r = {"metric": metric}
        for model in MODELS:
            r[model + "_within_sd"] = stats[(model, metric, "within_sd")][0]
            r[model + "_ratio"] = stats[(model, metric, "within_to_models")][0]
            count = int(mv[(mv.model_key == model) & (mv.metric == metric)].iloc[0].n_main_in_range)
            r[model + "_main_in_range"] = "%d/18" % count
        r["between_model_sd"] = stats[(MODELS[0], metric, "between_model_sd")][0]
        table.append(r)
    tables = {"within_between.csv": wb, "main_vs_drafts.csv": mv, "replicate_means.csv": rp,
              "ratios.csv": rt, "icc.csv": ic, "table_data.csv": pd.DataFrame(table)[
                  ["metric", "qwen3max_within_sd", "gpt54_within_sd", "between_model_sd", "qwen3max_ratio",
                   "gpt54_ratio", "qwen3max_main_in_range", "gpt54_main_in_range"]]}
    nonfinite_counts = (~np.isfinite(boot.bootstrap_distribution)).sum(axis=-1)
    nonfinite = [{"model_key": name[0], "metric": name[1], "estimand": name[2], "nonfinite_resamples": int(count)}
                 for name, count in zip(names, nonfinite_counts) if count]
    diagnostics = {"statistic_count": len(names), "bootstrap_distribution_shape": list(boot.bootstrap_distribution.shape),
                   "warnings": sorted({str(w.message) for w in caught}), "unavailable_bca_intervals": unavailable,
                   "nonfinite_bootstrap_draws_total": int(nonfinite_counts.sum()),
                   "estimands_with_nonfinite_bootstrap_draws": nonfinite}
    return tables, diagnostics


def markdown(frame):
    def fmt(value):
        if pd.isna(value):
            return "NA"
        if isinstance(value, (float, np.floating)):
            return format(value, ".6f")
        return str(value).replace("|", "\\|")
    return "\n".join(["| " + " | ".join(map(str, frame.columns)) + " |",
                       "| " + " | ".join(["---"] * len(frame.columns)) + " |"] +
                     ["| " + " | ".join(fmt(v) for v in row) + " |" for row in frame.itertuples(index=False, name=None)])


def summary(tables, diagnostics):
    mv, rp, rt, ic = (tables[n] for n in ("main_vs_drafts.csv", "replicate_means.csv", "ratios.csv", "icc.csv"))
    wb = tables["within_between.csv"]
    wb = wb[wb.row_type == "summary"]
    text = ["# 生成稳定性：阶段 3 分析", "",
            "18篇冻结文章 × 2个模型 × 3稿 = 108稿；每稿11个共识指标。Qwen=qwen3max，GPT=gpt54；SO=Skeleton-Only。", "",
            "## 方法", "",
            "文章内SD：每篇三稿样本SD（ddof=1）；合并值为18篇样本方差均值的平方根。文章间SD：18个三稿均值的样本SD（ddof=1）。"
            "ICC(1)为单因素随机效应单次测量ICC，k=3：MSB=3×文章均值样本方差，MSW=文章内样本方差均值，ICC=(MSB−MSW)/(MSB+2MSW)，负值不截断。", "",
            "模型间SD为同18篇上六个主实验SO模型均值的样本SD（ddof=1；Qwen3-Max、GPT-5.4、Gemini 3.1 Pro、DeepSeek V3.2、Sonnet 4.6、Opus 4.7）。"
            "比值分子为合并文章内SD；距离第二比值的分母为同18篇主实验该模型均值与人类均值差的绝对值。距离保留原始1–5量表。", "",
            "所有区间均为95%。SciPy 1.13.1 scipy.stats.bootstrap(method='BCa', paired=True)，10,000次，seed=20260902，NumPy default_rng。"
            "每次共同重抽18个文章索引，保留同文章的三稿、主实验六模型及人类配对；所有统计量使用同一组重抽样。"
            "均值差另附配对t区间：均值差±t(0.975,17)×差值样本SD/√18；非线性SD、ICC和比值不套用配对t公式。"
            "区间为逐项区间，未进行多重性校正；范围判定包含两端且不额外四舍五入。", "",
            "主实验指标读取已保存共识结果，不重新评分或重算主实验文章；其中情绪熵保留原文件六位小数，其他指标保留已保存精度。"
            "本实验指标使用阶段2输出完整精度。所有运算使用float64；下表显示六位小数，CSV保留完整精度。", "",
            "## Table F8 数据", "", markdown(tables["table_data.csv"]), "",
            "## 文章内、文章间离散及ICC", "",
            markdown(wb[["model_key", "metric", "within_sd", "between_sd"]].merge(
                ic[["model_key", "metric", "icc", "icc_bca_low", "icc_bca_high"]], on=["model_key", "metric"])), "",
            "## 主实验稿减三稿均值", "",
            markdown(mv[["model_key", "metric", "n_main_in_range", "main_minus_drafts", "main_minus_drafts_bca_low",
                         "main_minus_drafts_bca_high", "paired_t_low", "paired_t_high"]]), "",
            "### BCa区间不含0", ""]
    significant = mv[mv.bca_excludes_zero == True]
    text += [markdown(significant[["model_key", "metric", "main_minus_drafts", "main_minus_drafts_bca_low",
                                   "main_minus_drafts_bca_high"]]) if len(significant) else "0项。", "",
             "## 距离：文章内SD / 主实验人类–模型差距", "",
             markdown(rt[rt.metric.isin(DISTANCE)][["model_key", "metric", "within_sd", "human_mean", "main_minus_human",
                                                   "human_model_gap_abs", "within_to_human_gap", "within_to_human_gap_bca_low",
                                                   "within_to_human_gap_bca_high"]]), "",
             "## 三套重复研究：情绪动态", "",
             "差值为每套稿件均值减主实验该模型均值；不与人类比较。", "",
             markdown(rp[rp.metric.isin(EMOTION)][["model_key", "metric", "draft_no", "replicate_mean", "comparison_mean",
                                                    "replicate_minus_comparison", "replicate_minus_comparison_bca_low",
                                                    "replicate_minus_comparison_bca_high", "paired_t_low", "paired_t_high"]]), "",
             "## 三套重复研究：读者距离", "",
             "above/below/equal分别表示高于/低于/等于同18篇人类均值；方向比较依据未舍入的均值。", "",
             markdown(rp[rp.metric.isin(DISTANCE)][["model_key", "metric", "draft_no", "replicate_mean", "comparison_mean",
                                                     "main_minus_human", "replicate_minus_comparison", "main_direction",
                                                     "replicate_direction", "direction_matches_main"]]), "",
             "## 数量与区间检查", "",
             "within_between.csv：22个汇总行和396个文章行；main_vs_drafts.csv、ratios.csv、icc.csv各22行；"
             "replicate_means.csv为66行；table_data.csv为11行。", "",
             "BCa统计量%d个，每项10,000次；不可用BCa区间%d项；非有限bootstrap统计量%d个；bootstrap警告%d类。" %
             (diagnostics["statistic_count"], len(diagnostics["unavailable_bca_intervals"]),
              diagnostics["nonfinite_bootstrap_draws_total"], len(diagnostics["warnings"])), ""]
    if diagnostics["unavailable_bca_intervals"]:
        text += [markdown(pd.DataFrame(diagnostics["unavailable_bca_intervals"])), "",
                 "零分母的比值定义为NaN，不设为无穷大。"
                 f"本次共有{len(diagnostics['unavailable_bca_intervals'])}项BCa区间不可用；"
                 "各项非有限重抽样次数与删一文章jackknife次数见上表。"
                 "不推断超出诊断记录的具体原因。"
                 "不删除这些重抽样、不使用nanpercentile或其他区间替代，结果保留为NA；配对均值差区间独立报告。", ""]
    if diagnostics["warnings"]:
        text += ["Bootstrap警告：" + json.dumps(diagnostics["warnings"], ensure_ascii=False), ""]
    return "\n".join(text)


def main():
    require(platform.python_version() == "3.9.6" and scipy.__version__ == "1.13.1",
            "Use Python 3.9.6 and SciPy 1.13.1")
    track(__file__)
    ids, drafts, main_values, human = load_inputs()
    tables, diagnostics = calculate(ids, drafts, main_values, human)
    artifacts = {name: frame.to_csv(index=False, lineterminator="\n").encode("utf-8") for name, frame in tables.items()}
    artifacts["summary.md"] = summary(tables, diagnostics).encode("utf-8")
    provenance = {
        "experiment": "generation_stability", "phase": 3, "condition": "skeleton_only",
        "article_ids_in_resampling_order": ids, "models": list(MODELS), "six_main_models": list(SIX_MODELS),
        "metrics": list(METRICS), "input_hashes": dict(sorted(INPUTS.items())),
        "source_name_mapping": SOURCE_MAP,
        "methods": {
            "n_articles": 18, "drafts_per_article": K, "sample_sd_ddof": 1,
            "within_sd": "sqrt(mean over articles of var(three drafts, ddof=1)))",
            "between_sd": "std over articles of mean(three drafts), ddof=1",
            "icc": "ICC(1,1) = (MSB-MSW)/(MSB+(k-1)*MSW); MSB=k*sample_var(article means); MSW=mean(article sample variances); negative values retained",
            "range_coverage": "main_value >= minimum(drafts) and main_value <= maximum(drafts); inclusive, no tolerance or rounding",
            "main_difference": "mean across 18 articles of main-study model value minus mean of three drafts",
            "between_model_sd": "sample SD (ddof=1) of the six main-study SO model means over the same 18 articles",
            "ratio": "pooled within-article SD / between-model SD; resample paired articles, recomputing both numerator and denominator",
            "distance_human_ratio": "pooled within-article SD / abs(mean(main-study model - human)); paired article resampling",
            "replicate_emotion": "draft-set mean minus paired main-study model mean; no human comparison",
            "replicate_distance": "direction of draft-set mean relative to paired human mean vs direction of main-study model mean relative to human",
            "bootstrap": {"implementation": "scipy.stats.bootstrap", "method": "BCa", "confidence_level": CONFIDENCE,
                          "n_resamples": N_BOOT, "seed": SEED, "rng": "numpy.random.default_rng", "batch": 500,
                          "paired": True, "vectorized": True, "resampling_unit": "article index",
                          "pairing": "one shared index resample retains every draft, model and human observation for each article",
                          "multiple_comparison_adjustment": "none; pointwise intervals",
                          "undefined_intervals": "retain NA and report; no fallback; zero ratio denominators or zero ICC denominator yield undefined estimands"},
            "t_intervals": "95% paired mean-difference t intervals, df=17; mean +/- t(.975,17)*sample_sd(differences)/sqrt(18); separate ordinary t intervals for replicate means; no t interval for nonlinear SD/ICC/ratio",
            "main_metric_precision": "saved canonical consensus metrics, including six-decimal main entropy; no recomputation",
            "distance_aggregation": "existing main combined_dimensions already uses median of three runs per question and reversed items Q2/Q4/Q7/Q11; average each dimension equally over three judges",
        },
        "environment": {"python": platform.python_version(), "python_implementation": platform.python_implementation(),
                        "numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__,
                        "platform": platform.platform(), "machine": platform.machine()},
        "diagnostics": diagnostics,
        "output_hashes": {name: {"sha256": sha(data), "bytes": len(data),
                                **({"rows": len(tables[name])} if name in tables else {})}
                          for name, data in sorted(artifacts.items())},
    }
    artifacts["_provenance.json"] = (json.dumps(provenance, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    for relative, expected in INPUTS.items():
        require(sha((ROOT / relative).read_bytes()) == expected["sha256"], "Input changed before publication: " + relative)
    if OUTPUT.exists():
        require({p.name for p in OUTPUT.iterdir()} <= set(artifacts), "Unexpected pre-existing analysis artifact")
    for name, content in artifacts.items():
        path = OUTPUT / name
        require(not path.exists() or path.read_bytes() == content, "Existing analysis artifact differs: " + name)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for name, content in artifacts.items():
        path = OUTPUT / name
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(content)
    print("Published/verified 8 phase-3 artifacts; 108 drafts, 18 paired articles, 11 metrics, 10,000 BCa resamples; no API calls.")
    print("BCa unavailable intervals: %d; warning types: %d" %
          (len(diagnostics["unavailable_bca_intervals"]), len(diagnostics["warnings"])))


if __name__ == "__main__":
    main()
