#!/usr/bin/env python3
"""Where the content of the Event Skeleton and of the SIP sits in the human and
generated articles.

Read-only inputs (paths relative to the repository root):
  data/extractions/event_skeletons/{id}.json and
  data/extractions/shared_information_packages/{id}.json: the two extracted inputs of
    each of the 90 reference articles;
  results/emotion_dynamics/llm_judge/segments/segments_K8.jsonl: the text of the eight
    segments of each of the 1,170 articles;
  results/emotion_dynamics/llm_judge/consensus_vad_K8.csv: consensus arousal per
    segment; the peak segment is the first segment with the highest arousal;
  results/emotion_dynamics/cross_method/article_metrics/K8_{full,human}_corpus/
    emotion_dynamics_article_level_K8.csv: saved arousal peak position, used only to
    verify the peak segment.

Content tokens are lower-cased words of at least three letters outside a fixed
stop-word list, and numbers; a possessive 's is removed. The Skeleton vocabulary of a
reference is the set of content tokens in the ten Skeleton content fields. The SIP
vocabulary is the set of content tokens in the SIP event summary and reporting
materials.

Part A (segment content). For segment 1, for segments 2-8 together and for the
arousal-peak segment of every article, the share of content tokens that occur in the
Skeleton vocabulary, that occur in the SIP vocabulary only, and that occur in neither.

Part B (item location). A Skeleton item is one entry of headline_event, trigger,
key_developments, institutional_responses, human_impact or unresolved. A SIP item is
one entry of timeline, institutional_statements, affected_people, expert_viewpoints,
background_facts or disputes_and_uncertainties, and it counts as SIP-specific when less
than half of its distinct tokens are in the Skeleton vocabulary. Items with fewer than
four distinct content tokens are left out. An item is located in the segment that
contains the largest share of its distinct tokens (the earliest on ties) when that
share is at least 0.6; thresholds 0.5 and 0.7 are reported as well. The script reports
the share of located items in each segment and, for Skeleton items located in both the
human and the generated article, the segment in the generated article by the segment
in the human article. Skeleton-Only articles did not receive the SIP, so the share of
SIP-specific items located in them shows how often an item is matched by content the
writer was not given.

Part C (placement and arousal peak). For each LLM and condition, the per-reference
difference in the arousal peak (LLM minus human; peak position k/8, and whether the
peak is in the last two segments) is regressed on the per-reference difference in the
mean segment of the located Skeleton items (scipy.stats.linregress): Pearson r and the
slope with its p value, and the intercept, which is the peak difference expected when
both articles place the Skeleton items at the same mean segment, with its p value.
Within each source, the Spearman correlation between the peak segment and the mean
segment of the located Skeleton items is reported as well.

Article-level measures are compared between each LLM and the human corpus on
per-reference differences: paired t test, d_z, and a 95% percentile bootstrap interval
of the mean difference from 10,000 resamples of reference articles (seed 20261128; one
shared set of resample indices). A reference without a located item on either side is
left out of the item measures, and the position of SIP-specific items is compared
under Skeleton-Plus-SIP only. Benjamini-Hochberg correction is applied over the six
LLMs within a measure and condition, and over the six slopes of an outcome and
condition in Part C. Both generation conditions are reported.
CSV values retain full floating-point precision; summary values are rounded.

Outputs in results/robustness/skeleton_content_position/ (or --output-dir):
  segment_content.csv, item_location.csv, item_shift.csv, checks.csv,
  placement_and_peak.csv, placement_and_peak_by_source.csv, article_level.csv,
  summary.md, _provenance.json.
Output model keys: gpt54, opus47, sonnet46, gemini31, deepseek, qwen3max.

Run: python3 -B scripts/robustness/skeleton_content_position.py
"""

