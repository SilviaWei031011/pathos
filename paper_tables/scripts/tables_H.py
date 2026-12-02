"""Appendix H full result tables. Imported by make_tables.py.
The reference-paired tables read the saved paired-test results.
Other tables render the descriptive summaries and within-model SIP comparisons."""
import os, json, math
import numpy as np
import pandas as pd
import tables_reference

MODELS = ['gpt54', 'opus47', 'sonnet46', 'gemini31', 'deepseek', 'qwen3max']
PRETTY = {'gpt54': 'GPT-5.4', 'opus47': 'Opus 4.7', 'sonnet46': 'Sonnet 4.6',
          'gemini31': 'Gemini 3.1 Pro', 'deepseek': 'DeepSeek-V3.2', 'qwen3max': 'Qwen3-Max'}
ID_ARC = {'gpt54': 'gpt54', 'opus47': 'opus47', 'sonnet46': 'sonnet46', 'gemini31': 'gemini31pro', 'deepseek': 'deepseek_v3_2', 'qwen3max': 'qwen3_max'}
ID_ENT = {'gpt54': 'gpt54', 'opus47': 'opus47', 'sonnet46': 'sonnet46', 'gemini31': 'gemini31', 'deepseek': 'deepseek', 'qwen3max': 'qwen3max'}
ID_DIST = {'gpt54': 'gpt54', 'opus47': 'opus47', 'sonnet46': 'sonnet46', 'gemini31': 'gemini31', 'deepseek': 'deepseekchat', 'qwen3max': 'qwen3max'}
ID_PC = {'gpt54': 'gpt54', 'opus47': 'opus47', 'sonnet46': 'sonnet46', 'gemini31': 'gemini31pro', 'deepseek': 'deepseek_v3_2', 'qwen3max': 'qwen3_max'}
ARC = ['variability_V', 'variability_A', 'variability_D', 'peak_position_V', 'peak_position_A', 'peak_position_D']
METRICS = ['emotional_entropy'] + ARC
MNAME = {'emotional_entropy': 'Dominant-emotion entropy', 'variability_V': 'Variability, valence', 'variability_A': 'Variability, arousal',
         'variability_D': 'Variability, dominance', 'peak_position_V': 'Peak position, valence', 'peak_position_A': 'Peak position, arousal',
         'peak_position_D': 'Peak position, dominance'}
DIMS = ['D1_positioning', 'D2_abstraction', 'D3_temporal', 'D4_framing']
DNAME = {'D1_positioning': 'Social/narrative positioning', 'D2_abstraction': 'Concreteness–abstraction', 'D3_temporal': 'Temporal immediacy', 'D4_framing': 'Interpretive framing'}
JUDGES = ['gpt54', 'sonnet46', 'deepseek_v4_pro']
JNAME = {'gpt54': 'GPT-5.4', 'sonnet46': 'Sonnet 4.6', 'deepseek_v4_pro': 'DeepSeek V4 Pro'}
TOPICS = ['CLJ', 'DAA', 'EBF', 'ENV', 'HEA', 'POL', 'SAT', 'SOC', 'UCW']
N_BOOT, SEED = 10000, 20260902


