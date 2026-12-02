#!/usr/bin/env python3
"""Offline SO consensus, paired thinking-level analysis, and frozen draft tables.

Run with the main Python 3.9 environment (no clients, credentials, or API calls).
Canonical consensus is reused through an audited in-memory AST adaptation:
only its three fixed row counts, isolated I/O, and CSV precision are adapted.
All arithmetic and other validations retain the canonical source exactly.
A 48-segment main-experiment equivalence gate must pass before the new 288
segments are processed. Main scripts, existing scores, and paper text are read-only.
New artifacts are published only after all calculations and integrity checks pass.
The experiment's own analysis and consensus outputs can be regenerated in place.
Paper-side outputs remain read-only. No source generator, whole-paper generator, or Git mutation is run.
"""
from __future__ import annotations

import ast
import contextlib
import hashlib
import importlib.util
import inspect
import io
import itertools
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
import warnings

sys.dont_write_bytecode = True
import numpy as np
import pandas as pd
import scipy
from scipy.stats import spearmanr, wilcoxon

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'results/robustness/gemini_thinking'
SCORING = BASE / 'scoring'
ANALYSIS = BASE / 'analysis'
CONSENSUS = SCORING / 'consensus'
PAPER = ROOT / 'paper_tables'
FROZEN = PAPER
MAIN_EMOTION = ROOT / 'results/emotion_dynamics/llm_judge'
JUDGES = ['gpt54', 'sonnet46', 'deepseek_v4_pro']
MODELS = dict(zip(JUDGES, ['gpt-5.4-2026-03-05', 'claude-sonnet-4-6', 'deepseek-v4-pro']))
KEYS = ['article_id', 'level', 'condition']
ARC = ['variability_V', 'variability_A', 'variability_D',
       'peak_position_V', 'peak_position_A', 'peak_position_D']
DIMS = ['D1_positioning', 'D2_abstraction', 'D3_temporal', 'D4_framing']
METRICS = ['emotional_entropy'] + ARC + DIMS
CSV_METRICS = ['peak_position_V', 'peak_position_A', 'peak_position_D',
               'variability_V', 'variability_A', 'variability_D', 'emotional_entropy'] + DIMS
SEED, N_BOOT = 20260902, 10000
INPUT_HASHES = {}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def track(path):
    path = Path(path).resolve()
    data = path.read_bytes()
    rel = str(path.relative_to(ROOT))
    info = {'sha256': sha(data), 'bytes': len(data)}
    if rel in INPUT_HASHES and INPUT_HASHES[rel] != info:
        raise RuntimeError('Read dependency changed: ' + rel)
    INPUT_HASHES[rel] = info
    return path


def read_csv(path, **kwargs):
    return pd.read_csv(track(path), **kwargs)


def read_json(path):
    return json.loads(track(path).read_text())


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, track(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def pure_functions(path, names, namespace):
    """Load named definitions only, avoiding the legacy module's top-level writes."""
    source = track(path).read_text()
    nodes = [n for n in ast.parse(source).body
             if isinstance(n, ast.FunctionDef) and n.name in names]
    if {n.name for n in nodes} != set(names):
        raise RuntimeError('Missing canonical pure function')
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), namespace)
    return namespace


def scoped_consensus(canonical, frames, task, dims, diagnostic, output_dir):
    """Keep the canonical function body; adapt only the approved four AST values."""
    counts = {len(df) for df in frames.values()}
    if set(frames) != set(canonical.JUDGES) or len(counts) != 1:
        raise ValueError('Three complete judge frames with identical row counts required')
    expected = counts.pop()
    if expected <= 0:
        raise ValueError('Empty consensus input')
    tree = ast.parse(inspect.getsource(canonical.build_consensus))
    count_changes = format_changes = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and type(node.value) is int and node.value == 9360:
            node.value = expected
            count_changes += 1
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'to_csv':
            for kw in node.keywords:
                if kw.arg == 'float_format':
                    if not isinstance(kw.value, ast.Constant) or kw.value.value != '%.4f':
                        raise RuntimeError('Canonical CSV precision changed')
                    kw.value.value = None
                    format_changes += 1
    if (count_changes, format_changes) != (3, 1):
        raise RuntimeError('Canonical consensus changed; review the adapter')
    ast.fix_missing_locations(tree)
    class ScopedPandas:
        def __getattr__(self, name):
            return getattr(canonical.pd, name)
        def read_csv(self, path):
            path = Path(path)
            mapping = {f'{judge}_{task}_K8.csv': df for judge, df in frames.items()}
            if path.parent != output_dir or path.name not in mapping:
                raise ValueError('Consensus read escaped the isolated input mapping')
            return mapping[path.name].copy(deep=True)
    namespace = dict(canonical.__dict__)
    namespace.update(PARSED=output_dir, pd=ScopedPandas())
    exec(compile(tree, inspect.getsourcefile(canonical.build_consensus), 'exec'), namespace)
    with contextlib.redirect_stdout(io.StringIO()):
        return namespace['build_consensus'](task, dims, diagnostic, f'consensus_{task}_K8.csv')