import argparse
import csv
import hashlib
import json
import platform
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import scipy
from scipy.stats import false_discovery_control, linregress, spearmanr, ttest_rel
from scipy.stats import t as t_distribution


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "results/robustness/skeleton_content_position"
SKELETONS = "data/extractions/event_skeletons"
SIPS = "data/extractions/shared_information_packages"
SEGMENTS = "results/emotion_dynamics/llm_judge/segments/segments_K8.jsonl"
VAD = "results/emotion_dynamics/llm_judge/consensus_vad_K8.csv"
ARC_LLM = "results/emotion_dynamics/cross_method/article_metrics/K8_full_corpus/emotion_dynamics_article_level_K8.csv"
ARC_HUMAN = "results/emotion_dynamics/cross_method/article_metrics/K8_human_corpus/emotion_dynamics_article_level_K8.csv"
INPUT_FILES = (SEGMENTS, VAD, ARC_LLM, ARC_HUMAN)
MODELS = ("gpt54", "opus47", "sonnet46", "gemini31", "deepseek", "qwen3max")
ARC_KEYS = {"gpt54": "gpt54", "opus47": "opus47", "sonnet46": "sonnet46",
            "gemini31pro": "gemini31", "deepseek_v3_2": "deepseek", "qwen3_max": "qwen3max"}
CONDITIONS = ("skeleton_only", "skeleton_plus_sip")
SOURCES = (("human", ""),) + tuple((m, c) for c in CONDITIONS for m in MODELS)
SKELETON_FIELDS = ("headline_event", "date_or_period", "primary_location", "secondary_locations",
                   "core_actors", "trigger", "key_developments", "institutional_responses",
                   "human_impact", "unresolved")
SKELETON_ITEM_FIELDS = ("headline_event", "trigger", "key_developments", "institutional_responses",
                        "human_impact", "unresolved")
SIP_ITEM_KEYS = {"timeline": ("event_description",),
                 "institutional_statements": ("statement_content",),
                 "affected_people": ("how_affected", "any_quotes"),
                 "expert_viewpoints": ("viewpoint_content", "viewpoint"),
                 "background_facts": (),
                 "disputes_and_uncertainties": ("issue", "competing_positions")}
THRESHOLDS = (0.5, 0.6, 0.7)
PRIMARY = 0.6
MIN_ITEM_TOKENS = 4
SIP_SPECIFIC_BELOW = 0.5
PARTS = ("segment_1", "segments_2_to_8", "peak_segment")
SHARES = ("in_skeleton", "in_sip_only", "in_neither")
CONTENT_MEASURES = tuple("%s_%s" % (part, share) for part in ("opening", "rest", "peak") for share in SHARES)
ITEM_MEASURES = tuple("%s_%s" % (layer, name) for layer in ("skeleton", "sip")
                      for name in ("items_located", "items_in_segment_1", "items_in_first_two",
                                   "items_in_last_two", "item_mean_segment"))
MEASURES = CONTENT_MEASURES + ITEM_MEASURES
SIP_POSITION_MEASURES = tuple(m for m in ITEM_MEASURES if m.startswith("sip_") and m != "sip_items_located")
SEED = 20261128
N_RESAMPLES = 10000
ALPHA = 0.05
TOKEN = re.compile(r"\d+(?:[.,]\d+)*|[A-Za-z][A-Za-z'\-]*")
STOPWORDS = frozenset("""
a about after again all also among an and another any are as at be been before being between both but
by can could did do does down during each few for from further had has have he her here his how if in
into is it its just least less many may me might more most much my new no nor not now of off on once
one only or other our out over own per said same say says shall she should so some such than that the
their them then there these they this those to too two under up very was we were what when where which
while who whom whose why will with without would you your mr mrs ms
""".split())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def directory_hash(relative_path):
    """One digest over the names and contents of the JSON files of a directory."""
    digest = hashlib.sha256()
    files = sorted((ROOT / relative_path).glob("*.json"))
    for path in files:
        digest.update((path.name + ":" + sha256(path) + "\n").encode("utf-8"))
    return {"path": relative_path, "files": len(files), "sha256": digest.hexdigest()}


def read_csv(relative_path, required, expected_rows):
    with (ROOT / relative_path).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        require(set(required) <= set(reader.fieldnames or ()), "Missing columns: " + relative_path)
        rows = list(reader)
    require(len(rows) == expected_rows, "Unexpected row count: " + relative_path)
    return rows


def content_tokens(text):
    tokens = []
    for word in TOKEN.findall(text.replace("’", "'")):
        word = word.lower()
        if word.endswith("'s"):
            word = word[:-2]
        word = word.strip("'-")
        if not word or word in STOPWORDS:
            continue
        if word[0].isdigit() or len(word) >= 3:
            tokens.append(word)
    return tokens


def strings(value):
    """All non-empty string leaves of a JSON value, in order."""
    if isinstance(value, str):
        if value.strip() and value.strip() != "None":
            yield value
    elif isinstance(value, list):
        for entry in value:
            yield from strings(entry)
    elif isinstance(value, dict):
        for entry in value.values():
            yield from strings(entry)