def cohens_d(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    na, nb = len(a), len(b)
    sp = math.sqrt(((na - 1) * a.var(ddof=1) + (nb - 1) * b.var(ddof=1)) / (na + nb - 2))
    return (a.mean() - b.mean()) / sp


def dz(diff):
    diff = np.asarray(diff, float)
    return diff.mean() / diff.std(ddof=1)


def boot_d(a, b, rng):
    a, b = np.asarray(a, float), np.asarray(b, float)
    ia = rng.integers(0, len(a), (N_BOOT, len(a))); ib = rng.integers(0, len(b), (N_BOOT, len(b)))
    A, B = a[ia], b[ib]
    sp = np.sqrt(((len(a) - 1) * A.var(axis=1, ddof=1) + (len(b) - 1) * B.var(axis=1, ddof=1)) / (len(a) + len(b) - 2))
    ds = (A.mean(axis=1) - B.mean(axis=1)) / sp
    return np.percentile(ds, [2.5, 97.5])


def boot_dz(diff, rng):
    diff = np.asarray(diff, float)
    idx = rng.integers(0, len(diff), (N_BOOT, len(diff)))
    D = diff[idx]
    ds = D.mean(axis=1) / D.std(axis=1, ddof=1)
    return np.percentile(ds, [2.5, 97.5])


def fmt_q(q):
    return '< 0.001' if q < 0.001 else f'{q:.3f}'


def load_track1(ROOT):
    arc_full = pd.read_csv(os.path.join(ROOT, 'results/emotion_dynamics/cross_method/article_metrics/K8_full_corpus/emotion_dynamics_article_level_K8.csv'))
    arc_hum = pd.read_csv(os.path.join(ROOT, 'results/emotion_dynamics/cross_method/article_metrics/K8_human_corpus/emotion_dynamics_article_level_K8.csv'))
    ent = pd.read_csv(os.path.join(ROOT, 'results/emotion_dynamics/llm_judge/by_source_headline_K8.csv'))
    ent_by_uid = dict(zip(ent.article_uid, ent.emotional_entropy))
    hum = {m: arc_hum[m].to_numpy(float) for m in ARC}
    hum['emotional_entropy'] = ent[ent.source == 'human'].emotional_entropy.to_numpy(float)
    vals = {}
    for model in MODELS:
        for cond in ['skeleton_only', 'skeleton_plus_sip']:
            rows = arc_full[(arc_full.source == ID_ARC[model]) & (arc_full.condition == cond)].sort_values('article_id')
            d = {m: rows[m].to_numpy(float) for m in ARC}
            d['emotional_entropy'] = np.array([ent_by_uid[f'{ID_ENT[model]}__{cond}__{aid}'] for aid in rows.article_id], float)
            d['_ids'] = rows.article_id.tolist(); d['_topic'] = rows.article_id.str[:3].tolist()
            vals[(model, cond)] = d
    return hum, vals, arc_hum, ent


T1_SOURCES = ['results/emotion_dynamics/cross_method/article_metrics/K8_full_corpus/emotion_dynamics_article_level_K8.csv',
              'results/emotion_dynamics/cross_method/article_metrics/K8_human_corpus/emotion_dynamics_article_level_K8.csv',
              'results/emotion_dynamics/llm_judge/by_source_headline_K8.csv', 'paper_tables/stats.json']


def tabH1(ROOT, write, stats, out, record):
    tables_reference.tabH1_track1_hvsllm(ROOT, out, record)


def tabH2(ROOT, write, stats):
    hum, vals, arc_hum, ent = load_track1(ROOT)
    hum_ent = ent[ent.source == 'human'].copy(); hum_ent['topic'] = hum_ent.article_uid.str.split('__').str[-1].str[:3]
    for m, label, tid, lab in [('emotional_entropy', 'Dominant-emotion entropy', 'tabH2a_entropy_topic', 'tab:entropytopic'),
                               ('peak_position_A', 'Arousal peak position', 'tabH2b_peakA_topic', 'tab:peaktopic')]:
        rows = []
        for tp in TOPICS:
            r = {'Topic': tp}
            if m == 'emotional_entropy':
                hv = hum_ent[hum_ent.topic == tp].emotional_entropy.to_numpy(float)
            else:
                hv = arc_hum[arc_hum.article_id.str[:3] == tp][m].to_numpy(float)
            r['Human'] = f'{hv.mean():.3f}'
            for model in MODELS:
                v = vals[(model, 'skeleton_only')]; mask = np.array([t == tp for t in v['_topic']])
                x = v[m][mask]
                if m == 'emotional_entropy':
                    key = f'{model}|{tp}'
                    if key in stats['entropy_by_topic']:
                        assert abs(x.mean() - stats['entropy_by_topic'][key]) < 0.002, (key, x.mean(), stats['entropy_by_topic'][key])
                r[PRETTY[model]] = f'{x.mean():.3f}'
            rows.append(r)
        df = pd.DataFrame(rows)
        note = ('Skeleton-Only condition; n = 10 articles per cell. Cells are means and support comparison across topics, not per-cell tests (Appendix G.2). ' +
                ('Entropy in bits (range 0–2.75 at K = 8).' if m == 'emotional_entropy' else 'Peak position = argmax segment / 8; smaller = earlier.'))
        tex_caption = None
        if m == 'emotional_entropy':
            tex_caption = (f'{label} by topic and source. ' +
                           note.replace('0–2.75 at K = 8', '0--2.75 at $K = 8$'))
        write(tid, df, f'{label} by topic and source.', lab, colspec='l' + 'r' * 7,
              note=note, star=True, sources=T1_SOURCES, tex_caption=tex_caption)


def tabH3(ROOT, write, stats, out, record):
    tables_reference.tabH3_per_class(ROOT, out, record)


def load_dist(ROOT):
    return pd.read_csv(os.path.join(ROOT, 'results/distance_evaluation/scores/combined_dimensions.csv'))


def tabH4(ROOT, write, stats, out, record):
    tables_reference.tabH4a_dist_models(ROOT, out, record)
    tables_reference.tabH4b_dist_tests(ROOT, out, record)


def tabH5(ROOT, write, stats, out, record):
    hum, vals, _, _ = load_track1(ROOT); rng = np.random.default_rng(SEED)
    S = {(x['metric'], x['model']): x for x in stats['track1_so_vs_sip']}
    rows = []
    for m in METRICS:
        r = {'Metric': MNAME[m]}
        for model in MODELS:
            a, b = vals[(model, 'skeleton_only')], vals[(model, 'skeleton_plus_sip')]
            assert a['_ids'] == b['_ids']
            diff = b[m] - a[m]; z = dz(diff); s = S[(m, model)]; assert abs(z - s['dz']) < 1e-6
            r[PRETTY[model]] = f'{z:+.2f} ({s["q"]:.2f})'
        rows.append(r)
    df = pd.DataFrame(rows)
    note = ('Cells give d_z (SIP minus SO; positive = higher under SIP) with the Benjamini–Hochberg q in parentheses; 90 article pairs per LLM; paired Wilcoxon. '
            f'No test is significant; the smallest raw p is {stats["track1_so_vs_sip_min_raw_p"]:.3f}.')
    write('tabH5a_sip_dynamics', df, 'SIP ablation on the Emotion Dynamics track: paired effect sizes.', 'tab:sipdyn', colspec='l' + 'r' * 6, note=note, star=True, sources=T1_SOURCES)
    dist = load_dist(ROOT)
    tables_reference.tabH5b_sip_distance(ROOT, out, record)
    hm = dist[dist.source == 'human'].groupby('article_id')[DIMS].mean().mean()
    rows = []
    for model in MODELS:
        so = dist[(dist.model == ID_DIST[model]) & (dist.condition == 'skeleton_only')].groupby('article_id')[DIMS].mean().mean()
        sp = dist[(dist.model == ID_DIST[model]) & (dist.condition == 'skeleton_plus_sip')].groupby('article_id')[DIMS].mean().mean()
        r = {'LLM': PRETTY[model]}
        for dd in DIMS:
            r[DNAME[dd]] = f'{100 * (so[dd] - sp[dd]) / (so[dd] - hm[dd]):.0f}%'
        allc = 100 * (so.mean() - sp.mean()) / (so.mean() - hm.mean())
        assert abs(allc / 100 - stats['sip_gap_closure_per_model'][model]) < 0.006, (model, allc, stats['sip_gap_closure_per_model'][model])
        r['All dimensions'] = f'{allc:.0f}%'
        rows.append(r)
    g = stats['sip_gap_closure']
    tot = 100 * (sum(g[dd]['so'] for dd in DIMS) - sum(g[dd]['sip'] for dd in DIMS)) / (sum(g[dd]['so'] for dd in DIMS) - sum(g[dd]['human'] for dd in DIMS))
    rows.append({'LLM': 'All LLMs', **{DNAME[dd]: f'{100 * g[dd]["closure"]:.0f}%' for dd in DIMS}, 'All dimensions': f'{tot:.0f}%'})
    df = pd.DataFrame(rows)
    note = ('Closure = (SO mean − SIP mean) / (SO mean − human mean) on rater-averaged Likert scores; 100% would mean SIP articles reach the human mean.')
    note += ' Gap closed = (SO − SIP) / (SO − human); the pooled shares in Table 2 use the rater-averaged means over 540 Skeleton-Only, 540 SIP and 90 human articles. No Emotion Dynamics paired test is significant (largest |d_z| = 0.30; Table H5a).'
    write('tabH5c_sip_closure', df, 'Share of the human–LLM distance gap closed by the SIP, by model and dimension.', 'tab:sipclosure', colspec='lrrrrr', note=note, star=True,
          sources=['results/distance_evaluation/scores/combined_dimensions.csv', 'paper_tables/stats.json'])


def tabH6(ROOT, write, stats, out, record):
    tables_reference.tabH6_cross_track(ROOT, out, record)
