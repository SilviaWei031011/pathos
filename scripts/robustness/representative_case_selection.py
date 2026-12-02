#!/usr/bin/env python3
"""Select a representative arousal-arc case by rule, without API calls.

Purpose: the main-text case (DAA_007) was chosen because it shows the human and
LLM arousal shapes most clearly. This script selects a second case that is
typical of the corpus, by a fixed rule, for the appendix.

Read-only inputs (paths relative to the repository root):
  results/emotion_dynamics/llm_judge/consensus_vad_K8.csv: three-rater consensus
    arousal per segment (K = 8) for the 90 human articles and the 1,080
    generated articles;
  results/emotion_dynamics/llm_judge/consensus_ekman7_K8.csv: three-rater
    consensus scores of the seven categories per segment (dominant category =
    argmax);
  data/human_articles/sources.csv: final_id, topic, outlet, publication_date
    (ISO 8601 or RFC 822 strings; both are parsed to YYYY-MM-DD).

Rule. For each reference article i, h_i is the human article's arousal over the
eight segments and l_i is the mean of the six LLMs' Skeleton-Only arousal over
the same eight segments. H and L are the means of h_i and l_i over all 90
reference articles (the corpus-average arcs of Figure 3a). dh_i and dl_i are the
root-mean-square deviations of h_i from H and of l_i from L. Each is divided by
its mean over the 90 articles, so that the human and the LLM arc weigh equally,
and the two are combined as D_i = sqrt((dh_i / mean dh)^2 + (dl_i / mean dl)^2).
Eligible articles are those published on or after 2025-01-01 (83; the seven
excluded identifiers are asserted against the list in Table A1 of the paper).
The selected case is the eligible article with the smallest D_i. Two variants
are reported for comparison only: the unscaled RMS over the 16 points, and the
sum of the ranks of dh_i and dl_i among eligible articles.

The model shown beside the human article in the segment table is the LLM whose
Skeleton-Only arc on the selected article has the smallest RMS deviation from
the six-model mean arc l_i on that article.

Outputs in results/robustness/representative_case/ (or --output-dir):
  candidates.csv: all 90 reference articles with dh, dl, D, the two variants,
    eligibility and rank;
  selected_case_segments.csv: per-segment arousal of the human article and of
    each LLM (Skeleton-Only), the six-model mean, and dominant categories;
  selected_case_arousal.png / .pdf: draft figure in the form of Figure 3(c);
  summary.md, _provenance.json.

Run: python3 -B scripts/robustness/representative_case_selection.py
"""

import argparse
import hashlib
import json
import platform
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
VAD = "results/emotion_dynamics/llm_judge/consensus_vad_K8.csv"
EKMAN = "results/emotion_dynamics/llm_judge/consensus_ekman7_K8.csv"
SOURCES = "data/human_articles/sources.csv"
OUT = "results/robustness/representative_case"

MODELS = ["gpt54", "opus47", "sonnet46", "gemini31", "deepseek", "qwen3max"]
LABEL = {"gpt54": "GPT-5.4", "opus47": "Opus 4.7", "sonnet46": "Sonnet 4.6",
         "gemini31": "Gemini 3.1 Pro", "deepseek": "DeepSeek-V3.2",
         "qwen3max": "Qwen3-Max", "human": "Human"}
# One fixed colour per model (validated categorical order); human is black.
COLOR = {"gpt54": "#257de0", "opus47": "#f47230", "sonnet46": "#00b894",
         "gemini31": "#f2a600", "deepseek": "#ee7fac", "qwen3max": "#008a17"}
CATS = ["anger", "disgust", "fear", "joy", "sadness", "surprise", "neutral"]
K = 8
CUTOFF = "2025-01-01"
EXPECTED_ELIGIBLE = 83
# The seven reference articles published before 2025 (paper, Table A1).
PRE_2025 = {"CLJ_010", "DAA_007", "DAA_008", "DAA_010", "EBF_010", "ENV_010", "SOC_008"}