def equivalence_gate(canonical, scratch):
    """48 real main-experiment rows, evaluated before any ablation consensus."""
    rows, details = [], []
    ids = ['CLJ_001', 'CLJ_002', 'CLJ_003']
    for task, dims, diagnostic in [('vad', canonical.VAD_DIMS, 'vad_disagreement'),
                                   ('ekman7', canonical.EKMAN7_DIMS, 'ekman7_disagreement')]:
        frames = {}
        for judge in JUDGES:
            full = read_csv(MAIN_EMOTION / f'{judge}_{task}_K8.csv')
            sub = full[(full.source == 'gemini31') & full.original_article_id.isin(ids) &
                       full.condition.isin(['skeleton_only', 'skeleton_plus_sip'])].copy()
            assert len(sub) == 48 and sub.segment_uid.nunique() == 48
            assert set(sub.groupby(['original_article_id', 'condition']).size()) == {8}
            frames[judge] = sub
        outdir = scratch / ('equivalence_' + task)
        outdir.mkdir()
        calculated = scoped_consensus(canonical, frames, task, dims, diagnostic, outdir)
        full_ref = read_csv(MAIN_EMOTION / f'consensus_{task}_K8.csv', dtype=str)
        ref = full_ref[full_ref.segment_uid.isin(calculated.segment_uid)].sort_values('segment_uid').reset_index(drop=True)
        assert len(ref) == 48
        for col in canonical.META_COLS:
            assert calculated[col].astype(str).tolist() == ref[col].tolist(), (task, col)
        mismatch = 0
        max_full_precision_difference = 0.0
        for col in dims + [diagnostic]:
            for uid, value, saved in zip(calculated.segment_uid, calculated[col], ref[col]):
                matches = format(value, '.4f') == saved
                mismatch += not matches
                difference = abs(value - float(saved))
                max_full_precision_difference = max(max_full_precision_difference, difference)
                details.append(dict(task=task, segment_uid=uid, dimension=col, recomputed=value,
                                    recomputed_four_decimals=format(value, '.4f'), reference=saved,
                                    matches_four_decimals=matches))
        if mismatch:
            raise RuntimeError(f'48-segment equivalence failed: {task}: {mismatch} mismatches')
        rows.append(dict(task=task, segments=48, score_values=48 * len(dims),
                         diagnostic_values=48, mismatches_four_decimals=mismatch,
                         max_difference_four_decimals=0.0,
                         max_difference_before_rounding=max_full_precision_difference))
    return pd.DataFrame(rows), pd.DataFrame(details)


def validate_manifest():
    ids = sorted(read_csv(ROOT / 'results/robustness/subset_18/subset_ids.csv', comment='#').article_id)
    assert len(ids) == len(set(ids)) == 18
    manifest = read_csv(SCORING / 'manifest.csv').sort_values(KEYS).reset_index(drop=True)
    assert len(manifest) == 36 and not manifest.duplicated(KEYS).any()
    assert set(manifest.condition) == {'skeleton_only'}
    assert set(zip(manifest.article_id, manifest.level)) == set(itertools.product(ids, ['high', 'low']))
    fallback = manifest[manifest.status != 'accepted']
    assert len(fallback) == 1
    row = fallback.iloc[0]
    assert (row.article_id, row.level, row.status, row.source_attempt, row.word_count) == (
        'DAA_006', 'low', 'fallback_longest', 4, 792)
    for row in manifest.itertuples():
        data = track(SCORING / row.source_path).read_text()
        assert len(data.split()) == row.word_count
    segments = [json.loads(line) for line in track(SCORING / 'segments/segments_K8.jsonl').read_text().splitlines()]
    assert len(segments) == len({s['segment_uid'] for s in segments}) == 288
    for row in manifest.itertuples():
        selected = [s for s in segments if s['article_id'] == row.article_id and s['level'] == row.level]
        assert sorted(s['segment_idx'] for s in selected) == list(range(1, 9))
        assert all(s['K'] == 8 and s['condition'] == row.condition for s in selected)
    return ids, manifest, sorted(segments, key=lambda s: s['segment_uid'])