def load_extractions():
    """Return per reference: Skeleton vocabulary, SIP vocabulary, Skeleton items, SIP-specific items."""
    out = {}
    skeleton_paths = sorted((ROOT / SKELETONS).glob("*.json"))
    require(len(skeleton_paths) == 90, "Expected 90 Event Skeletons")
    for path in skeleton_paths:
        article = path.stem
        skeleton = json.loads(path.read_text(encoding="utf-8"))
        sip = json.loads((ROOT / SIPS / path.name).read_text(encoding="utf-8"))
        require(skeleton.get("event_id") == article and sip.get("event_id") == article,
                "Extraction id does not match its file name: " + article)
        skeleton_vocabulary = {t for field in SKELETON_FIELDS for s in strings(skeleton.get(field))
                               for t in content_tokens(s)}
        materials = sip.get("reporting_materials") or {}
        require(set(SIP_ITEM_KEYS) <= set(materials), "Missing SIP sections: " + article)
        sip_vocabulary = {t for s in strings([sip.get("event_summary"), materials]) for t in content_tokens(s)}
        skeleton_items = []
        for field in SKELETON_ITEM_FIELDS:
            value = skeleton.get(field)
            for entry in (value if isinstance(value, list) else [value]):
                tokens = frozenset(content_tokens(" ".join(strings(entry))))
                if len(tokens) >= MIN_ITEM_TOKENS:
                    skeleton_items.append(tokens)
        sip_items = []
        for section, keys in SIP_ITEM_KEYS.items():
            for entry in materials[section]:
                text = " ".join(strings(entry if isinstance(entry, str) else [entry.get(k) for k in keys]))
                tokens = frozenset(content_tokens(text))
                if len(tokens) >= MIN_ITEM_TOKENS and \
                        len(tokens & skeleton_vocabulary) / len(tokens) < SIP_SPECIFIC_BELOW:
                    sip_items.append(tokens)
        require(skeleton_vocabulary and sip_vocabulary and skeleton_items, "Empty extraction: " + article)
        out[article] = {"skeleton_vocabulary": skeleton_vocabulary, "sip_vocabulary": sip_vocabulary,
                        "skeleton": skeleton_items, "sip": sip_items}
    return out


def load_articles():
    """Return per (source, condition, article): eight token lists and eight arousal values."""
    tokens, arousal = {}, {}
    with (ROOT / SEGMENTS).open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            require(row["K"] == 8, "Unexpected segmentation in " + SEGMENTS)
            key = (row["source"], "" if row["source"] == "human" else row["condition"],
                   row["original_article_id"])
            tokens.setdefault(key, [None] * 8)[row["segment_idx"] - 1] = content_tokens(row["segment_text"])
    for row in read_csv(VAD, ("source", "condition", "original_article_id", "segment_idx", "arousal"), 9360):
        key = (row["source"], "" if row["source"] == "human" else row["condition"], row["original_article_id"])
        arousal.setdefault(key, np.full(8, np.nan))[int(row["segment_idx"]) - 1] = float(row["arousal"])
    require(len(tokens) == 1170 and set(tokens) == set(arousal), "Expected 1,170 articles in both files")
    require(all(all(s for s in segments) for segments in tokens.values()), "Empty or missing segment text")
    require(all(np.isfinite(a).all() for a in arousal.values()), "Missing arousal values")
    return tokens, arousal


def verify_peaks(peaks):
    """The peak segment must equal the saved arousal peak position."""
    worst = 0.0
    for path, n in ((ARC_HUMAN, 90), (ARC_LLM, 1080)):
        for row in read_csv(path, ("article_id", "source", "condition", "peak_position_A"), n):
            source = "human" if row["source"] == "human" else ARC_KEYS[row["source"]]
            key = (source, "" if source == "human" else row["condition"], row["article_id"])
            worst = max(worst, abs((peaks[key] + 1) / 8.0 - float(row["peak_position_A"])))
    require(worst < 1e-9, "Peak segment differs from the saved article metrics")
    return worst


def provenance_shares(tokens, extraction):
    n = len(tokens)
    in_skeleton = sum(t in extraction["skeleton_vocabulary"] for t in tokens)
    in_sip_only = sum(t not in extraction["skeleton_vocabulary"] and t in extraction["sip_vocabulary"]
                      for t in tokens)
    return in_skeleton / n, in_sip_only / n, (n - in_skeleton - in_sip_only) / n


