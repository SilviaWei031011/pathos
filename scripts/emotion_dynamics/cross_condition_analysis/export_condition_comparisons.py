#!/usr/bin/env python3
"""Export condition-scoped Emotion Dynamics comparisons.

Inputs (read-only): the 9,360 K=8 VAD and Ekman-7 consensus segments in
results/emotion_dynamics/llm_judge/. Canonical arc metrics and six-decimal
argmax Shannon entropy are rebuilt for 1,170 articles; the two saved K=8
article-metric files and by_source_headline_K8.csv validate the rebuilt values.
Ekman-7 probabilities are averaged across each article's eight segments.

Methods: each model's SO, SIP, and pooled SO+SIP articles are separately
compared with the same 90 human articles using two-sided Welch tests and
pooled-SD Cohen's d. SIP-minus-SO comparisons pair the 90 article IDs within
each model and use two-sided Wilcoxon tests and Cohen's d_z. BH correction is
applied separately to the 60 VAD/arc/entropy and 42 Ekman-7 tests in each CSV.
Percentile 95% effect-size intervals use 10,000 bootstrap resamples and seed
20260520, with one numpy.default_rng stream reused in table, family, model,
and metric order. Independent samples are resampled separately; paired tests
resample their difference vectors. Helpers are imported from the existing
structural_metrics, by_source_headline, and significance_analysis modules.

Outputs: four 102-row CSVs and README.md under
results/emotion_dynamics/condition_comparisons/. The table order is SO-only,
SIP-only, SO+SIP pooled, then paired SO-versus-SIP. Model order and metric
order follow significance_analysis.LLMS, METRICS, and EKMAN7. CSV round-trip
precision of arc metrics and six-decimal entropy match the canonical writers.

Usage: python3 scripts/emotion_dynamics/cross_condition_analysis/export_condition_comparisons.py
Use --output-dir to write the same results to an isolated directory.
"""
from __future__ import annotations

import argparse
import importlib.util
import io
import warnings
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import scipy
from scipy.stats import ttest_ind, wilcoxon

ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = ROOT / 'results/emotion_dynamics/condition_comparisons'


