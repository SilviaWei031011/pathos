#!/usr/bin/env python3
"""Table F4 csv/md/tex: self-bias target ranks under the three raters.

Recomputes nothing. Ranks are read from source_rankings_so_sip.csv and the
Spearman correlations from rank_correlations_so_sip.csv, both produced by
scripts/robustness/judge_ranking.py, so the table cannot drift from the CSVs.
build_triplet(condition, root) returns the three rendered strings without
writing files. The CLI writes them alongside the requested output path.

    python3 scripts/robustness/make_table_f4.py --condition so \
        --out OUTPUT_PATH
"""
import argparse
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SOURCE_PATHS = (
    "results/robustness/judge_ranking/source_rankings_so_sip.csv",
    "results/robustness/judge_ranking/rank_correlations_so_sip.csv",
)
RANKS = ROOT / SOURCE_PATHS[0]
CORRS = ROOT / SOURCE_PATHS[1]

RATERS = ["gpt54", "sonnet46", "deepseek_v4_pro"]
METRICS = [("total_mean", "Article mean"), ("D1_positioning", "D1 positioning"),
           ("D2_abstraction", "D2 abstraction"), ("D3_temporal", "D3 temporal"),
           ("D4_framing", "D4 framing")]
TARGETS = ["gpt54", "sonnet46", "opus47", "deepseekchat"]
HEAD = {"gpt54": "GPT-5.4", "sonnet46": "Sonnet 4.6",
        "opus47": r"Opus 4.7$^\dagger$", "deepseekchat": r"DeepSeek-V3.2$^\dagger$"}
CSV_COLUMNS = ["Metric", "GPT-5.4", "Sonnet 4.6", "Opus 4.7†",
               "DeepSeek-V3.2†", "Pairwise Spearman ρ"]
NOTE = ("Ranks are over all seven sources by mean score, 1 = farthest from human; "
        "† marks a target that shares a family with one rater but is a different model. "
        "The last column gives the range of the three pairwise Spearman correlations "
        "between the raters' full source orderings.")


def build_triplet(condition="so", root=None):
    """Read existing rank/correlation CSVs and return csv/md/tex strings.

    root is explicit so make_tables can render into an isolated mirror.
    No output directory, artifact, or provenance record is created here.
    """
    condition = condition.lower()
    if condition not in ("so", "sip"):
        raise ValueError("condition must be 'so' or 'sip'")
    root = ROOT if root is None else Path(root)
    rank_path, corr_path = [root / path for path in SOURCE_PATHS]
    cond = condition.upper()
    ranks = pd.read_csv(rank_path, comment="#", float_precision="round_trip")
    ranks = ranks[(ranks["condition"] == cond) & (ranks["definition"] == "model")
                  & (ranks["universe"] == "with_human")]
    corrs = pd.read_csv(corr_path, comment="#", float_precision="round_trip")
    corrs = corrs[(corrs["condition"] == cond) & (corrs["universe"] == "with_human")]

    lines = [r"\begin{table*}[tp]", r"\centering", r"\footnotesize",
             r"\setlength{\tabcolsep}{5pt}", r"\begin{tabular}{lccccc}", r"\toprule",
             r"& \multicolumn{4}{c}{Rank under GPT-5.4 / Sonnet 4.6 / DeepSeek V4 Pro} & Pairwise \\",
             r"\cmidrule(lr){2-5}",
             "Metric & " + " & ".join(HEAD[t] for t in TARGETS) + r" & Spearman $\rho$ \\",
             r"\midrule"]
    rows = []
    cond_name = "Skeleton-Only" if condition == "so" else "Skeleton-plus-SIP"
    caption = "Rank of each self-bias target under the three raters, " + cond_name + "."
    md = ["**tab:judgerank.** " + caption, "",
          "Rank under GPT-5.4 / Sonnet 4.6 / DeepSeek V4 Pro", "",
          "| " + " | ".join(CSV_COLUMNS) + " |", "|" + "|".join(["---"] * len(CSV_COLUMNS)) + "|"]
    for metric, label in METRICS:
        block = ranks[ranks["metric"] == metric]
        lut = {(j, s): v for j, s, v in
               zip(block["judge"], block["source"], block["source_rank"])}
        missing = [(r, t) for r in RATERS for t in TARGETS if (r, t) not in lut]
        if missing:
            raise ValueError(f"{metric}: missing rows in {rank_path.name}: {missing}")
        cells = [" / ".join(f"{lut[(r, t)]:g}" for r in RATERS) for t in TARGETS]
        rho = corrs[corrs["metric"] == metric]["spearman_rho"]
        if len(rho) != 3:
            raise ValueError(f"{metric}: expected 3 rater pairs in {corr_path.name}, "
                             f"found {len(rho)}")
        interval = f"{rho.min():.2f}–{rho.max():.2f}"
        rows.append([label] + cells + [interval])
        md_label = f"**{label}**" if metric == "total_mean" else label
        md.append("| " + " | ".join([md_label] + cells + [interval]) + " |")
        name = rf"\textbf{{{label}}}" if metric == "total_mean" else label
        lines.append(f"{name} & " + " & ".join(cells) +
                     f" & {rho.min():.2f}--{rho.max():.2f} " + r"\\")
    md += ["", "*Note.* " + NOTE]
    lines += [r"\bottomrule", r"\end{tabular}",
              r"\caption{Rank of each self-bias target under the three raters, "
              + cond_name + r". Ranks are over all seven sources by mean score, "
              r"1 = farthest from human; $^\dagger$ marks a target that shares a family "
              r"with one rater but is a different model. The last column gives the range "
              r"of the three pairwise Spearman correlations between the raters' full "
              r"source orderings.}",
              r"\label{tab:judgerank}", r"\end{table*}"]
    return {
        "csv": pd.DataFrame(rows, columns=CSV_COLUMNS).to_csv(index=False),
        "md": "\n".join(md) + "\n",
        "tex": "\n".join(lines) + "\n",
    }


def main(condition, out):
    artifacts = build_triplet(condition)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    stem = out.with_suffix("") if out.suffix in (".csv", ".md", ".tex") else out
    for extension, text in artifacts.items():
        target = stem.with_suffix("." + extension)
        target.write_text(text, encoding="utf-8")
        print(f"wrote {target}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--condition", choices=["so", "sip"], default="so")
    p.add_argument("--out", required=True)
    a = p.parse_args()
    main(a.condition, a.out)