def locate(item, segment_sets, threshold):
    """Index (0-7) of the segment holding the largest share of the item, or None below the threshold."""
    shares = [len(item & segment) / len(item) for segment in segment_sets]
    best = max(shares)
    return shares.index(best) if best >= threshold else None


def item_measures(locations, prefix):
    found = [k for k in locations if k is not None]
    out = {prefix + "_items_located": len(found) / len(locations) if locations else float("nan")}
    names = ("_items_in_segment_1", "_items_in_first_two", "_items_in_last_two", "_item_mean_segment")
    if found:
        values = (sum(k == 0 for k in found) / len(found), sum(k <= 1 for k in found) / len(found),
                  sum(k >= 6 for k in found) / len(found), float(np.mean(found)) + 1.0)
    else:
        values = (float("nan"),) * 4
    out.update({prefix + name: value for name, value in zip(names, values)})
    return out


class Tester:
    def __init__(self):
        rng = np.random.RandomState(SEED)
        self.indices = rng.randint(0, 90, size=(N_RESAMPLES, 90))

    def paired(self, a, b):
        d = a - b
        valid = np.isfinite(d)
        require(valid.sum() >= 60, "Too few pairs for a comparison")
        means = np.nansum(d[self.indices], axis=1) / np.isfinite(d[self.indices]).sum(axis=1)
        low, high = np.percentile(means, [2.5, 97.5], method="linear")
        dv = d[valid]
        sd = dv.std(ddof=1)
        out = {"n_pairs": int(valid.sum()), "mean_llm": float(a[valid].mean()),
               "mean_human": float(b[valid].mean()), "mean_diff": float(dv.mean()),
               "ci_low": float(low), "ci_high": float(high)}
        if sd == 0:
            out.update({"dz": "", "t": "", "p_t": ""})
            return out
        t = ttest_rel(a[valid], b[valid])
        out.update({"dz": float(dv.mean() / sd), "t": float(t.statistic), "p_t": float(t.pvalue)})
        return out


def compared_measures(condition):
    """SIP-specific items are rarely located in Skeleton-Only articles, so their position is not compared there."""
    return tuple(m for m in MEASURES if condition != "skeleton_only" or m not in SIP_POSITION_MEASURES)


def add_q(rows):
    valid = [row for row in rows if row["p_t"] != ""]
    for row in rows:
        row["q_t"] = ""
    if valid:
        adjusted = false_discovery_control(np.array([row["p_t"] for row in valid], float), method="bh")
        for row, q in zip(valid, adjusted):
            row["q_t"] = float(q)
    return rows


def placement_rows(values, peak_segments):
    """Regress the peak difference on the difference in Skeleton item placement, per LLM and condition."""
    rows = []
    human_peak = peak_segments[("human", "")]
    human_placement = values[("human", "")]["skeleton_item_mean_segment"]
    outcomes = (("peak_position", lambda k: k / 8.0), ("peak_in_last_two_segments", lambda k: (k >= 7).astype(float)))
    for condition in CONDITIONS:
        for outcome, transform in outcomes:
            block = []
            for model in MODELS:
                x = values[(model, condition)]["skeleton_item_mean_segment"] - human_placement
                y = transform(peak_segments[(model, condition)]) - transform(human_peak)
                require(np.isfinite(x).all(), "A reference has no located Skeleton item")
                fit = linregress(x, y)
                intercept_p = 2 * t_distribution.sf(abs(fit.intercept / fit.intercept_stderr), len(x) - 2)
                block.append({"condition": condition, "outcome": outcome, "model": model, "n_pairs": len(x),
                              "mean_peak_difference": float(y.mean()),
                              "mean_placement_difference": float(x.mean()),
                              "pearson_r": float(fit.rvalue), "slope": float(fit.slope),
                              "slope_p": float(fit.pvalue), "intercept": float(fit.intercept),
                              "intercept_p": float(intercept_p)})
            adjusted = false_discovery_control(np.array([row["slope_p"] for row in block]), method="bh")
            for row, q in zip(block, adjusted):
                row["slope_q"] = float(q)
            rows.extend(block)
    by_source = []
    for source, condition in SOURCES:
        test = spearmanr(peak_segments[(source, condition)], values[(source, condition)]["skeleton_item_mean_segment"])
        by_source.append({"source": source, "condition": condition, "n_articles": 90,
                          "spearman_rho": float(test.statistic), "p": float(test.pvalue)})
    return rows, by_source