def module(name, rel):
    """Load a local helper module without invoking its main entry point."""
    path = ROOT / rel
    spec = importlib.util.spec_from_file_location(name, path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


arc = module('condition_arc', 'scripts/emotion_dynamics/core/structural_metrics.py')
ent = module('condition_entropy', 'scripts/emotion_dynamics/llm_judge/by_source_headline.py')
stat = module('condition_significance', 'scripts/emotion_dynamics/cross_condition_analysis/significance_analysis.py')


def track(path):
    """Resolve an explicitly named read-only computation or validation input."""
    return path


def build_articles():
    """Rebuild and validate article values with canonical parsing precision."""
    base=ROOT/'results/emotion_dynamics/llm_judge'
    # Use the same standard pandas parser as the canonical article-level writers.
    vad=pd.read_csv(track(base/'consensus_vad_K8.csv'));eka=pd.read_csv(track(base/'consensus_ekman7_K8.csv'))
    assert len(vad)==len(eka)==9360 and vad.segment_uid.is_unique and eka.segment_uid.is_unique
    assert set(vad.segment_uid)==set(eka.segment_uid)
    assert np.isfinite(vad[['valence','arousal','dominance']].to_numpy()).all()
    assert np.isfinite(eka[stat.EKMAN7].to_numpy()).all()
    reverse={v:k for k,v in stat.SOURCE_REMAP.items()}
    rows=[]
    for uid,g in vad.groupby('article_uid',sort=True):
     g=g.sort_values('segment_idx');e=eka[eka.article_uid==uid].sort_values('segment_idx')
     assert g.segment_idx.tolist()==e.segment_idx.tolist()==list(range(1,9))
     assert g.segment_uid.tolist()==e.segment_uid.tolist()
     scores=arc.compute_article_metrics(*[g[c].astype(float).tolist() for c in ['valence','arousal','dominance']])
     entropy=ent.shannon_entropy_argmax(e[stat.EKMAN7].to_numpy(),7)
     row={'article_uid':uid,'source':reverse.get(str(g.iloc[0].source),str(g.iloc[0].source)),
          'condition':'original' if g.iloc[0].source=='human' else g.iloc[0].condition,
          'article_id':g.iloc[0].original_article_id,**scores,
          'emotional_entropy':float('%.6f'%entropy),'emotional_entropy_unrounded':entropy}
     row.update({'ekman_'+c:float(e[c].mean()) for c in stat.EKMAN7});rows.append(row)
    articles=pd.DataFrame(rows);assert len(articles)==1170 and articles.article_uid.is_unique
    # Canonical significance loader sees arcs after CSV serialization/default parsing;
    # entropy after the canonical six-decimal CSV; Ekman means directly via groupby.
    roundtrip=pd.read_csv(io.StringIO(articles.to_csv(index=False)))
    articles[list(stat.ARC_METRICS)]=roundtrip[list(stat.ARC_METRICS)]
    entropy_csv=pd.DataFrame({'article_uid':articles.article_uid,'emotional_entropy':articles.emotional_entropy})
    entropy_parsed=pd.read_csv(io.StringIO(entropy_csv.to_csv(index=False,float_format='%.6f')))
    articles['emotional_entropy']=entropy_parsed.emotional_entropy
    means=eka.groupby('article_uid',as_index=False)[stat.EKMAN7].mean().set_index('article_uid')
    for c in stat.EKMAN7:articles['ekman_'+c]=articles.article_uid.map(means[c])
    validation=[]
    for folder,source in [('K8_full_corpus','llm'),('K8_human_corpus','human')]:
     p=ROOT/'results/emotion_dynamics/cross_method/article_metrics'/folder/'emotion_dynamics_article_level_K8.csv';old=pd.read_csv(track(p),float_precision='round_trip')
     ix=articles.set_index(['source','condition','article_id'])
     for row in old.to_dict('records'):
      key=(row['source'],row['condition'],row['article_id'])
      for c in stat.ARC_METRICS:
       a,b=row[c],ix.loc[key,c];same=(pd.isna(a) and pd.isna(b)) or abs(a-b)<=1e-9
       validation.append({'saved_path':str(p.relative_to(ROOT)),'article_uid':ix.loc[key,'article_uid'],'field':c,'saved':a,'recomputed':b,'within_1e_9':same})
    p=base/'by_source_headline_K8.csv';old=pd.read_csv(track(p),float_precision='round_trip').set_index('article_uid')
    for row in articles.to_dict('records'):
     a=old.loc[row['article_uid'],'emotional_entropy'];b=row['emotional_entropy']
     validation.append({'saved_path':str(p.relative_to(ROOT)),'article_uid':row['article_uid'],'field':'emotional_entropy','saved':a,'recomputed':b,'within_1e_9':abs(a-b)<=1e-9})
    assert all(x['within_1e_9'] for x in validation)

    return articles, len(validation)


def point_results(articles):
    """Compute the fixed test families without consuming bootstrap randomness."""
    CONFIG=[('human_vs_llm_SO_only','Human vs LLM, skeleton-only condition only',['skeleton_only']),
     ('human_vs_llm_SIP_only','Human vs LLM, skeleton-plus-SIP condition only',['skeleton_plus_sip']),
     ('human_vs_llm_SO_SIP_pooled','Human vs LLM, SO and SIP pooled',['skeleton_only','skeleton_plus_sip']),
     ('SO_vs_SIP_paired','SIP - SO, paired by LLM and original article_id',None)]
    METRICS=stat.METRICS+['ekman_'+x for x in stat.EKMAN7];TABLES={};SAMPLES={};warn=[]
    h=articles[articles.source=='human'];assert len(h)==90
    for name,label,conditions in CONFIG:
     results=[]
     for family,metrics in [('vad_arc_entropy',stat.METRICS),('ekman7_article_mean_probability',['ekman_'+x for x in stat.EKMAN7])]:
      for llm in stat.LLMS:
       frame=articles[articles.source==llm];assert len(frame)==180
       for metric in metrics:
        out=dict(comparison_set=name,comparison=label,metric_family=family,metric=metric,llm=llm)
        if conditions:
         a=frame[frame.condition.isin(conditions)][metric].to_numpy(float);b=h[metric].to_numpy(float)
         a=a[~np.isnan(a)];b=b[~np.isnan(b)]
         test=ttest_ind(a,b,equal_var=False,alternative='two-sided')
         out.update(condition_scope='+'.join(conditions),n_llm=len(a),n_human=len(b),mean_llm=float(a.mean()),mean_human=float(b.mean()),mean_diff=float(a.mean()-b.mean()),statistic=float(test.statistic),df=float(test.df),raw_p=float(test.pvalue),effect_size=stat.cohens_d_independent(a,b))
         SAMPLES[name,llm,metric]=(a,b)
        else:
         so=frame[frame.condition=='skeleton_only'].set_index('article_id');sip=frame[frame.condition=='skeleton_plus_sip'].set_index('article_id')
         assert len(so)==len(sip)==90 and set(so.index)==set(sip.index)
         ids=sorted(so.index);a=so.loc[ids,metric].to_numpy(float);b=sip.loc[ids,metric].to_numpy(float);d=b-a;d=d[~np.isnan(d)]
         with warnings.catch_warnings(record=True) as caught:
          warnings.simplefilter('always');test=wilcoxon(d,zero_method='wilcox',alternative='two-sided')
         warn.extend(str(w.message) for w in caught)
         out.update(pairing_key='llm + original article_id',n_pairs=len(d),mean_so=float(np.nanmean(a)),mean_sip=float(np.nanmean(b)),mean_diff_sip_minus_so=float(d.mean()),statistic=float(test.statistic),df=float('nan'),raw_p=float(test.pvalue),effect_size=stat.cohens_dz_paired(d))
         SAMPLES[name,llm,metric]=(d,)
        results.append(out)
     for family in ['vad_arc_entropy','ekman7_article_mean_probability']:
      idx=[i for i,r in enumerate(results) if r['metric_family']==family];q=stat.bh_fdr([results[i]['raw_p'] for i in idx])
      assert len(idx)==(60 if family=='vad_arc_entropy' else 42)
      for i,v in zip(idx,q):results[i]['fdr_p']=float(v)
     TABLES[name]=pd.DataFrame(results)
    return TABLES, SAMPLES, warn


def add_bootstrap(TABLES, SAMPLES):
    """Append percentile intervals using one stream in fixed traversal order."""
    rng=np.random.default_rng(stat.SEED)
    for name in TABLES:
     frame=TABLES[name]
     lows=[];highs=[]
     for row in frame.itertuples():
      arrays=SAMPLES[name,row.llm,row.metric]
      if len(arrays)==2:lo,hi=stat.bootstrap_ci_independent(*arrays,stat.N_BOOT,rng)
      else:lo,hi=stat.bootstrap_ci_paired(arrays[0],stat.N_BOOT,rng)
      lows.append(lo);highs.append(hi)
     frame['ci_low']=lows;frame['ci_high']=highs


def write_readme(output_dir):
    text = f"""# Emotion Dynamics Condition Comparisons

Generated on {date.today().isoformat()} from the three-judge K=8 consensus.

## Files
- `human_vs_llm_SO_only.csv` — 102 tests.
- `human_vs_llm_SIP_only.csv` — 102 tests.
- `human_vs_llm_SO_SIP_pooled.csv` — 102 tests.
- `SO_vs_SIP_paired.csv` — 102 tests.

## Inputs and methods
- Script: `scripts/emotion_dynamics/cross_condition_analysis/export_condition_comparisons.py`.
- Inputs: `results/emotion_dynamics/llm_judge/consensus_vad_K8.csv` and `consensus_ekman7_K8.csv`, with 9,360 matched segments from 1,170 articles.
- Article arc metrics use the canonical structural-metric functions. Emotional entropy is base-2 Shannon entropy of the eight segment-level Ekman-7 argmax labels, serialized to six decimal places. Ekman-7 class probabilities use the article mean across eight segments.
- Rebuilt arc values and entropy are checked against the two canonical K=8 article-metric CSVs and `llm_judge/by_source_headline_K8.csv` before comparisons.
- SO-only and SIP-only compare each model's 90 articles against the same 90 human articles; SO+SIP pooled compares 180 model articles against those 90 human articles. Independent comparisons use two-sided Welch tests and pooled-SD Cohen's d.
- SO-vs-SIP pairs 90 articles within each model by original article ID; differences are SIP minus SO. Tests use two-sided Wilcoxon signed ranks and Cohen's d_z.
- FDR is Benjamini-Hochberg within each metric family in each CSV: 60 VAD/arc/entropy tests and 42 Ekman-7 tests are corrected separately.
- Effect-size intervals use 10,000 percentile bootstrap resamples (2.5th and 97.5th percentiles), seed `20260520`. Independent groups are resampled separately; paired tests resample differences. One NumPy `default_rng` stream is reused in the listed table order, then metric-family, model, and metric order from `significance_analysis.py`.
- Required SciPy version: `1.13.1`; model identifiers retain the article-metric source-name convention.
"""
    (output_dir / 'README.md').write_text(text, encoding='utf-8')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    if scipy.__version__ != '1.13.1':
        raise RuntimeError('SciPy 1.13.1 is required for the released comparisons.')
    articles, validated = build_articles()
    tables, samples, messages = point_results(articles)
    add_bootstrap(tables, samples)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, frame in tables.items():
        assert len(frame) == 102
        frame.to_csv(args.output_dir / (name + '.csv'), index=False)
        print(f'Wrote {name}.csv ({len(frame)} tests)')
    write_readme(args.output_dir)
    print(f'Validated {len(articles)} articles / {validated} arc-and-entropy values.')
    for message in sorted(set(messages)):
        print(f'Wilcoxon warning: {message}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