def expected_response_model(judge, article_id):
    profiles = read_json(SCORING / 'planned_judge_profiles.json')
    marker = profiles.get('reference_corpus_targets')
    if judge == 'sonnet46' and marker is not None and article_id in marker['article_ids']:
        assert marker['article_ids'] == ['CLJ_010', 'ENV_001', 'SAT_010']
        assert marker['sonnet_expected_response_model'] == 'anthropic/claude-sonnet-4.6'
        return marker['sonnet_expected_response_model']
    return MODELS[judge]


def new_consensus(canonical, arc_module, entropy_module, manifest, segments, scratch):
    frames_by_task, consensus_by_task = {}, {}
    for task, dims, diagnostic in [('vad', canonical.VAD_DIMS, 'vad_disagreement'),
                                   ('ekman7', canonical.EKMAN7_DIMS, 'ekman7_disagreement')]:
        frames = {}
        for judge in JUDGES:
            records = []
            for seg in segments:
                path = SCORING / 'raw' / judge / 'emotion' / seg['level'] / seg['article_id'] / f"seg{seg['segment_idx']:02d}_{task}_sample0.json"
                response = read_json(path)
                call = response['call']
                assert response['response_model'] == expected_response_model(judge, seg['article_id'])
                assert all(call[k] == seg[k] for k in ['article_id', 'level', 'condition', 'segment_idx'])
                assert call['judge'] == judge and call['task'] == task and call['sample_idx'] == 0
                parsed = response['parsed']
                assert set(parsed) == set(dims)
                values = np.array([parsed[d] for d in dims], float)
                assert np.isfinite(values).all() and (values >= 0).all() and (values <= 1).all()
                records.append(dict(segment_uid=seg['segment_uid'], article_uid=seg['article_uid'],
                                    source='gemini31_' + seg['level'], condition=seg['condition'],
                                    original_article_id=seg['article_id'], segment_idx=seg['segment_idx'], **parsed))
            frames[judge] = pd.DataFrame(records).sort_values('segment_uid').reset_index(drop=True)
        outdir = scratch / ('ablation_' + task)
        outdir.mkdir()
        consensus_by_task[task] = scoped_consensus(canonical, frames, task, dims, diagnostic, outdir)
        frames_by_task[task] = frames
    per_judge = {}
    for judge in JUDGES:
        data = read_csv(SCORING / 'metrics' / f'{judge}_article_metrics_so.csv', float_precision='round_trip')
        assert len(data) == 36 and not data.duplicated(KEYS).any()
        assert data.sort_values(KEYS)[KEYS].reset_index(drop=True).equals(manifest[KEYS])
        assert np.isfinite(data[DIMS].to_numpy()).all()
        per_judge[judge] = data.set_index(KEYS).sort_index()
    vad, eka = consensus_by_task['vad'], consensus_by_task['ekman7']
    lookup = arc_module.build_vad_lookup(vad)
    output = []
    for row in manifest.itertuples():
        segs = [s for s in segments if s['article_id'] == row.article_id and s['level'] == row.level]
        segs.sort(key=lambda s: s['segment_idx'])
        v = [[lookup[s['segment_uid']][d] for s in segs] for d in canonical.VAD_DIMS]
        metrics = arc_module.compute_article_metrics(*v)
        e = eka.set_index('segment_uid').loc[[s['segment_uid'] for s in segs], canonical.EKMAN7_DIMS]
        metrics['emotional_entropy'] = entropy_module.shannon_entropy_argmax(e.to_numpy(), 7)
        key = (row.article_id, row.level, row.condition)
        result = dict(zip(KEYS, key))
        result.update({m: metrics[m] for m in CSV_METRICS if m not in DIMS})
        # Same raw scale arithmetic as final_aggregate.write_analysis_ready;
        # do not invoke its z-score or legacy file-writing entry points.
        for dim in DIMS:
            values = pd.Series([per_judge[j].loc[key, dim] for j in JUDGES])
            assert len(values) == 3 and values.between(1, 5).all()
            result[dim] = values.mean()
        output.append(result)
    articles = pd.DataFrame(output)[KEYS + CSV_METRICS]
    assert articles.shape == (36, 14) and np.isfinite(articles[METRICS].to_numpy()).all()
    return articles, consensus_by_task, frames_by_task, per_judge