def iso_date(value):
    """Return YYYY-MM-DD from an ISO 8601 or an RFC 822 date string."""
    value = str(value).strip()
    if re.match(r"\d{4}-\d{2}-\d{2}", value):
        return value[:10]
    return parsedate_to_datetime(value).strftime("%Y-%m-%d")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def arcs(vad, source, condition=None):
    d = vad[vad["source"] == source]
    if condition is not None:
        d = d[d["condition"] == condition]
    p = d.pivot(index="original_article_id", columns="segment_idx", values="arousal")
    assert p.shape[1] == K and not p.isna().any().any(), (source, p.shape)
    return p.sort_index()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-dir", default=OUT)
    args = ap.parse_args()
    out = ROOT / args.output_dir
    out.mkdir(parents=True, exist_ok=True)

    vad = pd.read_csv(ROOT / VAD)
    ek = pd.read_csv(ROOT / EKMAN)
    src = pd.read_csv(ROOT / SOURCES)
    src["pub_date"] = src["publication_date"].map(iso_date)
    src = src.set_index("final_id").sort_index()
    assert len(src) == 90
    assert set(src.index[src["pub_date"] < CUTOFF]) == PRE_2025

    human = arcs(vad, "human")
    llm = {m: arcs(vad, m, "skeleton_only") for m in MODELS}
    ids = human.index.tolist()
    assert len(ids) == 90 and all(llm[m].index.tolist() == ids for m in MODELS)
    assert src.index.tolist() == ids

    h = human.to_numpy()
    stack = np.stack([llm[m].to_numpy() for m in MODELS])  # 6 x 90 x 8
    l = stack.mean(axis=0)
    H, L = h.mean(axis=0), l.mean(axis=0)

    dh = np.sqrt(((h - H) ** 2).mean(axis=1))
    dl = np.sqrt(((l - L) ** 2).mean(axis=1))
    D = np.sqrt((dh / dh.mean()) ** 2 + (dl / dl.mean()) ** 2)
    raw = np.sqrt((((h - H) ** 2).sum(axis=1) + ((l - L) ** 2).sum(axis=1)) / (2 * K))

    cand = pd.DataFrame({
        "final_id": ids,
        "topic_code": src["topic_code"].to_numpy(),
        "outlet": src["outlet"].to_numpy(),
        "pub_date": src["pub_date"].to_numpy(),
        "eligible": (src["pub_date"] >= CUTOFF).to_numpy(),
        "dh_human_rms": dh, "dl_llm_rms": dl, "D_scaled": D, "raw_rms_16pt": raw,
        "human_peak_segment": h.argmax(axis=1) + 1,
        "llm_mean_peak_segment": l.argmax(axis=1) + 1,
        "human_arousal_mean": h.mean(axis=1), "llm_arousal_mean": l.mean(axis=1),
    })
    n_elig = int(cand["eligible"].sum())
    assert n_elig == EXPECTED_ELIGIBLE, n_elig
    e = cand[cand["eligible"]].copy()
    e["rank_D"] = e["D_scaled"].rank(method="min").astype(int)
    e["rank_raw"] = e["raw_rms_16pt"].rank(method="min").astype(int)
    e["rank_sum"] = e["dh_human_rms"].rank(method="min") + e["dl_llm_rms"].rank(method="min")
    e["rank_ranksum"] = e["rank_sum"].rank(method="min").astype(int)
    cand = cand.merge(e[["final_id", "rank_D", "rank_raw", "rank_sum", "rank_ranksum"]],
                      on="final_id", how="left")
    cand = cand.sort_values(["eligible", "D_scaled"], ascending=[False, True])
    cand.to_csv(out / "candidates.csv", index=False)

    sel = e.sort_values(["D_scaled", "final_id"]).iloc[0]
    sid = sel["final_id"]
    i = ids.index(sid)

    dev = np.sqrt(((stack[:, i, :] - l[i]) ** 2).mean(axis=1))
    show = MODELS[int(dev.argmin())]

    def dominant(source, condition):
        d = ek[(ek["source"] == source) & (ek["original_article_id"] == sid)]
        if condition is not None:
            d = d[d["condition"] == condition]
        d = d.sort_values("segment_idx")
        assert len(d) == K
        return [CATS[j] for j in d[CATS].to_numpy().argmax(axis=1)]

    seg = pd.DataFrame({"segment_idx": range(1, K + 1), "human_arousal": h[i],
                        "human_dominant": dominant("human", None)})
    for j, m in enumerate(MODELS):
        seg[f"{m}_arousal"] = stack[j, i]
    seg["llm_mean_arousal"] = l[i]
    seg[f"{show}_dominant"] = dominant(show, "skeleton_only")
    seg["corpus_human_mean"] = H
    seg["corpus_llm_mean"] = L
    seg.to_csv(out / "selected_case_segments.csv", index=False)

    # Draft figure in the form of Figure 3(c): one article, eight segments.
    # The human arc and the six-model mean carry the contrast; the six models
    # are drawn thin behind them, one fixed colour each.
    x = np.arange(1, K + 1)
    fig, ax = plt.subplots(figsize=(6.6, 3.6))
    for j, m in enumerate(MODELS):
        ax.plot(x, stack[j, i], color=COLOR[m], lw=1.3, marker="o", ms=3,
                label=LABEL[m], zorder=2)
    ax.plot(x, l[i], color="#666666", lw=2.5, ls=(0, (4, 2)), label="Six-model mean", zorder=3)
    ax.plot(x, h[i], color="#191919", lw=3, marker="s", ms=5, label="Human", zorder=4)
    lo = min(h[i].min(), stack[:, i, :].min())
    hi = max(h[i].max(), stack[:, i, :].max())
    ax.set_ylim(np.floor(lo * 10) / 10 - 0.02, np.ceil(hi * 10) / 10 + 0.02)
    ax.set_xlim(0.7, K + 0.3)
    ax.set_xticks(x)
    ax.set_xlabel("Segment (K = 8)")
    ax.set_ylabel("Consensus arousal")
    ax.set_title(f"{sid} (one reference article, Skeleton-Only)", fontsize=10, loc="left")
    ax.grid(axis="y", color="#e6e6e6", lw=0.8)
    ax.set_axisbelow(True)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
    handles, labels = ax.get_legend_handles_labels()
    order = [labels.index("Human"), labels.index("Six-model mean")] + list(range(len(MODELS)))
    ax.legend([handles[k] for k in order], [labels[k] for k in order], frameon=False,
              fontsize=8, loc="center left", bbox_to_anchor=(1.01, 0.5))
    fig.tight_layout()
    fig.savefig(out / "selected_case_arousal.png", dpi=200)
    fig.savefig(out / "selected_case_arousal.pdf")
    plt.close(fig)

    top = e.sort_values("D_scaled").head(5)
    lines = [
        "# Representative arousal-arc case",
        "",
        f"Selected article: **{sid}** ({sel['topic_code']}, {sel['outlet']}, {sel['pub_date']}).",
        f"Eligible articles (published on or after {CUTOFF}): {n_elig} of 90.",
        f"D = {sel['D_scaled']:.4f} (rank 1 of {n_elig}); rank under the unscaled 16-point RMS: "
        f"{int(sel['rank_raw'])}; rank under the rank-sum variant: {int(sel['rank_ranksum'])}.",
        f"Human arousal peak: segment {int(sel['human_peak_segment'])}; six-model mean peak: "
        f"segment {int(sel['llm_mean_peak_segment'])}.",
        f"Per-model peak segments (Skeleton-Only): "
        + ", ".join(f"{LABEL[m]} {int(stack[j, i].argmax()) + 1}" for j, m in enumerate(MODELS)) + ".",
        f"Model shown in the segment table (closest to the six-model mean on this article): {LABEL[show]}.",
        "",
        "Peak order over all 90 reference articles (six-model mean arc against the human arc): "
        f"LLM earlier in {int((cand['llm_mean_peak_segment'] < cand['human_peak_segment']).sum())}, "
        f"same segment in {int((cand['llm_mean_peak_segment'] == cand['human_peak_segment']).sum())}, "
        f"LLM later in {int((cand['llm_mean_peak_segment'] > cand['human_peak_segment']).sum())}.",
        f"Peak in segment 1: six-model mean arc in {int((cand['llm_mean_peak_segment'] == 1).sum())} "
        f"of 90 articles, human arc in {int((cand['human_peak_segment'] == 1).sum())} of 90.",
        "",
        "Corpus-average arcs (90 reference articles):",
        "human " + ", ".join(f"{v:.3f}" for v in H) + ";",
        "LLM (six-model mean, Skeleton-Only) " + ", ".join(f"{v:.3f}" for v in L) + ".",
        "",
        "Five closest eligible articles:",
        "",
        "| rank | final_id | topic | outlet | date | D | dh | dl | human peak | LLM peak |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for _, r in top.iterrows():
        lines.append(f"| {int(r['rank_D'])} | {r['final_id']} | {r['topic_code']} | {r['outlet']} | "
                     f"{r['pub_date']} | {r['D_scaled']:.4f} | {r['dh_human_rms']:.4f} | "
                     f"{r['dl_llm_rms']:.4f} | {int(r['human_peak_segment'])} | "
                     f"{int(r['llm_mean_peak_segment'])} |")
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    prov = {
        "script": "scripts/robustness/representative_case_selection.py",
        "script_sha256": sha256(Path(__file__)),
        "inputs": {p: sha256(ROOT / p) for p in (VAD, EKMAN, SOURCES)},
        "run_utc": datetime.now(timezone.utc).isoformat(),
        "python": platform.python_version(),
        "numpy": np.__version__, "pandas": pd.__version__,
        "matplotlib": matplotlib.__version__,
        "cutoff": CUTOFF, "eligible": n_elig, "selected": sid, "shown_model": show,
    }
    (out / "_provenance.json").write_text(json.dumps(prov, indent=2) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