def summary_text(content, location, shift, checks, placement, by_source):
    label = {"human": "Human", "gpt54": "GPT-5.4", "opus47": "Opus 4.7", "sonnet46": "Sonnet 4.6",
             "gemini31": "Gemini 3.1 Pro", "deepseek": "DeepSeek-V3.2", "qwen3max": "Qwen3-Max"}
    lines = ["# Position of Event Skeleton and SIP content in the articles", "",
             "Shares of content tokens are means over the 90 articles of a source. Items are located at "
             "threshold 0.6 unless stated. Definitions are in the script docstring.", ""]
    for condition in CONDITIONS:
        scope = lambda rows: [r for r in rows if r["condition"] in (condition, "")]
        lines.extend(("## %s" % condition, "", "### Content tokens found in the Skeleton / in the SIP only / in neither",
                      "", "| Source | Segment 1 | Segments 2-8 | Peak segment |", "|---|---:|---:|---:|"))
        for source in ("human",) + MODELS:
            cells = []
            for part in PARTS:
                row = [r for r in scope(content) if r["source"] == source and r["part"] == part][0]
                cells.append("%.2f / %.2f / %.2f" % tuple(row["share_" + s] for s in SHARES))
            lines.append("| %s | %s |" % (label[source], " | ".join(cells)))
        for layer, title in (("skeleton", "Skeleton items"), ("sip_specific", "SIP-specific items")):
            if layer == "sip_specific" and condition == "skeleton_only":
                lines.extend(("", "Skeleton-Only articles did not receive the SIP. The located share of "
                                  "SIP-specific items below is the rate at which an item is matched by content "
                                  "the writer was not given, and the segment shares rest on few items."))
            lines.extend(("", "### %s: share located, and share of located items by segment" % title, "",
                          "| Source | Located | " + " | ".join(str(k) for k in range(1, 9)) + " | Mean segment |",
                          "|---|---:|" + "---:|" * 9))
            for source in ("human",) + MODELS:
                row = [r for r in scope(location) if r["source"] == source and r["layer"] == layer
                       and r["threshold"] == PRIMARY][0]
                lines.append("| %s | %.2f | %s | %.2f |" % (
                    label[source], row["located_share"],
                    " | ".join("%.2f" % row["segment_%d" % k] for k in range(1, 9)), row["mean_segment"]))
        lines.extend(("", "### Skeleton items located in both articles: mean segment in the generated article "
                          "by segment in the human article", "",
                      "| Model | " + " | ".join(str(k) for k in range(1, 9)) + " |", "|---|" + "---:|" * 8))
        for model in MODELS:
            rows = {r["human_segment"]: r for r in shift if r["model"] == model and r["condition"] == condition}
            lines.append("| %s | %s |" % (label[model], " | ".join("%.1f" % rows[k]["mean_llm_segment"]
                                                                  for k in range(1, 9))))
        lines.extend(("", "### Comparison with the human corpus", "",
                      "Cells give the LLM mean; * marks q < 0.05.", "",
                      "| Measure | Human | " + " | ".join(label[m] for m in MODELS) + " | Significant |",
                      "|---|---:|" + "---:|" * 6 + "---:|"))
        for measure in compared_measures(condition):
            rows = [r for r in checks if r["condition"] == condition and r["measure"] == measure]
            significant = sum(r["q_t"] != "" and r["q_t"] < ALPHA for r in rows)
            lines.append("| %s | %.3f | %s | %d / 6 |" % (
                measure, float(np.mean([r["mean_human"] for r in rows])),
                " | ".join("%.3f%s" % (r["mean_llm"], "*" if r["q_t"] != "" and r["q_t"] < ALPHA else "")
                           for r in rows), significant))
        lines.extend(("", "### Peak difference against the difference in Skeleton item placement", "",
                      "Per-reference differences, LLM minus human. The intercept is the peak difference "
                      "expected at equal placement.", "",
                      "| Outcome | Model | Mean peak difference | Pearson r | Slope p | Slope q | Intercept | "
                      "Intercept p |", "|---|---|---:|---:|---:|---:|---:|---:|"))
        for row in placement:
            if row["condition"] == condition:
                lines.append("| %s | %s | %.3f | %.2f | %.2g | %.2g | %.3f | %.2g |" % (
                    row["outcome"], label[row["model"]], row["mean_peak_difference"], row["pearson_r"],
                    row["slope_p"], row["slope_q"], row["intercept"], row["intercept_p"]))
        lines.extend(("", "### Peak segment and mean segment of the Skeleton items within a source", "",
                      "| Source | Spearman rho | p |", "|---|---:|---:|"))
        for row in scope(by_source):
            lines.append("| %s | %.2f | %.2g |" % (label[row["source"]], row["spearman_rho"], row["p"]))
        lines.append("")
    return "\n".join(lines)


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    args = parser.parse_args()
    started = datetime.now(timezone.utc)
    script = Path(__file__).resolve()
    script_hash = sha256(script)
    input_hashes = {path: sha256(ROOT / path) for path in INPUT_FILES}
    directory_hashes = [directory_hash(SKELETONS), directory_hash(SIPS)]

    extractions = load_extractions()
    tokens, arousal = load_articles()
    ids = sorted(extractions)
    require(set(key[2] for key in tokens) == set(ids), "Articles and extractions cover different references")
    for source, condition in SOURCES:
        require(sum(key[:2] == (source, condition) for key in tokens) == 90, "Expected 90 articles per source")
    peaks = {key: int(a.argmax()) for key, a in arousal.items()}
    peak_gap = verify_peaks(peaks)

    values = {key: {m: np.full(90, np.nan) for m in MEASURES} for key in SOURCES}
    peak_segments = {key: np.zeros(90) for key in SOURCES}
    located = {}
    article_rows = []
    for source, condition in SOURCES:
        for i, article in enumerate(ids):
            key = (source, condition, article)
            extraction = extractions[article]
            segments = tokens[key]
            peak = peaks[key]
            measures = {}
            for name, part in (("opening", segments[0]), ("rest", [t for s in segments[1:] for t in s]),
                               ("peak", segments[peak])):
                for share, value in zip(SHARES, provenance_shares(part, extraction)):
                    measures["%s_%s" % (name, share)] = value
            segment_sets = [frozenset(s) for s in segments]
            for layer in ("skeleton", "sip"):
                for threshold in THRESHOLDS:
                    located[(key, layer, threshold)] = [locate(item, segment_sets, threshold)
                                                        for item in extraction[layer]]
                measures.update(item_measures(located[(key, layer, PRIMARY)], layer))
            for m in MEASURES:
                values[(source, condition)][m][i] = measures[m]
            peak_segments[(source, condition)][i] = peak + 1
            row = {"source": source, "condition": condition, "article_id": article, "peak_segment": peak + 1,
                   "skeleton_items": len(extraction["skeleton"]), "sip_specific_items": len(extraction["sip"])}
            row.update({m: ("" if np.isnan(measures[m]) else measures[m]) for m in MEASURES})
            article_rows.append(row)

    content, location = [], []
    for source, condition in SOURCES:
        head = {"source": source, "condition": condition}
        block = values[(source, condition)]
        for part, name in zip(PARTS, ("opening", "rest", "peak")):
            content.append(dict(head, part=part, n_articles=90,
                                **{"share_" + s: float(block["%s_%s" % (name, s)].mean()) for s in SHARES}))
        for layer, layer_name in (("skeleton", "skeleton"), ("sip", "sip_specific")):
            for threshold in THRESHOLDS:
                flat = [k for article in ids for k in located[((source, condition, article), layer, threshold)]]
                found = [k for k in flat if k is not None]
                row = dict(head, layer=layer_name, threshold=threshold, n_items=len(flat),
                           located_share=len(found) / len(flat))
                row.update({"segment_%d" % (k + 1): sum(x == k for x in found) / len(found) for k in range(8)})
                row["mean_segment"] = float(np.mean(found)) + 1.0
                location.append(row)

    shift = []
    for condition in CONDITIONS:
        for model in MODELS:
            pairs = []
            for article in ids:
                human = located[(("human", "", article), "skeleton", PRIMARY)]
                generated = located[((model, condition, article), "skeleton", PRIMARY)]
                pairs.extend((h, g) for h, g in zip(human, generated) if h is not None and g is not None)
            for k in range(8):
                here = [g for h, g in pairs if h == k]
                require(len(here) > 0, "No Skeleton items located in a human segment")
                shift.append({"model": model, "condition": condition, "human_segment": k + 1,
                              "n_items": len(here), "mean_llm_segment": float(np.mean(here)) + 1.0,
                              "share_llm_first_two": sum(g <= 1 for g in here) / len(here),
                              "share_llm_last_two": sum(g >= 6 for g in here) / len(here)})

    tester = Tester()
    checks = []
    for condition in CONDITIONS:
        for measure in compared_measures(condition):
            block = []
            for model in MODELS:
                row = {"condition": condition, "measure": measure, "model": model}
                row.update(tester.paired(values[(model, condition)][measure], values[("human", "")][measure]))
                block.append(row)
            checks.extend(add_q(block))

    placement, by_source = placement_rows(values, peak_segments)
    require((len(content), len(location), len(shift), len(checks), len(placement), len(by_source),
             len(article_rows)) == (39, 78, 96, 204, 24, 13, 1170), "Unexpected output row counts")
    summary = summary_text(content, location, shift, checks, placement, by_source)
    require(input_hashes == {path: sha256(ROOT / path) for path in INPUT_FILES} and
            directory_hashes == [directory_hash(SKELETONS), directory_hash(SIPS)],
            "An input changed while the analysis was running")
    require(script_hash == sha256(script), "The script changed while running")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.output_dir / "segment_content.csv", content)
    write_csv(args.output_dir / "item_location.csv", location)
    write_csv(args.output_dir / "item_shift.csv", shift)
    write_csv(args.output_dir / "checks.csv", checks)
    write_csv(args.output_dir / "placement_and_peak.csv", placement)
    write_csv(args.output_dir / "placement_and_peak_by_source.csv", by_source)
    write_csv(args.output_dir / "article_level.csv", article_rows)
    (args.output_dir / "summary.md").write_text(summary, encoding="utf-8")
    provenance = {
        "inputs": [{"path": path, "sha256": value} for path, value in input_hashes.items()],
        "input_directories": directory_hashes,
        "script": {"path": script.relative_to(ROOT).as_posix(), "sha256": script_hash},
        "started_at_utc": started.isoformat(),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "verification": {"max_abs_difference_arousal_peak_position_vs_saved": peak_gap},
        "content_tokens": "lower-cased words of at least three letters outside the script's stop-word list, "
                          "and numbers; possessive 's removed",
        "skeleton_fields": list(SKELETON_FIELDS),
        "skeleton_item_fields": list(SKELETON_ITEM_FIELDS),
        "sip_item_sections": {section: list(keys) for section, keys in SIP_ITEM_KEYS.items()},
        "item_rule": "items with at least %d distinct content tokens; a SIP item is SIP-specific when less "
                     "than %.1f of its tokens are in the Skeleton vocabulary; an item is located in the "
                     "segment holding the largest share of its tokens (earliest on ties) when that share "
                     "reaches the threshold" % (MIN_ITEM_TOKENS, SIP_SPECIFIC_BELOW),
        "thresholds": list(THRESHOLDS), "primary_threshold": PRIMARY,
        "item_counts": {"skeleton": sum(len(e["skeleton"]) for e in extractions.values()),
                        "sip_specific": sum(len(e["sip"]) for e in extractions.values())},
        "tests": "scipy.stats.ttest_rel on per-reference differences; "
                 "scipy.stats.false_discovery_control(method='bh') over the six LLMs of a measure and "
                 "condition; scipy.stats.linregress of the peak difference on the placement difference, "
                 "with the intercept tested against zero on n - 2 degrees of freedom; scipy.stats.spearmanr "
                 "within a source",
        "bootstrap": "percentile 95% interval of the mean difference; reference articles resampled with "
                     "replacement; one shared index matrix; references without a value are left out of a mean",
        "seed": SEED, "n_resamples": N_RESAMPLES,
        "random_generator": "numpy.random.RandomState (MT19937)",
        "models": list(MODELS), "conditions": list(CONDITIONS), "reference_count": len(ids),
        "environment": {"python": platform.python_version(), "numpy": np.__version__,
                        "scipy": scipy.__version__, "platform": platform.platform()},
    }
    (args.output_dir / "_provenance.json").write_text(
        json.dumps(provenance, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("Wrote 39 content rows, 78 location rows, 96 shift rows, 204 checks, 24 placement rows, "
          "13 source rows and 1170 article rows; 10000 article resamples.")


if __name__ == "__main__":
    main()