def current_main_distance_agreement():
    """Read final saved main scores; do not use the superseded DeepSeek copy."""
    saved = read_csv(ROOT / 'results/distance_evaluation/scores/combined_dimensions.csv',
                     float_precision='round_trip')
    assert len(saved) == 3510 and not saved.duplicated(['article_id', 'judge']).any()
    rows = []
    for a, b in itertools.combinations(JUDGES, 2):
        x = saved[saved.judge == a].set_index('article_id')[DIMS].sort_index()
        y = saved[saved.judge == b].set_index('article_id')[DIMS].sort_index()
        assert len(x) == len(y) == 1170 and x.index.equals(y.index)
        assert np.isfinite(x.to_numpy()).all() and np.isfinite(y.to_numpy()).all()
        for dim in DIMS:
            rows.append(dict(judge_a=a, judge_b=b, dimension=dim, n=len(x),
                             spearman_rho=float(spearmanr(x[dim], y[dim]).statistic)))
    return pd.DataFrame(rows)


def agreement(frames, per_judge):
    main_vad = read_csv(MAIN_EMOTION / 'irr_K8.csv')
    main_dist = current_main_distance_agreement()
    tables = []
    for track_name, dims in [('vad', ['valence', 'arousal', 'dominance']), ('distance', DIMS)]:
        rows = []
        for a, b in itertools.combinations(JUDGES, 2):
            for dim in dims:
                if track_name == 'vad':
                    x, y = frames['vad'][a][dim], frames['vad'][b][dim]
                    baseline = main_vad[(main_vad.task == 'vad') & (main_vad.dimension == dim) &
                                        (main_vad.judge_pair == a + '__' + b) & (main_vad.subset == 'all')]
                else:
                    x, y = per_judge[a][dim], per_judge[b][dim]
                    baseline = main_dist[(main_dist.dimension == dim) & (main_dist.judge_a == a) & (main_dist.judge_b == b)]
                assert len(baseline) == 1 and x.index.equals(y.index)
                rho = float(spearmanr(x, y).statistic)
                assert np.isfinite(rho)
                rows.append(dict(judge_a=a, judge_b=b, dimension=dim, n=len(x), spearman_rho=rho,
                                 main_n=int(baseline.iloc[0]['n']), main_spearman_rho=float(baseline.iloc[0].spearman_rho)))
        tables.append(pd.DataFrame(rows))
    return tables


def reference_articles(ids):
    sources = {
        'human': ('K8_human_corpus', 'human', 'original', 'human'),
        'gemini_original': ('K8_full_corpus', 'gemini31pro', 'skeleton_only', 'gemini31'),
    }
    ent = read_csv(MAIN_EMOTION / 'by_source_headline_K8.csv', float_precision='round_trip').set_index('article_uid')
    distance = read_csv(ROOT / 'results/distance_evaluation/scores/combined_dimensions.csv', float_precision='round_trip')
    rows = []
    for name, (folder, source, condition, model) in sources.items():
        arcs = read_csv(ROOT / 'results/emotion_dynamics/cross_method/article_metrics' / folder / 'emotion_dynamics_article_level_K8.csv', float_precision='round_trip')
        arcs = arcs[(arcs.source == source) & (arcs.condition == condition) & arcs.article_id.isin(ids)].set_index('article_id')
        assert len(arcs) == 18 and arcs.index.is_unique and set(arcs.index) == set(ids)
        dist_cond = 'na' if name == 'human' else condition
        dist = distance[(distance.model == model) & (distance.condition == dist_cond) & distance.event_id.isin(ids)]
        assert len(dist) == 54 and not dist.duplicated(['event_id', 'judge']).any()
        for aid in ids:
            uid = f'human__{aid}' if name == 'human' else f'gemini31__skeleton_only__{aid}'
            scores = dist[dist.event_id == aid].set_index('judge').loc[JUDGES, DIMS]
            assert scores.shape == (3, 4) and np.isfinite(scores.to_numpy()).all()
            row = dict(article_id=aid, reference=name, condition=dist_cond)
            row.update({m: arcs.loc[aid, m] for m in ARC})
            row['emotional_entropy'] = ent.loc[uid, 'emotional_entropy']
            row.update(scores.mean(axis=0).to_dict())
            rows.append(row)
    return pd.DataFrame(rows)[['article_id', 'reference', 'condition'] + METRICS]


def paired_analysis(articles, ids, tables_h, bh):
    high = articles[articles.level == 'high'].set_index('article_id').loc[ids, METRICS]
    low = articles[articles.level == 'low'].set_index('article_id').loc[ids, METRICS]
    assert high.index.equals(low.index)
    differences = high.to_numpy() - low.to_numpy()
    rng = np.random.default_rng(SEED)
    indices = rng.integers(0, len(ids), (N_BOOT, len(ids)))
    bootstrap_means = differences[indices].mean(axis=1)
    bounds = np.percentile(bootstrap_means, [2.5, 97.5], axis=0)
    rows = []
    warning_messages = set()
    for col, metric in enumerate(METRICS):
        diff = differences[:, col]
        if np.std(diff, ddof=1) == 0:
            raise RuntimeError('Undefined paired d_z: zero difference SD for ' + metric)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            p = float(wilcoxon(diff).pvalue) if np.any(diff) else 1.0
        warning_messages.update(str(w.message) for w in caught)
        rows.append(dict(metric=metric, n_pairs=len(ids), high_mean=high[metric].mean(),
                         low_mean=low[metric].mean(), mean_difference=diff.mean(),
                         ci_low=bounds[0, col], ci_high=bounds[1, col], d_z=float(tables_h.dz(diff)),
                         wilcoxon_p=p))
    result = pd.DataFrame(rows)
    result['bh_q'] = bh(result.wilcoxon_p.tolist())
    assert np.isfinite(result.select_dtypes('number').to_numpy()).all()
    return result, sorted(warning_messages)


def direction_check(articles, refs):
    groups = {'human': refs[refs.reference == 'human'], 'gemini_original': refs[refs.reference == 'gemini_original'],
              'high': articles[articles.level == 'high'], 'low': articles[articles.level == 'low']}
    requested = {'emotional_entropy': 'below', 'peak_position_A': 'earlier', **{d: 'above' for d in DIMS}}
    rows = []
    for metric in METRICS:
        means = {k: g[metric].mean() for k, g in groups.items()}
        row = dict(metric=metric, n=18, **{k + '_mean': v for k, v in means.items()},
                   requested_direction=requested.get(metric, 'not_specified'))
        for level in ['high', 'low']:
            delta = means[level] - means['human']
            row[level + '_minus_human'] = delta
            row[level + '_relative_to_human'] = 'below' if delta < 0 else 'above' if delta > 0 else 'equal'
            row[level + '_matches_requested_direction'] = (delta < 0 if requested.get(metric) in ['below', 'earlier'] else
                                                          delta > 0 if requested.get(metric) == 'above' else '')
        rows.append(row)
    return pd.DataFrame(rows)


def generation_summary():
    data = read_json(BASE / 'generation_summary.json')
    rows = []
    for level in ['high', 'low']:
        cells = [c for c in data['cells'] if c['level'] == level]
        accepted = [c for c in cells if c['status'] == 'accepted']
        stats = data['per_level'][level]
        assert len(cells) == 36 and len(accepted) == stats['accepted_articles']
        rows.append(dict(level=level, scope='SO+SIP', planned_cells=36,
                         first_attempt_accepted=stats['first_attempt_in_range'],
                         content_retries=stats['word_count_retry_responses'], exhausted_cells=stats['exhausted_cells'],
                         accepted_articles=len(accepted),
                         accepted_word_count_median=float(np.median([c['accepted_word_count'] for c in accepted])),
                         accepted_thoughts_token_count_median=stats['accepted_token_counts']['thoughts_token_count']['median'],
                         accepted_candidates_token_count_median=stats['accepted_token_counts']['candidates_token_count']['median']))
    return pd.DataFrame(rows)


def markdown(frame, digits=6):
    def fmt(x):
        if isinstance(x, (float, np.floating)):
            return f'{x:.{digits}f}'
        return str(x).replace('|', '\\|').replace('\n', ' ')
    lines = ['| ' + ' | '.join(map(str, frame.columns)) + ' |',
             '|' + '|'.join(['---'] * len(frame.columns)) + '|']
    lines += ['| ' + ' | '.join(fmt(x) for x in row) + ' |' for row in frame.itertuples(index=False, name=None)]
    return '\n'.join(lines)


def frozen_table(paired, direction, labels, scratch):
    """Reuse the existing frozen-table writer in an isolated directory."""
    namespace = {'re': re, 'os': os}
    src = track(FROZEN / 'scripts/texsan.py')
    nodes = [n for n in ast.parse(src.read_text()).body if isinstance(n, (ast.Assign, ast.FunctionDef))]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(src), 'exec'), namespace)
    pure_functions(FROZEN / 'scripts/make_tables.py', ['_cap', 'esc', 'fmt', 'write'], namespace)
    rows = []
    dr = direction.set_index('metric')
    for row in paired.itertuples():
        d = dr.loc[row.metric]
        rows.append({'Metric': labels[row.metric], 'Human (18)': f'{d.human_mean:.3f}',
                     'Gemini (main study) (18)': f'{d.gemini_original_mean:.3f}',
                     'HIGH (18)': f'{row.high_mean:.3f}', 'LOW (18)': f'{row.low_mean:.3f}',
                     'Δ HIGH−LOW [95% CI]': f'{row.mean_difference:+.3f} [{row.ci_low:+.3f}, {row.ci_high:+.3f}]',
                     'd_z': f'{row.d_z:+.2f}', 'q': '< 0.001' if row.bh_q < .001 else f'{row.bh_q:.3f}'})
    caption = 'Gemini 3.1 Pro at thinking levels HIGH and LOW on the 18-article subset (Skeleton-Only). Three-rater consensus metrics; distance dimensions on the raw 1–5 scale. The Human and Gemini (main study) columns give the final saved main-study values for the same 18 reference articles. Δ = HIGH − LOW with a 95% percentile bootstrap CI over 10,000 pair resamples; d_z = mean paired difference over the SD of the differences; q = Benjamini–Hochberg over the 11 metrics from two-sided paired Wilcoxon tests. The LOW article for DAA_006 is the longest of ten drafts (792 words); the 17-article sensitivity analysis is reported separately.'
    out = scratch / 'frozen_table'
    out.mkdir()
    namespace['OUT'] = str(out)
    namespace['write']('tabF6_thinking', pd.DataFrame(rows), caption, 'tab:thinking',
                       colspec='lrrrrrrr', star=True, sources=())
    assert {p.suffix for p in out.iterdir()} == {'.csv', '.md', '.tex'}
    files = {p.name: p.read_bytes() for p in out.iterdir()}
    # These new symbols need explicit TeX math; leave the shared writer untouched.
    tex = files['tabF6_thinking.tex'].decode()
    tex = tex.replace('Δ', r'$\Delta$').replace(r'$d\_z$', r'$d_z$')
    tex = tex.replace(r' & d\_z & ', r' & $d_z$ & ')
    files['tabF6_thinking.tex'] = tex.encode()
    return files


def provenance_groups():
    groups, separate = {}, []
    prefix = 'results/robustness/gemini_thinking/scoring/'
    for path, info in sorted(INPUT_HASHES.items()):
        if path.startswith(prefix + 'raw/'):
            key = '/'.join(path.split('/')[:7]) + '/**/*.json'
            groups.setdefault(key, []).append((path, info))
        elif path.startswith(prefix + 'inputs/'):
            groups.setdefault(prefix + 'inputs/**/*.txt', []).append((path, info))
        else:
            separate.append(dict(path=path, files=1, sha256=info['sha256']))
    for key, entries in groups.items():
        stream = ''.join(p + '\0' + info['sha256'] + '\n' for p, info in entries)
        separate.append(dict(path=key, files=len(entries), sha256=sha(stream.encode())))
    return pd.DataFrame(sorted(separate, key=lambda r: r['path']))


def generation_draft(frame):
    display = pd.DataFrame([{
        'Level': r.level.upper(),
        'First attempt accepted': f'{r.first_attempt_accepted}/{r.planned_cells}',
        'Content retries': r.content_retries,
        'Exhausted': r.exhausted_cells,
        'Accepted n': r.accepted_articles,
        'Words (median)': f'{r.accepted_word_count_median:g}',
        'Thoughts tokens (median)': f'{r.accepted_thoughts_token_count_median:g}',
        'Candidates tokens (median)': f'{r.accepted_candidates_token_count_median:g}',
    } for r in frame.itertuples()])
    return ('**Generation summary (draft).** HIGH and LOW, SO and SIP pooled.\n\n' + markdown(display) +
            '\n\n*Note.* Each level has 18 SO + 18 SIP planned cells. First-attempt acceptance uses all 36 cells as denominator. '
            'Content retries exclude transient HTTP errors. Accepted-word and token medians use the first 800–1500-word accepted response (HIGH n=36; LOW n=35); '
            'the exhausted LOW/SO/DAA_006 fallback used in scoring is excluded from these accepted-generation medians. '
            'All inputs come from generation_summary.json; the pooled accepted-word medians are derived from its cells[].accepted_word_count.\n')


def main():
    if platform.python_version() != '3.9.6' or scipy.__version__ != '1.13.1':
        raise RuntimeError('Use the verified main environment: Python 3.9.6 / SciPy 1.13.1')
    track(__file__)
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT)
    existing = {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in BASE.rglob('*')
                if p.is_file() and ANALYSIS not in p.parents and CONSENSUS not in p.parents}
    canonical = module('thinking_canonical_consensus', ROOT / 'scripts/emotion_dynamics/llm_judge/compute_consensus_K8.py')
    arc_module = module('thinking_canonical_arcs', ROOT / 'scripts/emotion_dynamics/core/recompute_arc_metrics_llm_judge.py')
    track(ROOT / 'scripts/emotion_dynamics/core/structural_metrics.py')
    entropy_module = module('thinking_canonical_entropy', ROOT / 'scripts/emotion_dynamics/llm_judge/by_source_headline.py')
    tables_h = module('thinking_canonical_tables_h', FROZEN / 'scripts/tables_H.py')
    track(ROOT / 'scripts/distance_evaluation/final_aggregate.py')
    legacy = pure_functions(PAPER / 'compute_stats.py', ['bh_fdr'], {})
    labels = {**tables_h.MNAME, **tables_h.DNAME}
    assert METRICS == tables_h.METRICS + tables_h.DIMS
    assert JUDGES == canonical.JUDGES == tables_h.JUDGES
    artifacts = {}
    def csv(path, frame):
        artifacts[path] = frame.to_csv(index=False).encode()
    with tempfile.TemporaryDirectory(prefix='pathos-thinking-analysis-') as temp:
        scratch = Path(temp)
        eq, eq_details = equivalence_gate(canonical, scratch)
        print('48-segment equivalence gate PASS (480 scores + 96 diagnostics, zero four-decimal mismatches)')
        ids, manifest, segments = validate_manifest()
        articles, consensus, frames, judges = new_consensus(canonical, arc_module, entropy_module, manifest, segments, scratch)
        vad_corr, dist_corr = agreement(frames, judges)
        refs = reference_articles(ids)
        paired18, w18 = paired_analysis(articles, ids, tables_h, legacy['bh_fdr'])
        paired17, w17 = paired_analysis(articles, [i for i in ids if i != 'DAA_006'], tables_h, legacy['bh_fdr'])
        direction = direction_check(articles, refs)
        generation = generation_summary()
        table = frozen_table(paired18, direction, labels, scratch)
        for task, frame in consensus.items():
            frame['level'] = frame.article_uid.map({s['article_uid']: s['level'] for s in segments})
            csv(CONSENSUS / f'consensus_{task}_K8.csv', frame)
        csv(CONSENSUS / 'consensus_article_metrics_so.csv', articles)
        for name, frame in [('equivalence_check.csv', eq), ('equivalence_values.csv', eq_details),
                            ('vad_judge_agreement.csv', vad_corr), ('distance_judge_agreement.csv', dist_corr),
                            ('reference_article_metrics_so.csv', refs), ('analysis_paired.csv', paired18),
                            ('analysis_paired_excluding_DAA_006.csv', paired17), ('direction_check.csv', direction),
                            ('generation_summary_table.csv', generation)]:
            csv(ANALYSIS / name, frame)
        for name, data in table.items():
            artifacts[ANALYSIS / 'tables' / name] = data
        generation_md = generation_draft(generation)
        artifacts[ANALYSIS / 'generation_summary_table.md'] = generation_md.encode()
        hashes = provenance_groups()
        report = ['# Gemini 3.1 Pro thinking-level ablation: consensus and paired analysis', '',
                  '## Inputs and parameters', '',
                  f'Offline analysis; no API calls, Git commits, or paper-text edits. Python {platform.python_version()}, NumPy {np.__version__}, pandas {pd.__version__}, SciPy {scipy.__version__}.', '',
                  'The fixed 18 reference IDs are: ' + ', '.join(ids) + '.', '',
                  'SO only: 18 HIGH + 18 LOW articles, 8 segments each, three judges. LOW DAA_006 is fallback_longest, attempt 4, 792 words; the other 35 articles are accepted generations. '
                  'Identity joins include article_id, level, and condition. No SIP article enters the scoring analysis.', '',
                  'VAD and Ekman-7 are averaged across judges per segment using the canonical build_consensus function through the approved in-memory adapter. '
                  'Only three fixed row-count constants, scoped I/O, and four-decimal serialization are adapted. Arithmetic and other checks retain the original function body. '
                  'No Ekman renormalization is applied. Entropy uses canonical shannon_entropy_argmax on the consensus category vectors '
                  '(anger, disgust, fear, joy, sadness, surprise, neutral), then base-2 Shannon entropy of eight dominant categories. '
                  'Canonical recompute_arc_metrics_llm_judge.build_vad_lookup and compute_article_metrics are imported; peak positions use the first maximum, 1-based index / 8, '
                  'and variability uses population SD (ddof=0). Distance averages the three existing per-judge D1–D4 values on the raw 1–5 scale, without z scoring.', '',
                  'Paired differences are HIGH minus LOW. Each scope initializes numpy.random.default_rng(20260902), draws a 10000 × n matrix of paired ID indices, '
                  'and shares those indices across all 11 metrics. CIs are the 2.5th and 97.5th percentiles of resampled mean differences. '
                  'd_z uses the canonical tables_H.dz: mean difference / sample SD (ddof=1). '
                  'Wilcoxon uses scipy.stats.wilcoxon(diffs) with defaults: zero_method=wilcox, correction=False, alternative=two-sided, method=auto. '
                  'BH uses the canonical compute_stats.bh_fdr definition, separately within the 11 tests for 18 pairs and the 11 tests for 17 pairs. '
                  'Only that pure definition is loaded; the legacy script top-level analysis is not run.', '',
                  'SciPy warnings retained: ' + ('; '.join(sorted(set(w18 + w17))) or 'none') + '.', '',
                  'CSV calculations retain float64 precision without intermediate rounding. Report tables display six decimals; appendix draft cells use the existing table display convention. '
                  'Human and original Gemini references are read from existing main-result files at their saved precision (including six-decimal entropy); they are not recomputed. '
                  'Human and original Gemini references use the final saved main-study consensus for the same 18 articles; no reference score is recomputed.', '',
                  '## Required equivalence gate', '',
                  'Gemini original (source=gemini31), CLJ_001/CLJ_002/CLJ_003, both SO and SIP: 3 × 2 × 8 = 48 segments. '
                  'The adapted function runs before the ablation consensus. Each value formatted with the canonical %.4f format is compared as an exact string with the saved main consensus. '
                  'All 480 score values, 96 disagreement diagnostics, and metadata match; zero four-decimal differences. The small full-precision differences below are serialization rounding only.', '',
                  markdown(eq, 12), '',
                  'Per-value evidence: equivalence_values.csv. Main code files remain byte-identical.', '',
                  '## Judge agreement checks', '',
                  'Spearman correlations only. New VAD n=288 segments and distance n=36 articles pool HIGH/LOW SO. '
                  'The main-experiment references use 9,360 segments / 1,170 articles across human, SO and SIP. These populations differ; the tables are descriptive checks.', '',
                  '### VAD', '', markdown(vad_corr), '', '### Distance dimensions', '', markdown(dist_corr), '',
                  '## Paired results: all 18 IDs', '', markdown(paired18), '',
                  '## Paired results: 17 IDs, excluding DAA_006', '', markdown(paired17), '',
                  '## Direction check against the same 18 human articles', '',
                  'below/above describes the numerical mean. For arousal peak position, below means earlier. '
                  'The requested directions are lower entropy, earlier arousal peak, and higher distance; other rows are provided without a directional criterion. '
                  'True/False records only whether the displayed criterion is met, without an inferential claim.', '', markdown(direction), '',
                  '## Consensus article metrics', '', markdown(articles), '',
                  '## Appendix table draft', '', table['tabF6_thinking.md'].decode().rstrip(), '',
                  '## Generation summary draft', '', generation_md.rstrip(), '',
                  '## Source fingerprints and preservation', '',
                  'SHA-256 hashes below identify every directly read file or a grouped set of raw responses/input texts. '
                  'For groups, the digest is SHA256 of sorted relative-path + NUL + full file SHA256 + newline records. '
                  'source_hashes.json contains every individual full hash and byte count. All direct inputs and pre-existing experiment files are rechecked before publishing. '
                  'Tables are rendered through the frozen-table writer and saved only in this experiment’s analysis/tables/ directory. '
                  'The analysis directory contains the table outputs and source fingerprints.', '', markdown(hashes), '',
                  f'Preservation check: {len(existing)} pre-existing experiment files unchanged; all directly read dependencies unchanged; Git HEAD unchanged. '
                  'No interpretation or substantive conclusion is added.', '']
        artifacts[ANALYSIS / 'summary.md'] = '\n'.join(report).encode()
        artifacts[ANALYSIS / 'source_hashes.json'] = (json.dumps(INPUT_HASHES, ensure_ascii=False, indent=2, sort_keys=True) + '\n').encode()
        assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT) == head
        for rel, digest in existing.items():
            assert sha((ROOT / rel).read_bytes()) == digest, 'Existing experiment file changed: ' + rel
        for rel, info in INPUT_HASHES.items():
            assert sha((ROOT / rel).read_bytes()) == info['sha256'], 'Read dependency changed: ' + rel
        for path in artifacts:
            if ANALYSIS not in path.parents and CONSENSUS not in path.parents:
                raise RuntimeError('Analysis output escaped this experiment')
        for path, data in artifacts.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        print(f'Published/verified {len(artifacts)} new artifacts; 36 consensus rows, 18/17 paired scopes, no API/Git mutations.')
        print(str(ANALYSIS / 'summary.md'))


if __name__ == '__main__':
    main()
