#!/usr/bin/env python3
"""Generate the appendix and main-text tables for PATHOS.

Each table function writes three files into paper_tables/tables/:
  <id>.csv  - the numbers (machine-readable, regenerated from the repo)
  <id>.md   - Markdown rendering of the table
  <id>.tex  - booktabs LaTeX fragment (caption + label included) for final assembly
Run this script with optional table IDs; the default is every TABLES entry.
PATHOS_TABLES_OUT may point to an isolated output directory for verification.
"""
import sys, os, json, re
import pandas as pd
from dateutil import parser as dparser

PAPER = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
ROOT = os.path.dirname(PAPER)
OUT = os.path.abspath(os.environ.get('PATHOS_TABLES_OUT', os.path.join(PAPER, 'tables')))
os.makedirs(OUT, exist_ok=True)

import hashlib, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from texsan import sanitize
import tables_reference
PROV = os.path.join(OUT, '_provenance.json')

def fingerprint(paths):
    """sha256 + size for each source path (file or directory of files)."""
    out = {}
    for rel in paths:
        ap = os.path.join(ROOT, rel)
        files = [ap] if os.path.isfile(ap) else sorted(
            os.path.join(d, f) for d, _, fs in os.walk(ap) for f in fs)
        h = hashlib.sha256()
        n = 0
        for f in files:
            h.update(open(f, 'rb').read()); n += 1
        out[rel] = {'sha256': h.hexdigest()[:16], 'files': n}
    return out

def record_provenance(tid, sources, shape, generator_entry=None):
    prov = json.load(open(PROV)) if os.path.exists(PROV) else {}
    prov[tid] = {'generated_at': datetime.datetime.now().isoformat(timespec='seconds'),
                 'rows_x_cols': list(shape), 'sources': fingerprint(sources)}
    if generator_entry is not None:
        prov[tid]['generator_entry'] = generator_entry
    json.dump(prov, open(PROV, 'w'), indent=1, ensure_ascii=False)

def _cap(s):
    return str(s).replace('&', '\\&').replace('%', '\\%').replace('d_z', '$d_z$').replace('\\_', '_').replace('_', '\\_').replace('$d\\_z$', '$d_z$')

def esc(s):
    return sanitize(str(s).replace('&', '\\&').replace('%', '\\%').replace('_', '\\_')).replace('d\\_z', '$d_z$')

def write(tid, df, caption, label, colspec=None, note=None, star=False, index=False, float_fmt='{:.3f}', sources=(),
          tex_caption=None, placement='t', tabcolsep='3pt', resize=True, trim_empty_last_cell=False,
          generator_entry=None, tex_columns=None, markdown_escape_pipes=False):
    """Write csv/md/tex for a DataFrame and record source fingerprints."""
    if sources:
        record_provenance(tid, list(sources), df.shape, generator_entry=generator_entry)
    if index:
        df = df.reset_index()
    df.to_csv(os.path.join(OUT, tid + '.csv'), index=False)
    # markdown
    def md_cell(value):
        text = str(value)
        return text.replace('|', r'\|') if markdown_escape_pipes else text
    md = ['**' + label + '.** ' + caption, '', '| ' + ' | '.join(md_cell(c) for c in df.columns) + ' |',
          '|' + '|'.join(['---'] * len(df.columns)) + '|']
    for _, r in df.iterrows():
        md.append('| ' + ' | '.join(md_cell(fmt(v, float_fmt)) for v in r.values) + ' |')
    if note:
        md += ['', '*Note.* ' + note]
    open(os.path.join(OUT, tid + '.md'), 'w').write('\n'.join(md) + '\n')
    # tex
    env = 'table*' if star else 'table'
    cs = colspec or ('l' + 'r' * (len(df.columns) - 1))
    tex = ['\\begin{%s}[%s]' % (env, placement), '\\centering', '\\footnotesize',
           '\\setlength{\\tabcolsep}{%s}' % tabcolsep]
    if resize:
        tex.append('\\resizebox{\\linewidth}{!}{%')
    if tex_columns is not None and len(tex_columns) != len(df.columns):
        raise ValueError('LaTeX header override must match the DataFrame columns')
    header = list(tex_columns) if tex_columns is not None else [esc(c) for c in df.columns]
    tex += ['\\begin{tabular}{%s}' % cs, '\\toprule',
           ' & '.join(header) + ' \\\\', '\\midrule']
    for _, r in df.iterrows():
        cells = [esc(fmt(v, float_fmt)) for v in r.values]
        row = ' & '.join(cells)
        if trim_empty_last_cell and not cells[-1]:
            row = row.rstrip()
        tex.append(row + ' \\\\')
    # Explicit LaTeX captions preserve authored references/math while the
    # default path retains the existing Markdown-to-LaTeX conversion.
    rendered_caption = sanitize(tex_caption) if tex_caption is not None else (
        sanitize(_cap(caption)) + (sanitize(' ' + _cap(note)) if note else ''))
    tex += ['\\bottomrule', '\\end{tabular}}' if resize else '\\end{tabular}',
            '\\caption{%s}' % rendered_caption,
            '\\label{%s}' % label, '\\end{%s}' % env]
    open(os.path.join(OUT, tid + '.tex'), 'w').write('\n'.join(tex) + '\n')
    print('wrote', tid, df.shape)

def fmt(v, float_fmt):
    if isinstance(v, float):
        if v != v:
            return ''
        if float(v).is_integer() and abs(v) < 1e6:
            return str(int(v))
        return float_fmt.format(v)
    return str(v)

# ---------------------------------------------------------------- Appendix A
def tabA1_corpus():
    s = pd.read_csv(os.path.join(ROOT, 'data/human_articles/sources.csv'))
    ct = pd.crosstab(s.topic, s.outlet)[['AP', 'BBC', 'The Guardian', 'Reuters']]
    ct.columns = ['AP', 'BBC', 'Guardian', 'Reuters']
    ln = s.groupby('topic').word_count.agg(['min', 'mean', 'max']).round(0).astype(int)
    code = s.groupby('topic').topic_code.first()
    df = pd.DataFrame({'Topic': ct.index, 'Code': code.values,
                       'AP': ct.AP.values, 'BBC': ct.BBC.values, 'Guardian': ct.Guardian.values,
                       'Reuters': ct.Reuters.values, 'n': ct.sum(axis=1).values,
                       'Words (min–max)': [f'{a}–{b}' for a, b in zip(ln['min'], ln['max'])],
                       'Mean words': ln['mean'].values})
    tot = pd.DataFrame([{'Topic': 'All', 'Code': '', 'AP': int(ct.AP.sum()), 'BBC': int(ct.BBC.sum()),
                         'Guardian': int(ct.Guardian.sum()), 'Reuters': int(ct.Reuters.sum()), 'n': int(len(s)),
                         'Words (min–max)': f'{s.word_count.min()}–{s.word_count.max()}',
                         'Mean words': int(round(s.word_count.mean()))}])
    df = pd.concat([df, tot], ignore_index=True)
    dates = [dparser.parse(str(v)).date() for v in s.publication_date]
    recent = [d for d in dates if d.year >= 2025]
    earlier = [(article_id, outlet, date) for article_id, outlet, date
               in zip(s.final_id, s.outlet, dates) if date.year < 2025]
    earlier_ids = [article_id for article_id, _, _ in earlier]
    earlier_dates = [date for _, _, date in earlier]
    observed = (len(dates), len(recent), len(earlier),
                min(recent).strftime('%B %Y'), max(recent).strftime('%B %Y'),
                earlier_ids, {outlet for _, outlet, _ in earlier},
                min(earlier_dates).strftime('%B %Y'), max(earlier_dates).strftime('%B %Y'))
    expected = (90, 83, 7, 'February 2025', 'March 2026',
                ['CLJ_010', 'DAA_007', 'DAA_008', 'DAA_010', 'EBF_010', 'ENV_010', 'SOC_008'], {'BBC', 'Reuters'},
                'March 2011', 'April 2024')
    if observed != expected:
        raise ValueError(f'Table A1 date audit differs from the verified corpus: {observed!r}')
    count_words = {7: 'seven', 83: 'eighty-three'}
    note = ('Article identifiers use the three-letter code plus a running number (e.g., DAA_007). '
            f'{count_words[len(recent)].capitalize()} articles were published between '
            f'{min(recent).strftime("%B %Y")} and {max(recent).strftime("%B %Y")}; '
            f'the other {count_words[len(earlier)]}, from BBC and Reuters ({", ".join(earlier_ids)}), '
            f'between {min(earlier_dates).strftime("%B %Y")} and {max(earlier_dates).strftime("%B %Y")} '
            '(Appendix A.2). Word counts are whitespace-token counts of the article body.')
    write('tabA1_corpus', df,
          'Composition of the human reference corpus: articles per topic and outlet, with body length.',
          'tab:corpus', colspec='llrrrrrrr', note=note, star=True,
          tex_caption=_cap('Composition of the human reference corpus: articles per topic and outlet, with body length. ' + note).replace('Appendix A.2', r'Appendix~\ref{app:A.2}'),
          sources=['data/human_articles/sources.csv'])

def tabA2_schema():
    rows = [
        ('Event Skeleton', 'event_id; topic; headline_event (one-sentence factual summary); date_or_period; primary_location; secondary_locations; core_actors; trigger (proximate cause); key_developments (ordered); institutional_responses; human_impact; unresolved'),
        ('SIP: event summary', 'event_summary (2–4 neutral sentences; not a lede)'),
        ('SIP: reporting materials', 'key_entities (people, organizations, locations with roles); timeline; key_numbers (every figure with context); institutional_statements; affected_people (including interview material); expert_viewpoints; background_facts (only what the event requires); disputes_and_uncertainties'),
        ('SIP: constraints (stored, not rendered)', 'genre = reported journalistic article; factual_boundary = no invented facts beyond what is provided; target_word_count = 700–1,600 envelope (prompts target 800–1,500); excluded_modes = fiction, creative writing, personal essay'),
        ('Deliberately excluded', 'paragraph structure and ordering; sentence phrasing (quotes are paraphrased to content); rhetorical devices and distinctive word choices; emotional framing language; narrative-arc structure; editorial emphasis'),
    ]
    df = pd.DataFrame(rows, columns=['Component', 'Fields'])
    caption = ('Fields of the Event Skeleton and the Shared Information Package (SIP), and what extraction deliberately leaves out. '
               'The constraints block is stored in the SIP file but is not rendered into the generation prompt; the genre, factual-boundary, and length instructions the models receive are those of the prompts in Appendix B.1.')
    write('tabA2_schema', df, caption,
          'tab:schema', colspec='p{0.20\\linewidth}p{0.76\\linewidth}', star=True,
          tex_caption=caption.replace('Appendix B.1', r'Appendix~\ref{app:B.1}'),
          sources=['docs/event_skeleton_template.md', 'docs/shared_information_package_template.md'])

def tabA3_extraction_review():
    d = pd.read_csv(os.path.join(ROOT, 'results/extraction_review/extraction_quality_review_combined.csv'))
    dims = ['noise_contamination', 'factual_fidelity', 'completeness', 'coherence', 'inverted_pyramid']
    names = ['Noise contamination', 'Factual fidelity', 'Completeness', 'Logical coherence', 'Inverted-pyramid alignment']
    rows = []
    for dim, nm in zip(dims, names):
        c, g = d['claude_' + dim], d['gemini_' + dim]
        rows.append({'Dimension': nm, 'Opus 4.6 mean': round(c.mean(), 2), 'Opus 4.6 min': int(c.min()),
                     'Gemini 3.1 Pro mean': round(g.mean(), 2), 'Gemini 3.1 Pro min': int(g.min()),
                     'Both = 5 (n)': int(((c == 5) & (g == 5)).sum())})
    df = pd.DataFrame(rows)
    vc = pd.crosstab(d.claude_verdict, d.gemini_verdict)
    import glob, collections
    fv = collections.Counter(); ja = collections.Counter()
    for f in glob.glob(os.path.join(ROOT, 'results/extraction_review/adjudication_notes/*.json')):
        j = json.load(open(f)); fv[j.get('final_verdict')] += 1; ja[j.get('judge_assessment')] += 1
    n_dis = len(pd.read_csv(os.path.join(ROOT, 'results/extraction_review/extraction_quality_review_disagreements.csv')))
    note = (f'Scores are 1–5 per dimension over the {len(d)} reviewed extractions. '
            '"Both = 5" counts extractions on which both reviewers gave the top score.')
    write('tabA3_extraction_review', df,
          'Dual-reviewer scores on the five extraction-quality dimensions.',
          'tab:extraction', colspec='lrrrrr', note=note, float_fmt='{:.2f}',
          sources=['results/extraction_review/extraction_quality_review_combined.csv',
                   'results/extraction_review/extraction_quality_review_disagreements.csv',
                   'results/extraction_review/adjudication_notes'])


def tabA4_by_outlet():
    """Render the existing outlet summaries; do not recompute their statistics."""
    sources = ['results/robustness/by_outlet/by_outlet_means.csv',
               'results/robustness/by_outlet/llm_so_means.csv']
    human = pd.read_csv(os.path.join(ROOT, sources[0]), float_precision='round_trip')
    llms = pd.read_csv(os.path.join(ROOT, sources[1]), float_precision='round_trip')
    metrics = tables_H.METRICS + tables_H.DIMS
    groups = [('Human all', 90, 'Human all (n = 90)'), ('AP', 37, 'AP (37)'),
              ('BBC', 26, 'BBC (26)'), ('The Guardian', 22, 'Guardian (22)')]
    expected_human = {(group, metric) for group, _, _ in groups for metric in metrics}
    expected_llms = {(model, metric) for model in tables_H.MODELS for metric in metrics}
    if (len(human) != len(expected_human) or human.duplicated(['group', 'metric']).any()
            or set(zip(human.group, human.metric)) != expected_human):
        raise ValueError('A4 human summary must contain each of four groups and eleven metrics once')
    if (len(llms) != len(expected_llms) or llms.duplicated(['model', 'metric']).any()
            or set(zip(llms.model, llms.metric)) != expected_llms
            or not llms.condition.eq('skeleton_only').all() or not llms.n.eq(90).all()):
        raise ValueError('A4 LLM summary must contain six SO models with eleven metrics and n=90')
    hm, lm = human.set_index(['group', 'metric']), llms.set_index(['model', 'metric'])
    labels = dict(tables_H.MNAME, **tables_H.DNAME)
    rows = []
    for metric in metrics:
        row = {'Metric': labels[metric]}
        for group, n, column in groups:
            values = hm.loc[(group, metric)]
            if values['n'] != n:
                raise ValueError(f'A4 {group}/{metric}: expected n={n}, found {values["n"]}')
            row[column] = f'{values["mean"]:.2f} [{values.ci_low:.2f}, {values.ci_high:.2f}]'
        for model in tables_H.MODELS:
            row[tables_H.PRETTY[model]] = f'{lm.loc[(model, metric), "mean"]:.2f}'
        rows.append(row)
    caption = ('Human reference by outlet. Means of the seven emotion-dynamics metrics and four reader-distance dimensions '
               'for all 90 human articles and for the AP, BBC, and Guardian subsets (the five Reuters articles enter only '
               'the all-corpus mean), with 95% percentile bootstrap intervals from 10,000 article-level resamples, beside '
               'the Skeleton-Only mean of each LLM (Tables H1 and H4a). Descriptive only; no between-outlet tests.')
    tex_caption = caption.replace('%', r'\%').replace(
        'Tables H1 and H4a', r'Tables~\ref{tab:track1} and \ref{tab:distmodels}')
    write('tabA4_by_outlet', pd.DataFrame(rows), caption, 'tab:byoutlet',
          colspec='l' + 'r' * 10, star=True, tex_caption=tex_caption,
          generator_entry='make_tables.py tabA4_by_outlet',
          sources=sources + ['paper_tables/scripts/make_tables.py',
                             'paper_tables/scripts/tables_H.py',
                             'paper_tables/scripts/texsan.py'])


def tabA5_same_event():
    tables_reference.tabA5_same_event(ROOT, OUT, record_provenance)


def tabA6_daa_subsets():
    """Format the saved arousal-peak subset means; preserve the existing subsets."""
    import math
    source = 'results/robustness/same_event/daa_subsets/peak_position_A.csv'
    summary = pd.read_csv(os.path.join(ROOT, source), float_precision='round_trip')
    subsets = [('DAA all', 'All (10)', 10), ('Remove duplicates', 'Without duplicates (9)', 9),
               ('Remove older articles', 'Without pre-2025 (7)', 7), ('Remove both', 'Without both (6)', 6)]
    if (len(summary) != 4 or summary.subset.duplicated().any()
            or set(summary.subset) != {old for old, _, _ in subsets}):
        raise ValueError('A6 requires exactly the four existing DAA subsets')
    summary = summary.set_index('subset')
    model_columns = [tables_H.PRETTY[model] for model in tables_H.MODELS]
    columns = ['Subset', 'n', 'Human'] + model_columns + ['Human above (of 6)']
    rows = []
    for old, label, expected_n in subsets:
        row = summary.loc[old]
        if row['n'] != expected_n or row.human_above_llms != 6:
            raise ValueError(f'A6 {old}: sample size or direction count changed')
        values = [row[column] for column in ['Human'] + model_columns]
        if not all(math.isfinite(value) for value in values):
            raise ValueError('A6 means must be finite')
        rows.append([label, expected_n] + [f'{value:.3f}' for value in values] + [int(row.human_above_llms)])
    caption = ('Arousal peak position on Disasters and Accidents after removing the same-event duplicates, '
               'the three pre-2025 articles, or both. Means over the retained reference articles for the human '
               "articles and each LLM's Skeleton-Only articles on the same reference articles; descriptive only.")
    write('tabA6_daa_subsets', pd.DataFrame(rows, columns=columns), caption, 'tab:daasubsets',
          colspec='l' + 'r' * 9, star=True,
          sources=[source, 'paper_tables/scripts/make_tables.py',
                   'paper_tables/scripts/tables_H.py', 'paper_tables/scripts/texsan.py'],
          generator_entry='make_tables.py tabA6_daa_subsets')


# ---------------------------------------------------------------- Appendix B
MODEL_ORDER = ['gpt54', 'gemini31', 'deepseek', 'sonnet46', 'opus47', 'qwen3max']
MODEL_NAME = {'gpt54': 'GPT-5.4', 'gemini31': 'Gemini 3.1 Pro', 'deepseek': 'DeepSeek-V3.2',
              'sonnet46': 'Claude Sonnet 4.6', 'opus47': 'Claude Opus 4.7', 'qwen3max': 'Qwen3-Max'}

def tabB1_models():
    rows = [
        ('GPT-5.4', 'OpenAI (Chat Completions API)', 'gpt-5.4', '0.7', '2,500',
         'reasoning_effort not set; documented default for this model is none (no reasoning)', ''),
        ('Gemini 3.1 Pro', 'Google (Vertex AI)', 'gemini-3.1-pro-preview', '0.7', '8,192',
         'no thinking configuration; thinking is on by default at thinking_level HIGH and cannot be turned off for this model', ''),
        ('DeepSeek-V3.2', 'DeepSeek (OpenAI-compatible API)', 'deepseek-chat', '0.7', '4,096',
         'deepseek-chat is the non-thinking mode of V3.2; no thinking parameter set',
         'rolling alias; all calls on 16 Apr 2026, when it resolved to V3.2'),
        ('Claude Sonnet 4.6', 'Anthropic (Messages API)', 'claude-sonnet-4-6', '0.7', '4,096',
         'no thinking parameter; thinking off by default', ''),
        ('Claude Opus 4.7', 'Anthropic (Messages API)', 'claude-opus-4-7', 'provider default', '4,096',
         'no thinking parameter; thinking off by default', 'API rejects temperature, top_p, top_k'),
        ('Qwen3-Max', 'Alibaba Cloud (DashScope, OpenAI-compatible)', 'qwen3-max-2026-01-23', '0.7', '4,096',
         'enable_thinking = False, set explicitly; also the documented default', 'dated snapshot'),
    ]
    df = pd.DataFrame(rows, columns=['Model', 'Provider (endpoint)', 'API identifier', 'Temp.', 'Max output tokens',
                                    'Reasoning / thinking', 'Notes'])
    write('tabB1_models', df,
          'Generation models: provider endpoint, exact API identifier, decoding parameters, and reasoning configuration. '
          'Main-corpus generation calls were made between 21 March and 25 April 2026 with the shared system prompt and condition-specific user '
          "prompt of Appendix B.1. The reasoning column states what each request sent and the provider's documented default for that endpoint.",
          'tab:models', colspec=(r'lp{0.12\linewidth}p{0.12\linewidth}'
                                r'>{\centering\arraybackslash}p{0.07\linewidth}'
                                r'>{\centering\arraybackslash}p{0.06\linewidth}'
                                r'p{0.225\linewidth}p{0.135\linewidth}'),
          star=True, placement='tp', tabcolsep='4pt', resize=False, trim_empty_last_cell=True,
          sources=['scripts/generation/run_generation.py', 'paper_tables/scripts/make_tables.py', 'prompts/generation/system_prompt.md'])

def tabB2_length():
    s = pd.read_csv(os.path.join(ROOT, 'results/generation_evaluation/aggregates/paragraph_structure_summary.csv'))
    import glob
    rows = []
    for m in MODEL_ORDER:
        for cond, lab in [('skeleton_only', 'SO'), ('skeleton_plus_sip', 'SIP')]:
            r = s[(s.model == m) & (s.condition == cond)].iloc[0]
            wc = [len(open(f).read().split()) for f in glob.glob(os.path.join(ROOT, f'data/generations/{cond}/{m}/*.txt'))]
            assert len(wc) == 90 and abs(sum(wc)/90 - r.mean_word_count) < 0.6, (m, cond, sum(wc)/90, r.mean_word_count)
            rows.append({'Model': MODEL_NAME[m] if lab == 'SO' else '', 'Condition': lab,
                         'Words': int(round(r.mean_word_count)), 'Range': f'{min(wc)}–{max(wc)}',
                         'Paragraphs': f'{r.mean_paragraph_count:.1f}', 'Sentences': f'{r.mean_sentence_count:.1f}'})
    h = s[s.source_kind == 'human'].iloc[0]
    hs = pd.read_csv(os.path.join(ROOT, 'data/human_articles/sources.csv'))
    rows.append({'Model': 'Human reference', 'Condition': '—', 'Words': int(round(h.mean_word_count)),
                 'Range': f'{hs.word_count.min()}–{hs.word_count.max()}',
                 'Paragraphs': f'{h.mean_paragraph_count:.1f}', 'Sentences': f'{h.mean_sentence_count:.1f}'})
    df = pd.DataFrame(rows)
    note = ('n = 90 articles per row. Words are whitespace tokens; all 1,080 generated articles fall inside the 800–1,500-word target. '
            'Paragraphs are newline-separated blocks, the native unit of LLM output; human paragraphs follow the cleaned source structure.')
    write('tabB2_length', df, 'Mean length and structure of generated articles by model and condition, with the human reference.',
          'tab:length', colspec='llrlrr', note=note, float_fmt='{:.1f}',
          sources=['results/generation_evaluation/aggregates/paragraph_structure_summary.csv', 'data/generations'])

def tabB3_audit():
    tables_reference.tabB3_audit(ROOT, OUT, record_provenance)


def tabB4_generation_record():
    source = 'results/robustness/compliance_record/generation_record.csv'
    data = pd.read_csv(os.path.join(ROOT, source), keep_default_na=False).set_index('model')
    models = [('gpt54', 'GPT-5.4'), ('gemini31', 'Gemini 3.1 Pro'),
              ('deepseek', 'DeepSeek-V3.2'), ('opus47', 'Claude Opus 4.7'),
              ('sonnet46', 'Claude Sonnet 4.6'), ('qwen3max', 'Qwen3-Max')]
    rows = []
    for key, name in models:
        row = data.loc[key]
        failures = int(row['first_pass_api_failures'])
        failure_type = row['first_pass_failure_types'].replace(' (HTTP 429)', '')
        rows.append([name, int(row['first_pass_calls_logged']),
                     f'{failures} ({failure_type})' if failures else '0',
                     int(row['first_drafts_below_800']), int(row['first_drafts_above_1500']),
                     f"{int(row['retained_not_first_draft'])} ({int(row['retained_regenerated_for_length'])})",
                     int(row['final_out_of_range'])])
    columns = ['Model', 'First-pass calls logged', 'Failed calls (type)',
               'First drafts $<$ 800 words', 'First drafts $>$ 1,500 words',
               'Retained articles that are not first drafts (regenerated for length)',
               'Final out of range']
    out = pd.DataFrame(rows, columns=columns)
    caption = 'Generation record of the 1,080 retained articles, from the run logs. First-pass calls exclude 24 articles, eight each for GPT-5.4, Gemini 3.1 Pro, and DeepSeek-V3.2, that existed before run logging began. DeepSeek-V3.2 regeneration covered both conditions of an affected reference article, and 25 distinct DeepSeek-V3.2 articles were below the floor at some point before an in-range draft was accepted. The final successful call of six further articles, four regenerated drafts and two first drafts obtained after an API error, was not logged.'
    write('tabB4_generation_record', out, caption, 'tab:genrecord',
          colspec='lllp{0.10\\linewidth}p{0.10\\linewidth}p{0.18\\linewidth}p{0.08\\linewidth}',
          star=True, sources=[source])


def tabB5_model_sizes():
    source = 'results/robustness/compute_footprint/model_sizes.csv'
    data = pd.read_csv(os.path.join(ROOT, source), keep_default_na=False)
    roles = [
        'extraction; generation; emotion rating; distance rating; supplementary generation/scoring',
        'generation; corpus cleaning; extraction review; generation review; thinking-setting experiment',
        'generation',
        'emotion rating; distance rating; supplementary scoring',
        'generation; corpus cleaning; emotion rating; distance rating; supplementary scoring',
        'generation; early exploratory scoring, superseded',
        'extraction review; adjudication; generation review',
        'generation; repeated-generation experiment',
        'cross-method emotion classifier', 'cross-method emotion classifier',
    ]
    documents = ['OpenAI model page', 'Gemini model cards', 'DeepSeek V3.2 model card',
                 'DeepSeek V4 Pro model page', 'Anthropic transparency page',
                 'Anthropic transparency page', 'Anthropic transparency page',
                 'Alibaba announcement', 'Hugging Face configuration', 'Hugging Face configuration']
    rows = []
    for i, row in data.iterrows():
        if row['model'] == 'DeepSeek-V3.2':
            parameters = f"{int(row['total_parameters']) / 1e9:g}B total, {int(row['activated_parameters']) / 1e9:g}B activated"
        elif row['model'] == 'DeepSeek V4 Pro':
            parameters = f"{int(row['total_parameters']) / 1e12:g}T total, {int(row['activated_parameters']) / 1e9:g}B activated"
        elif row['model'].startswith('Qwen3-Max'):
            parameters = row['total_parameters'] + '; activated count not stated'
        elif row['access'] == 'local CPU':
            parameters = f"{int(row['total_parameters']):,}"
        else:
            parameters = 'not stated in the documentation consulted'
        rows.append([row['model'], roles[i], row['access'].replace(' (partly via OpenRouter)', ', partly via OpenRouter'), parameters, documents[i]])
    out = pd.DataFrame(rows, columns=['Model', 'Role in this work', 'Access', 'Parameters', 'Documentation consulted'])
    caption = ('Parameter counts of the models used in this work. Counts for the two classifiers are exact architecture counts derived from the official configuration files at the recorded revisions and include the embedding parameters and the classification head; the DeBERTa backbone alone is about 44M. Mixture-of-experts models report provider-stated rounded totals and activated counts, which are not interchangeable. "Not stated" means that the documentation consulted for this audit does not give a parameter count. Documentation consulted: ')
    urls = [url.strip() for value in data['official_source'] for url in value.split(';')]
    write('tabB5_model_sizes', out, caption + '; '.join(urls) + '.', 'tab:modelsizes',
          colspec=''.join(r'>{\raggedright\arraybackslash}p{%s\linewidth}' % w for w in ('0.19', '0.26', '0.12', '0.17', '0.16')),
          tex_caption=caption + '; '.join(r'\url{' + url + '}' for url in urls) + '.',
          star=True, placement='tp', tabcolsep='4pt', resize=False, sources=[source],
          generator_entry='make_tables.py:tabB5_model_sizes')


def tabB6_stage_resources():
    source = 'results/robustness/compute_footprint/stage_resources.csv'
    data = pd.read_csv(os.path.join(ROOT, source), keep_default_na=False)
    calls = [
        '172 + 16 extraction starts; 43 re-extraction attempts; 181 retained cleaning judgments',
        '90 review starts / same 90 responses; 86 historical reviews; 21 adjudications; 18 September re-review calls',
        '1,232 logged-attempt lower bound; 1,080 final articles; 671 content-evidence records',
        'September: 252 successful calls (258 records); November: 1,437 successful calls (1,477 records); historical: 2,520 retained responses',
        '58,320 successful task calls / 58,986 records; 60,090 physical-attempt lower bound',
        'Original: 7,030 records / 7,017 ok; July third judge: 3,536 / 3,510 ok; September refresh: 421 / 405 success',
        '6,308 successful task calls / 6,310 records',
        '10,368 emotion scoring successes; 1,944 distance scoring successes; 284 generation records (273 with usage)',
        '719 distance-pilot records; 2,759 April exploratory scoring records',
        'Local inference, reused results, statistical runs; complete run count not recorded',
    ]
    bases = [
        'Starts include failures, exclude skips; cleaning judgments are outputs, not calls. Do not add units.',
        'Starts and retained responses overlap; historical counts are outputs; September is a separate call cohort.',
        'Logged attempts are a request lower bound; outputs and content evidence overlap calls. Unmatched final responses are inferred, not directly logged.',
        'September and November calls and historical outputs differ in basis and scope; do not add.',
        'One segment-task-rater response per call; 9,360 segments are not requests. Includes rescoring, failures and logged retries.',
        'One complete 12-item questionnaire per call; ledger status counts; legacy repairs are not new logged calls.',
        'K=16 and stability samples, including partial refreshes; each repeat and task is a separate call.',
        'Separate scoring and generation units; generation includes rejected content; reused analyses issue no calls.',
        'Includes failures and superseded scoring; not additional final articles.',
        'No API token unit; recorded timings in local_runs.csv; reused results issue no calls.',
    ]
    # Format the released cohort counts with thousands separators.
    calls[3] = re.sub(r'\d+', lambda match: f'{int(match.group()):,}', str(data.iloc[3]['calls_or_outputs']))
    rows = []
    for i, row in data.iterrows():
        tokens = [f'{int(row[col]) / 1e6:.2f}' if row[col] else '—' for col in ('recorded_tokens', 'estimated_tokens')]
        rows.append([row['stage'], *tokens, calls[i], bases[i]])
    recorded = sum(int(v) for v in data['recorded_tokens'] if v)
    estimated = sum(int(v) for v in data['estimated_tokens'] if v)
    rows.append(['Total', f'{recorded / 1e6:.2f}', f'{estimated / 1e6:.2f}',
                 f'documented and reconstructable subtotal {(recorded + estimated) / 1e6:.2f}M', ''])
    out = pd.DataFrame(rows, columns=['Stage', 'Recorded tokens (M)', 'Estimated tokens (M)', 'Calls or outputs', 'Basis'])
    caption = 'Resource use by stage, in millions of tokens. Recorded values are provider-returned usage summed from the call ledgers; estimated values are reconstructed from saved inputs and outputs, calibrated on recorded usage of the same model and task and tokenized offline, and are not billing records. Counts follow the unit of each stage: a segment-task-rater response is one call (the 9,360 segments are not 9,360 requests), a complete 12-item questionnaire is one call, and analyses that reuse saved scores issue no calls. Attempt counts marked as lower bounds include logged retries but not SDK-internal retries. Totals are computed before rounding. The subtotal is not a complete project total.'
    write('tabB6_stage_resources', out, caption, 'tab:stageresources',
          colspec=''.join(r'>{\raggedright\arraybackslash}p{%s\linewidth}' % w for w in ('0.185', '0.105', '0.105', '0.255', '0.25')),
          star=True, placement='tp', tabcolsep='4pt', resize=False, sources=[source],
          generator_entry='make_tables.py:tabB6_stage_resources')


# ---------------------------------------------------------------- Appendix C
def tabC1_segmentation_example():
    import re
    segs = []
    for line in open(os.path.join(ROOT, 'paper_tables/inputs/segment_texts_C1.jsonl')):
        j = json.loads(line)
        if j['article_id'] == 'DAA_007' and j['source'] == 'sonnet46' and j['condition'] == 'skeleton_plus_sip':
            segs.append(j)
    segs.sort(key=lambda x: x['segment_idx'])
    rows = []
    for s in segs:
        txt = s['segment_text'].strip()
        first = re.split(r'(?<=[.!?])\s', txt.lstrip('# ').split('\n')[-1] if txt.startswith('#') and s['segment_idx'] == 1 else txt)[0]
        words = first.split()
        opening = ' '.join(words[:14]) + (' …' if len(words) > 14 else '')
        rows.append({'Segment': s['segment_idx'], 'Words': len(txt.split()),
                     'Sentences': len(re.findall(r'[.!?]["”’)]?(\s|$)', txt)),
                     'Opening sentence (truncated)': opening})
    df = pd.DataFrame(rows)
    tot = sum(r['Words'] for r in rows)
    note = (f'Article DAA\\_007, Claude Sonnet 4.6, Skeleton-Plus-SIP condition ({tot} words, the Case A article of §5.6). '
            'Segment 1 begins with the article headline. Boundaries fall on sentence ends nearest to k·N/8 words.')
    write('tabC1_segmentation_example', df, 'Example of sentence-aware segmentation at K = 8.',
          'tab:segexample', colspec='rrrp{0.62\\linewidth}', note=note, star=True,
          sources=['paper_tables/inputs/segment_texts_C1.jsonl'])

def tabC2_goemotions():
    rows = [('anger', 'anger, annoyance, disapproval', 3), ('disgust', 'disgust', 1), ('fear', 'fear, nervousness', 2),
            ('joy', 'admiration, amusement, approval, caring, desire, excitement, gratitude, joy, love, optimism, pride, relief', 12),
            ('sadness', 'disappointment, embarrassment, grief, remorse, sadness', 5),
            ('surprise', 'confusion, curiosity, realization, surprise', 4), ('neutral', 'neutral', 1)]
    df = pd.DataFrame(rows, columns=['Ekman-7 category', 'GoEmotions constituents', 'n'])
    note = ('The same mapping appears verbatim in the Ekman-7 rater prompt and is used to aggregate the 28-class BERT classifiers of Appendix F to seven categories (3+1+2+12+5+4+1 = 28).')
    write('tabC2_goemotions', df, 'Ekman-7 categories and their GoEmotions constituents (Demszky et al., 2020).',
          'tab:goemotions', colspec='lp{0.6\\linewidth}r', note=note,
          sources=['prompts/emotion_dynamics/ekman7_prompt.md'])

def tabC3_irr():
    irr = pd.read_csv(os.path.join(ROOT, 'results/emotion_dynamics/llm_judge/irr_K8.csv'))
    irr = irr[irr.subset == 'all']
    icc = pd.read_csv(os.path.join(ROOT, 'results/emotion_dynamics/llm_judge/irr_K8_three_judge_overall.csv'))
    dims = [('vad', 'valence', 'Valence'), ('vad', 'arousal', 'Arousal'), ('vad', 'dominance', 'Dominance'),
            ('ekman7', 'anger', 'Anger'), ('ekman7', 'disgust', 'Disgust'), ('ekman7', 'fear', 'Fear'), ('ekman7', 'joy', 'Joy'),
            ('ekman7', 'sadness', 'Sadness'), ('ekman7', 'surprise', 'Surprise'), ('ekman7', 'neutral', 'Neutral')]
    pairs = [('gpt54__sonnet46', 'GPT × Sonnet'), ('gpt54__deepseek_v4_pro', 'GPT × DeepSeek'), ('sonnet46__deepseek_v4_pro', 'Sonnet × DeepSeek')]
    rows = []
    for task, dim, name in dims:
        r = {'Dimension': name}
        for key, lab in pairs:
            x = irr[(irr.task == task) & (irr.dimension == dim) & (irr.judge_pair == key)].iloc[0]
            r['ρ ' + lab] = f'{x.spearman_rho:.3f}'
        y = icc[(icc.task == task) & (icc.dimension == dim)].iloc[0]
        r['ICC(2,1)'] = f'{y.icc21_single_judge:.3f}'; r['ICC(2,k)'] = f'{y.icc2k_average_judges:.3f}'
        rows.append(r)
    df = pd.DataFrame(rows)
    note = ('n = 9,360 segments (1,170 articles × 8). ρ = pairwise Spearman correlation of per-segment scores; ICC(2,1) = reliability of a single rater, '
            'ICC(2,k) = reliability of the three-rater mean, which is the consensus score used throughout.')
    write('tabC3_irr', df, 'Inter-rater agreement on the Emotion Dynamics track at K = 8.',
          'tab:irr', colspec='lrrrrr', note=note,
          sources=['results/emotion_dynamics/llm_judge/irr_K8.csv', 'results/emotion_dynamics/llm_judge/irr_K8_three_judge_overall.csv'])


def tabC4_raters():
    rows = [
        ('GPT-5.4', 'Emotion Dynamics', 'OpenAI Responses API', 'gpt-5.4 (returned gpt-5.4-2026-03-05)', 'reasoning off; temperature not exposed; maximum output tokens: 512', 'May and September 2026'),
        ('', 'Reader Emotional Distance', 'OpenAI Chat Completions API', 'gpt-5.4', 'temperature 0; 3 runs per article', 'May and September 2026'),
        ('Claude Sonnet 4.6', 'Emotion Dynamics', 'Anthropic API (22% of calls via an OpenRouter endpoint to the same model)', 'claude-sonnet-4-6', 'temperature 0; maximum output tokens: 512', 'May and September 2026'),
        ('', 'Reader Emotional Distance', 'Anthropic API (4% of calls via an OpenRouter endpoint to the same model)', 'claude-sonnet-4-6', 'temperature 0; 3 runs per article', 'May and September 2026'),
        ('DeepSeek V4 Pro', 'Emotion Dynamics', 'DeepSeek API', 'deepseek-v4-pro', 'temperature 0; thinking off; maximum output tokens: 512', 'July and September 2026'),
        ('', 'Reader Emotional Distance', 'DeepSeek API', 'deepseek-v4-pro', 'temperature 0; thinking off; 3 runs per article', 'July and September 2026'),
    ]
    df = pd.DataFrame(rows, columns=['Rater', 'Track', 'Endpoint', 'Model identifier', 'Settings', 'Accessed'])
    write('tabC4_raters', df, 'The three LLM raters: endpoint, exact model identifier, decoding settings, and access period, by track.',
          'tab:raters', colspec='llp{0.2\\linewidth}lp{0.22\\linewidth}l', star=True,
          sources=['scripts/emotion_dynamics/llm_judge/utils/api_clients.py', 'scripts/distance_evaluation/judge_lib.py',
                   'scripts/distance_evaluation/run_deepseek_v4_distance.py', 'results/distance_evaluation/metadata.json', 'docs/emotion_dynamics_methodology.md'])


# ---------------------------------------------------------------- Appendix D
DIST_DIMS = {'D1': ('D1_positioning', 'Social/narrative positioning', ['Q1', 'Q2', 'Q3']),
             'D2': ('D2_abstraction', 'Concreteness–abstraction', ['Q4', 'Q5', 'Q6']),
             'D3': ('D3_temporal', 'Temporal immediacy', ['Q7', 'Q8', 'Q9']),
             'D4': ('D4_framing', 'Interpretive framing', ['Q10', 'Q11', 'Q12'])}
REV_ITEMS = ['Q2', 'Q4', 'Q7', 'Q11']
DIST_JUDGES = [('gpt54', 'GPT-5.4'), ('sonnet46', 'Sonnet 4.6'), ('deepseek_v4_pro', 'DeepSeek V4 Pro')]

def tabD1_scale():
    s = json.load(open(os.path.join(ROOT, 'prompts/distance_evaluation/scale_items.json')))
    prov = {'Q1': 'new', 'Q2': 'adapted: NES item NP4 (Busselle & Bilandzic, 2009)', 'Q3': 'new',
            'Q4': 'adapted: TS item 1 (Green & Brock, 2000)', 'Q5': 'new', 'Q6': 'new',
            'Q7': 'adapted: temporal-distance items (Spence et al., 2012)', 'Q8': 'new', 'Q9': 'new',
            'Q10': 'new', 'Q11': 'new', 'Q12': 'adapted: TS item 8 (Green & Brock, 2000)'}
    rows = []
    for dk, (key, name, qs) in DIST_DIMS.items():
        items = s['dimensions'][key]['items']
        for q in qs:
            rows.append({'Item': q, 'Dim.': dk, 'Statement': items[q]['text'],
                         'Key': 'R' if items[q]['direction'] == 'reverse' else '+', 'Source': prov[q]})
    df = pd.DataFrame(rows)
    note = ('D1 = social/narrative positioning, D2 = concreteness–abstraction, D3 = temporal immediacy, D4 = interpretive framing. '
            'Key: + = higher rating means greater distance; R = reverse-keyed, transformed as 6 − x before aggregation. '
            'NES = Narrative Engagement Scale; TS = Transportation Scale.')
    write('tabD1_scale', df, 'The 12-item reader emotional distance scale, with keying and item provenance.',
          'tab:scale', colspec='llp{0.52\\linewidth}cp{0.2\\linewidth}', note=note, star=True,
          sources=['prompts/distance_evaluation/scale_items.json'])

def _dist_wide():
    d = pd.read_csv(os.path.join(ROOT, 'results/distance_evaluation/scores/combined_dimensions.csv'))
    return d

def tabD2_dist_agreement():
    import re
    d = _dist_wide()
    md = open(os.path.join(ROOT, 'results/distance_evaluation/quality/final_quality_report.md')).read()
    # within-rater ICC from the released quality report (section 4)
    icc = {}
    sec = md.split('## 4. Intra-judge ICC(2,1)')[1].split('## 5.')[0]
    for line in sec.split('\n'):
        m = re.match(r'\|\s*(gpt54|sonnet46|deepseek_v4_pro)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|', line)
        if m:
            icc[m.group(1)] = [float(m.group(i)) for i in range(2, 6)]
    rows = []
    for di, (dk, (key, name, qs)) in enumerate(DIST_DIMS.items()):
        w = d.pivot(index='article_id', columns='judge', values=key)
        r = {'Dimension': name}
        for a, b, lab in [('gpt54', 'sonnet46', 'GPT × Sonnet'), ('gpt54', 'deepseek_v4_pro', 'GPT × DeepSeek'), ('sonnet46', 'deepseek_v4_pro', 'Sonnet × DeepSeek')]:
            r['r ' + lab] = f'{w[a].corr(w[b]):.3f}'
        for j, lab in DIST_JUDGES:
            r['ICC ' + lab] = f'{icc[j][di]:.3f}'
        rows.append(r)
    df = pd.DataFrame(rows)
    note = ('n = 1,170 articles. r = Pearson correlation between two raters\' dimension scores (per-item median of three runs, reverse-keyed items transformed, mean of three items). '
            'ICC = within-rater ICC(2,1) across the three runs, at the dimension level.')
    write('tabD2_dist_agreement', df, 'Inter-rater and within-rater agreement on the Reader Emotional Distance track.',
          'tab:irrdist', colspec='lrrrrrr', note=note, star=True,
          sources=['results/distance_evaluation/scores/combined_dimensions.csv', 'results/distance_evaluation/quality/final_quality_report.md'])

def tabD3_psychometrics():
    import numpy as np
    def alpha(X):
        X = np.asarray(X, float); k = X.shape[1]
        return k / (k - 1) * (1 - X.var(axis=0, ddof=1).sum() / X.sum(axis=1).var(ddof=1))
    frames = {}
    for j, _ in DIST_JUDGES:
        f = pd.read_csv(os.path.join(ROOT, f'results/distance_evaluation/scores/{j}_items_median.csv')).set_index('article_id')
        for q in REV_ITEMS:
            f[q] = 6 - f[q]
        frames[j] = f
    allq = [q for _, (_, _, qs) in DIST_DIMS.items() for q in qs]
    avg = sum(frames[j][allq] for j in frames) / 3
    src = frames['gpt54']['source']
    rows = []
    for dk, (key, name, qs) in DIST_DIMS.items():
        r = {'Dimension': name}
        for j, lab in DIST_JUDGES:
            r['α ' + lab] = f'{alpha(frames[j][qs]):.2f}'
        r['α rater mean (all)'] = f'{alpha(avg[qs]):.2f}'
        r['α rater mean (human)'] = f'{alpha(avg.loc[src == "human", qs]):.2f}'
        rows.append(r)
    # inter-dimension correlations on rater-mean dimension scores
    d = _dist_wide()
    dimcols = [v[0] for v in DIST_DIMS.values()]
    m = d.groupby('article_id')[dimcols].mean()
    C = m.corr()
    for i, (dk, (key, name, qs)) in enumerate(DIST_DIMS.items()):
        rows[i].update({'r D1': f'{C.loc[key, "D1_positioning"]:.2f}', 'r D2': f'{C.loc[key, "D2_abstraction"]:.2f}',
                        'r D3': f'{C.loc[key, "D3_temporal"]:.2f}', 'r D4': f'{C.loc[key, "D4_framing"]:.2f}'})
    df = pd.DataFrame(rows)
    note = ('α = Cronbach\'s alpha over the three items of a dimension, computed on per-article item scores (per-item median of three runs, reverse-keyed items transformed); '
            '"rater mean" uses the three raters\' averaged item scores, over all 1,170 articles or the 90 human articles. '
            'r = Pearson correlation between dimension scores averaged over raters, n = 1,170.')
    write('tabD3_psychometrics', df, 'Internal consistency and inter-dimension correlations of the distance scale.',
          'tab:psychometrics', colspec='lrrrrrrrrr', note=note, star=True,
          sources=['results/distance_evaluation/scores/gpt54_items_median.csv', 'results/distance_evaluation/scores/sonnet46_items_median.csv',
                   'results/distance_evaluation/scores/deepseek_v4_pro_items_median.csv', 'results/distance_evaluation/scores/combined_dimensions.csv'])


# ---------------------------------------------------------------- Appendix E
def tabE1_validation_design():
    rows = [('1 Reader distance (RDP)',
  '§5.3',
  'Human vs. paired LLM-SO; human vs. human; LLM-SO vs. LLM-SO',
  'Full articles',
  'For each of the four dimensions, which article places the reader farther',
  '52 pairs: 36 same-event human–LLM, 8 same-topic human–human, 8 same-event LLM–LLM; all nine topics, all '
  'six LLMs',
  'Rater-averaged interpretive-framing difference ≥ 1 point; no tie on any dimension (four registered '
  'exceptions); word-count ratio ≤ 1.8'),
 ('2 SIP ablation (SIPD)',
  '§5.5',
  'Same reference article, same LLM: SO vs. SIP',
  'Full articles',
  'As in Study 1',
  '15 pairs; 6 topics, 5 LLMs',
  'SO scored farther than SIP on all four dimensions'),
 ('3 Arousal region (ARP)',
  '§5.1',
  'Human vs. paired LLM-SO, Disasters and Accidents',
  'One article; two regions of two segments each, higher- vs. lower-arousal by consensus score',
  'Which region reads as the high-arousal part',
  '17 article tasks forming 12 human–LLM comparisons (5 human articles reused)',
  'Mean arousal gap between the two regions ≥ 0.15 in both articles of a comparison; LLM high region earlier '
  "than the human's"),
 ('4 Dominant-emotion variety (EDG)',
  '§5.2',
  'Human vs. paired GPT-5.4-SO; human vs. human; GPT-5.4 vs. GPT-5.4',
  'Three segments per side, original order',
  'Which side changes dominant emotion more across its three segments',
  '28 pairs: 12 same-article human–GPT-5.4, 8 same-topic human–human, 8 same-topic GPT-5.4–GPT-5.4',
  'Richer side: three segments with three distinct dominant categories; single side: one category (its whole '
  'article single-category in the 16 same-topic pairs); top-label margin ≥ 0.05 and word-count ratio ≤ 2 in '
  'the same-topic pairs')]
    df = pd.DataFrame(rows, columns=['Study', 'Finding', 'Comparison', 'Unit shown', 'Judgment', 'Sample', 'Selection rule'])
    write('tabE1_validation_design', df,
          'Design of the four human validation studies, numbered as in the annotation instrument. All are blinded forced-choice comparisons: sources, models, conditions, identifiers and scores are hidden, and each task is judged by four annotators, two with the sides in each order. Paired LLM articles are those written from the same reference article; SO = Skeleton-Only, SIP = Skeleton-Plus-SIP.',
          'tab:validationdesign', colspec='>{\\raggedright\\arraybackslash}p{0.095\\linewidth}>{\\raggedright\\arraybackslash}p{0.065\\linewidth}>{\\raggedright\\arraybackslash}p{0.120\\linewidth}>{\\raggedright\\arraybackslash}p{0.120\\linewidth}>{\\raggedright\\arraybackslash}p{0.145\\linewidth}>{\\raggedright\\arraybackslash}p{0.135\\linewidth}>{\\raggedright\\arraybackslash}p{0.190\\linewidth}', star=True, resize=False,
          sources=['human_validation/task_mapping.csv', 'human_validation/instructions_zh.md'])


def tabE2_validation_results():
    from decimal import Decimal, ROUND_HALF_UP

    def rounded(value, places, percentage=False):
        number = Decimal(str(value)) * (100 if percentage else 1)
        return str(number.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))

    summary_source = 'human_validation/recomputed/summary_by_study_recomputed.csv'
    # The annotation design contains 12 linked human–LLM arousal comparisons.
    arousal_pairs = 12
    impression_source = 'human_validation/recomputed/ai_impression_recomputed.csv'
    summary = pd.read_csv(os.path.join(ROOT, summary_source), dtype=str)
    impressions = pd.read_csv(os.path.join(ROOT, impression_source), dtype=str)
    rdp_pairs = {}
    for pair_type in ('human_llm', 'human_human', 'llm_llm'):
        matches = impressions[(impressions.study == 'RDP') & (impressions.pair_type == pair_type) &
                              impressions.row_type.isin(('source_identification_summary', 'source_selection_distribution'))]
        if len(matches) != 1:
            raise ValueError('Expected one RDP pair-count row for %s' % pair_type)
        rdp_pairs[pair_type] = int(matches.iloc[0].n_tasks)
    rdp_pairs['all'] = sum(rdp_pairs.values())
    sip_d1 = summary[(summary.study == 'SIP') & (summary.judgment == 'D1') &
                     (summary.pair_type == 'so_sip')]
    if len(sip_d1) != 1:
        raise ValueError('Expected one SIP D1 pair-count row')
    sip_pairs = int(sip_d1.iloc[0].n_tasks)
    columns = ['Study', 'Judgment', 'Pairs', 'Tasks (cells)', 'Judgments',
               'Majority agree (ties)', 'Agreement share [Wilson 95% CI]', 'p', 'α']

    def result_row(study, judgment_key, pair_type, study_name, judgment):
        matches = summary[(summary.study == study) & (summary.judgment == judgment_key) &
                          (summary.pair_type == pair_type)]
        if len(matches) != 1:
            raise ValueError('Expected one human-validation summary row for %s/%s/%s' %
                             (study, judgment_key, pair_type))
        row = matches.iloc[0]
        agreement = '%s [%s, %s]' % tuple(rounded(row[field], 1, percentage=True)
                                         for field in ('agree_share', 'wilson_low', 'wilson_high'))
        ties = int(row.majority_tie_n)
        majority = '%s of %s (%s %s)' % (row.majority_agree_n, row.n_tasks, ties, 'tie' if ties == 1 else 'ties')
        p_value = '<0.001' if Decimal(row.binomial_p) < Decimal('0.001') else rounded(row.binomial_p, 3)
        if study == 'RDP':
            pairs = rdp_pairs[pair_type]
        elif study == 'SIP':
            pairs = sip_pairs
        else:
            pairs = arousal_pairs if study == 'ARP' else int(row.n_tasks)
        return [study_name, judgment, str(pairs), row.n_tasks, row.n_judgments,
                majority, agreement, p_value, rounded(row.alpha, 2)]

    rows = []
    dimensions = [('D1', 'social/narrative positioning'), ('D2', 'concreteness–abstraction'),
                  ('D3', 'temporal immediacy'), ('D4', 'interpretive framing')]
    for dimension, name in dimensions:
        rows.append(result_row('RDP', dimension, 'all', '1 Reader distance',
                               '%s %s (all pairs)' % (dimension, name)))
    for pair_type, name in [('all', 'all pairs'), ('human_llm', 'human–LLM pairs'),
                            ('human_human', 'human–human pairs'), ('llm_llm', 'LLM–LLM pairs')]:
        rows.append(result_row('RDP', 'D1-D4', pair_type, '1 Reader distance',
                               'D1–D4 all four dimensions (%s)' % name))
    for dimension, name in dimensions:
        rows.append(result_row('SIP', dimension, 'so_sip', '2 SIP ablation',
                               '%s %s (SO vs. SIP pairs)' % (dimension, name)))
    rows.append(result_row('SIP', 'D1-D4', 'so_sip', '2 SIP ablation',
                           'D1–D4 all four dimensions (SO vs. SIP pairs)'))
    rows.append(result_row('ARP', 'higher_arousal', 'all', '3 Arousal region',
                           'High-arousal region recognized (all tasks)'))
    for pair_type, judgment in [('human_llm', 'Human–GPT-5.4 pairs'),
                                ('human_human', 'Human–human pairs'),
                                ('llm_llm', 'GPT-5.4–GPT-5.4 pairs'), ('all', 'All pairs')]:
        rows.append(result_row('EDG', 'richer_emotion', pair_type, '4 Dominant-emotion variety', judgment))
    df = pd.DataFrame(rows, columns=columns)
    widths = (0.090, 0.195, 0.050, 0.075, 0.090, 0.125, 0.165, 0.055, 0.035)
    colspec = ''.join(r'>{\raggedright\arraybackslash}p{%0.3f\linewidth}' % width for width in widths)
    write('tabE2_validation_results', df,
          "Human validation results. Agreement is the share of judgments choosing the side predicted by the machine scores; agreement shares and Wilson 95% intervals are percentages. Majority agreement is counted per task over four judgments, with 2:2 ties counted as non-agreement. For Studies 1 and 2, Pairs gives the selected pairs and Tasks (cells) counts pair–dimension cells after excluding machine-score ties (none in Study 2); pooled rows combine the four dimensions. Study 3 uses article tasks forming human–LLM comparisons. p = two-sided exact binomial test against 50%; α = Krippendorff's α among annotators.",
          'tab:validationresults', colspec=colspec, star=True, resize=False,
          sources=[summary_source, impression_source])


def tabE3_ai_impressions():
    from decimal import Decimal, ROUND_HALF_UP

    def rounded(value, places, percentage=False):
        number = Decimal(str(value)) * (100 if percentage else 1)
        return str(number.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))

    identification_source = 'human_validation/recomputed/ai_impression_recomputed.csv'
    identifications = pd.read_csv(os.path.join(ROOT, identification_source), dtype=str)
    pooled = identifications[identifications.row_type == 'judgment_cross_pooled']
    rdp = pooled[pooled.metric == 'ai_side_vs_farther_distance']
    edg = pooled[pooled.metric == 'ai_side_vs_fewer_emotions']
    rows = []
    for study, name in [('RDP', '1 Reader distance'), ('EDG', '4 Dominant-emotion variety')]:
        matches = identifications[(identifications.study == study) &
                                  (identifications.row_type == 'source_identification_summary') &
                                  (identifications.pair_type == 'human_llm')]
        if len(matches) != 1:
            raise ValueError('Expected one source-identification row for %s' % study)
        row = matches.iloc[0]
        result = '%s (%s) [%s, %s]' % (row.correct_n, rounded(row.correct_share, 1, True),
                                     rounded(row.wilson_low, 1, True), rounded(row.wilson_high, 1, True))
        ties = int(row.majority_tie_n)
        majority = '%s of %s (%s %s)' % (row.majority_correct_n, row.n_tasks, ties, 'tie' if ties == 1 else 'ties')
        rows.append([name, 'LLM article named as AI', row.n_tasks, row.n_judgments,
                     majority, result, rounded(row.alpha, 2)])
    for dimension, name in [('D1', 'social/narrative positioning'), ('D2', 'concreteness–abstraction'),
                            ('D3', 'temporal immediacy'), ('D4', 'interpretive framing')]:
        matches = rdp[(rdp.study == 'RDP') & (rdp.judgment == dimension) & (rdp.pair_type == 'all')]
        if len(matches) != 1:
            raise ValueError('Expected one pooled AI-impression row for RDP/%s/all' % dimension)
        row = matches.iloc[0]
        result = '%s (%s) [%s, %s]' % (row.ai_side_equals_farther_distance_n, rounded(row.share, 1, True),
                                     rounded(row.wilson_low, 1, True), rounded(row.wilson_high, 1, True))
        rows.append(['1 Reader distance', '%s %s: farther side' % (dimension, name), '—',
                     row.n_judgments, '—', result, '—'])
    matches = edg[(edg.study == 'EDG') & (edg.judgment == 'richer_emotion') & (edg.pair_type == 'all')]
    if len(matches) != 1:
        raise ValueError('Expected one pooled AI-impression row for EDG/all')
    row = matches.iloc[0]
    result = '%s (%s) [%s, %s]' % (row.ai_side_equals_fewer_categories_n, rounded(row.share, 1, True),
                                 rounded(row.wilson_low, 1, True), rounded(row.wilson_high, 1, True))
    rows.append(['4 Dominant-emotion variety', 'Side with fewer dominant-emotion categories', '—',
                 row.n_judgments, '—', result, '—'])
    df = pd.DataFrame(rows, columns=['Study', 'Judgment', 'Pairs', 'Judgments',
                                     'Majority correct (ties)', 'n (%) [Wilson 95% CI]', 'α'])
    widths = (0.090, 0.320, 0.050, 0.090, 0.140, 0.175, 0.035)
    colspec = ''.join(r'>{\raggedright\arraybackslash}p{%0.3f\linewidth}' % width for width in widths)
    write('tabE3_ai_impressions', df,
          "AI-authorship impressions in Studies 1 and 4. Source identification uses human–LLM pairs only; n counts judgments naming the LLM article as AI, and majority correctness is counted over four judgments per pair, with 2:2 ties counted as non-correct. The lower block compares sides at judgment level across all pairs: the side named as AI with the side judged farther in Study 1, and with the side judged to show fewer dominant-emotion categories in Study 4 (the opposite of the response to its richer-emotion question). Shares and Wilson 95% intervals are percentages; α = Krippendorff's α. Dashes mark quantities not reported for judgment-level comparisons.",
          'tab:aiimpressions', colspec=colspec, star=True, resize=False,
          sources=[identification_source])
    blocks = {0: 'Source identification (human–LLM pairs)',
              2: 'Side named as AI = side chosen in the main judgment (all pairs, judgment level)'}
    tex_path = os.path.join(OUT, 'tabE3_ai_impressions.tex')
    tex = open(tex_path).read().splitlines()
    start = tex.index(r'\midrule') + 1
    for index, title in sorted(blocks.items(), reverse=True):
        heading = r'\multicolumn{7}{@{}p{\linewidth}@{}}{\emph{%s}} \\' % esc(title)
        tex[start + index:start + index] = ([r'\midrule'] if index else []) + [heading]
    open(tex_path, 'w').write('\n'.join(tex) + '\n')
    md_path = os.path.join(OUT, 'tabE3_ai_impressions.md')
    md = open(md_path).read().splitlines()
    for index, title in sorted(blocks.items(), reverse=True):
        md[4 + index:4 + index] = ['| **' + title + '** |' + ' |' * (len(df.columns) - 1)]
    open(md_path, 'w').write('\n'.join(md) + '\n')



# ---------------------------------------------------------------- Appendix F
SRC_NAME = {'human': 'Human', 'gpt54': 'GPT-5.4', 'gemini31': 'Gemini 3.1 Pro', 'deepseek': 'DeepSeek-V3.2',
            'sonnet46': 'Claude Sonnet 4.6', 'opus47': 'Claude Opus 4.7', 'qwen3max': 'Qwen3-Max'}

def tabF1_bert():
    s = pd.read_csv(os.path.join(ROOT, 'results/emotion_dynamics/llm_judge/cross_method_by_source.csv'))
    seg = pd.read_csv(os.path.join(ROOT, 'results/emotion_dynamics/llm_judge/cross_method_paired_segment.csv'))
    seg = seg[seg.subset == 'all'].set_index('dimension')
    h = s[s.source == 'human'].iloc[0]
    rows = []
    for src in ['human', 'gpt54', 'opus47', 'sonnet46', 'deepseek', 'qwen3max', 'gemini31']:
        r = s[(s.source == src) & (s.condition.isin(['original', 'skeleton_only']))].iloc[0]
        rows.append({'Source (SO)': SRC_NAME[src], 'Entropy, LLM raters': f'{r.judge_entropy:.3f}',
                     'Gap to human': '—' if src == 'human' else f'{h.judge_entropy - r.judge_entropy:.3f}',
                     'Entropy, BERT': f'{r.bert_entropy:.3f}',
                     'Gap to human ': '—' if src == 'human' else f'{h.bert_entropy - r.bert_entropy:.3f}'})
    df = pd.DataFrame(rows)
    rho = ', '.join(f'{d} {seg.loc[d, "spearman_rho"]:.2f}' for d in ['anger', 'disgust', 'fear', 'joy', 'sadness', 'surprise', 'neutral'])
    note = ('Entropy = mean dominant-emotion entropy (bits) over the 90 articles of each source under Skeleton-Only. BERT = mean of two GoEmotions classifiers '
            '(roberta-base-go_emotions and deberta-v3-small-goemotions), 28 classes aggregated to Ekman-7 by the mapping of Table C2. '
            f'Segment-level Spearman ρ between BERT probabilities and rater scores, n = 9,360: {rho}.')
    write('tabF1_bert', df, 'Cross-method check: dominant-emotion entropy from the LLM raters and from BERT classifiers.',
          'tab:bert', colspec='lrrrr', note=note,
          sources=['results/emotion_dynamics/llm_judge/cross_method_by_source.csv', 'results/emotion_dynamics/llm_judge/cross_method_paired_segment.csv'])

def tabF2_k16():
    d = pd.read_csv(os.path.join(ROOT, 'results/emotion_dynamics/llm_judge/cross_K_paired_metrics.csv'))
    def rho(m, dim):
        x = d[(d.metric == m) & (d.dimension == dim)]
        return x.K8_value.rank().corr(x.K16_value.rank()), len(x)
    rows = []
    for label, m, dim in [('Segment mean, valence', 'mean', 'valence'), ('Segment mean, arousal', 'mean', 'arousal'), ('Segment mean, dominance', 'mean', 'dominance'),
                          ('Variability, valence', 'variability', 'valence'), ('Variability, arousal', 'variability', 'arousal'), ('Variability, dominance', 'variability', 'dominance'),
                          ('Peak position, valence', 'peak_position', 'valence'), ('Peak position, arousal', 'peak_position', 'arousal'), ('Peak position, dominance', 'peak_position', 'dominance'),
                          ('Dominant-emotion entropy', 'emotional_entropy', 'ekman7_argmax')]:
        r, n = rho(m, dim)
        rows.append({'Metric': label, 'Spearman ρ (K = 8 vs. 16)': f'{r:.3f}'})
    df = pd.DataFrame(rows)
    note = ('n = 78 articles (12 per LLM, split evenly between SO and SIP, plus 6 human articles from six topics), scored at both granularities by GPT-5.4 and Sonnet 4.6. '
            'Segment means are not benchmark metrics and are shown as a reference for how stable the underlying scores are.')
    write('tabF2_k16', df, 'Granularity robustness: agreement between article-level metrics computed at K = 8 and K = 16.',
          'tab:k16', colspec='lr', note=note,
          sources=['results/emotion_dynamics/llm_judge/cross_K_paired_metrics.csv'])

def tabF3_selfbias():
    s = json.load(open(os.path.join(PAPER, 'stats.json')))['self_bias']
    jn = {'gpt54': 'GPT-5.4', 'sonnet46': 'Sonnet 4.6', 'deepseek_v4_pro': 'DeepSeek V4 Pro'}
    fam = {'gpt54': 'GPT-5.4', 'sonnet46': 'Claude Sonnet 4.6', 'deepseek_v4_pro': 'DeepSeek-V3.2'}
    dn = {'D1_positioning': 'Social/narrative positioning', 'D2_abstraction': 'Concreteness–abstraction', 'D3_temporal': 'Temporal immediacy', 'D4_framing': 'Interpretive framing'}
    rows = []
    last = None
    for r in s:
        q = r['fdr_p']
        rows.append({'Rater (own model)': f'{jn[r["judge"]]} ({fam[r["judge"]]})' if r['judge'] != last else '',
                     'Dimension': dn[r['dim']], 'Own model': f'{r["mean_self"]:.2f}', 'Other five': f'{r["mean_other"]:.2f}',
                     'd': f'{r["d"]:+.2f}', 'q': ('< 0.001' if q < 0.001 else f'{q:.3f}'),
                     'Direction': ('farther' if r['d'] > 0 else 'closer') if q < 0.05 else 'n.s.'})
        last = r['judge']
    df = pd.DataFrame(rows)
    note = ('Likert dimension means under both conditions (n = 180 own-model vs. 900 other-model articles); d = Cohen\'s d, own model minus others; '
            'Welch\'s t with Benjamini–Hochberg correction over the 12 tests. "Farther" means the rater places its own model\'s articles at greater distance than the other five LLMs\' articles.')
    write('tabF3_selfbias', df, 'Rater self-bias diagnostic on the Reader Emotional Distance track.',
          'tab:selfbias', colspec='llrrrrl', note=note, star=True, sources=['paper_tables/stats.json'])


def tabF4_judgerank():
    """Use the shared rank-table renderer for all three publication formats."""
    import importlib.util
    import io
    path = os.path.join(ROOT, 'scripts/robustness/make_table_f4.py')
    spec = importlib.util.spec_from_file_location('pathos_rank_table', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    triplet = module.build_triplet(condition='so', root=ROOT)
    frame = pd.read_csv(io.StringIO(triplet['csv']), dtype=str, keep_default_na=False)
    if frame.shape != (5, 6) or frame.columns.tolist() != list(module.CSV_COLUMNS):
        raise ValueError('F4 renderer returned an unexpected CSV schema')
    for extension in ('csv', 'md', 'tex'):
        with open(os.path.join(OUT, 'tabF4_judgerank.' + extension), 'w', encoding='utf-8') as stream:
            stream.write(triplet[extension])
    record_provenance('tabF4_judgerank', list(module.SOURCE_PATHS) + [
        'scripts/robustness/make_table_f4.py', 'paper_tables/scripts/make_tables.py'], frame.shape,
        generator_entry='make_tables.py tabF4_judgerank')
    print('wrote', 'tabF4_judgerank', frame.shape)


def tabF5_skeleton():
    """Render saved correlation summaries without recalculating correlations."""
    import math
    sources = ['results/robustness/skeleton_leakage/llm_llm_summary.csv',
               'results/robustness/skeleton_leakage/so_sip_mean_comparison.csv',
               'results/robustness/skeleton_leakage/correlations.csv']
    pairs = pd.read_csv(os.path.join(ROOT, sources[0]), float_precision='round_trip')
    human = pd.read_csv(os.path.join(ROOT, sources[1]), float_precision='round_trip')
    correlations = pd.read_csv(os.path.join(ROOT, sources[2]), float_precision='round_trip')
    metrics = tables_H.METRICS + tables_H.DIMS
    expected = {(mode, metric) for mode in ['raw', 'topic_centered'] for metric in metrics}
    expected_cells = {(mode, metric, model) for mode, metric in expected for model in tables_H.MODELS}
    if (len(correlations) != 132 or correlations.duplicated(['mode', 'metric', 'model']).any()
            or set(zip(correlations['mode'], correlations.metric, correlations.model)) != expected_cells
            or not correlations.n.eq(90).all()
            or not all(math.isfinite(value) and -1 <= value <= 1 for value in correlations.rho)):
        raise ValueError('F5 requires 132 complete saved Human–LLM SO correlations with n=90')
    correlation_means = correlations.groupby(['mode', 'metric']).rho.mean()
    for frame, count_column, expected_count in [(pairs, 'n_model_pairs', 15), (human, 'n_llms', 6)]:
        if (len(frame) != 22 or frame.duplicated(['mode', 'metric']).any()
                or set(zip(frame['mode'], frame.metric)) != expected
                or not frame.n_articles.eq(90).all() or not frame[count_column].eq(expected_count).all()):
            raise ValueError('F5 requires eleven metrics in both modes with complete n=90 correlation summaries')
    pairs, human = pairs.set_index(['mode', 'metric']), human.set_index(['mode', 'metric'])
    labels = dict(tables_H.MNAME, **tables_H.DNAME)
    rows = []
    for metric in metrics:
        raw, centered = human.loc[('raw', metric)], human.loc[('topic_centered', metric)]
        pair = pairs.loc[('raw', metric)]
        for mode in ['raw', 'topic_centered']:
            if abs(pairs.loc[(mode, metric), 'human_llm_so_mean_rho']
                   - human.loc[(mode, metric), 'human_llm_so_mean_rho']) > 1e-12:
                raise ValueError(f'F5 saved SO means disagree: {mode}/{metric}')
            if abs(correlation_means.loc[(mode, metric)]
                   - human.loc[(mode, metric), 'human_llm_so_mean_rho']) > 1e-12:
                raise ValueError(f'F5 SO correlation cells disagree with their saved mean: {mode}/{metric}')
        values = [raw.human_llm_so_mean_rho, centered.human_llm_so_mean_rho,
                  pair.llm_llm_mean_rho, pair.llm_llm_min_rho, pair.llm_llm_max_rho,
                  raw.human_llm_sip_mean_rho]
        if not all(math.isfinite(value) and -1 <= value <= 1 for value in values):
            raise ValueError('F5 correlations must be finite and within [-1, 1]')
        rows.append({'Metric': labels[metric], 'Human–LLM (SO)': f'{values[0]:.2f}',
                     'Human–LLM (SO, topic-centered)': f'{values[1]:.2f}',
                     'LLM–LLM (SO) mean [min, max]': f'{values[2]:.2f} [{values[3]:.2f}, {values[4]:.2f}]',
                     'Human–LLM (SIP)': f'{values[5]:.2f}'})
    caption = ('Article-paired Spearman correlations (n = 90 reference articles per cell). Human–LLM: correlation '
               "between the human article's score and the score of the LLM article written from its Skeleton, "
               'averaged over the six LLMs, raw and after subtracting topic means from both scores. LLM–LLM: '
               "mean and range over the 15 model pairs of the correlation between two LLMs' Skeleton-Only articles "
               'on the same reference articles. Human–LLM (SIP): the human–LLM correlation for Skeleton-Plus-SIP articles.')
    write('tabF5_skeleton', pd.DataFrame(rows), caption, 'tab:skeleton', colspec='lrrrr', star=True,
          sources=sources + ['paper_tables/scripts/make_tables.py',
                             'paper_tables/scripts/tables_H.py',
                             'paper_tables/scripts/texsan.py'],
          generator_entry='make_tables.py tabF5_skeleton')


def tabF6_thinking():
    """Render the saved 18-pair analysis using the shared thinking-table renderer."""
    import contextlib
    import importlib.util
    import io
    import math
    from pathlib import Path
    import tempfile
    sources = ['results/robustness/gemini_thinking/analysis/analysis_paired.csv',
               'results/robustness/gemini_thinking/analysis/direction_check.csv']
    paired = pd.read_csv(os.path.join(ROOT, sources[0]), float_precision='round_trip')
    direction = pd.read_csv(os.path.join(ROOT, sources[1]), float_precision='round_trip')
    metrics = tables_H.METRICS + tables_H.DIMS
    for frame, count_column in [(paired, 'n_pairs'), (direction, 'n')]:
        if (len(frame) != 11 or frame.metric.duplicated().any()
                or set(frame.metric) != set(metrics) or not frame[count_column].eq(18).all()):
            raise ValueError('F6 requires eleven saved metrics from the fixed 18-article subset')
    paired = paired.set_index('metric').loc[metrics].reset_index()
    direction = direction.set_index('metric').loc[metrics].reset_index()
    paired_columns = ['high_mean', 'low_mean', 'mean_difference', 'ci_low', 'ci_high', 'd_z', 'bh_q']
    direction_columns = ['human_mean', 'gemini_original_mean', 'high_mean', 'low_mean']
    for frame, columns in [(paired, paired_columns), (direction, direction_columns)]:
        if not all(math.isfinite(value) for value in frame[columns].to_numpy(float).ravel()):
            raise ValueError('F6 saved table inputs must be finite')
    if (not paired.bh_q.between(0, 1).all() or not (paired.ci_low <= paired.ci_high).all()
            or any(abs(a - b) > 1e-12 for column in ['high_mean', 'low_mean']
                   for a, b in zip(paired[column], direction[column]))):
        raise ValueError('F6 saved paired and reference summaries are inconsistent')
    path = os.path.join(ROOT, 'scripts/robustness/gemini_thinking_analysis.py')
    spec = importlib.util.spec_from_file_location('pathos_thinking_table_renderer', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # Importing the module defines its helpers only. Its statistical main()
    # (including its Git calls) is never invoked by table generation.
    with tempfile.TemporaryDirectory(prefix='pathos-thinking-table-') as scratch:
        with contextlib.redirect_stdout(io.StringIO()):
            files = module.frozen_table(paired, direction,
                                       dict(tables_H.MNAME, **tables_H.DNAME), Path(scratch))
    caption_edits = [(b'give the final saved main-study values for the same 18 reference articles.',
                      b'give the main-study values for the same 18 reference articles.'),
                     (b'the 17-article sensitivity analysis is reported separately.',
                      b'excluding it changes no result.')]
    for name in ('tabF6_thinking.md', 'tabF6_thinking.tex'):
        data = files[name]
        for old, new in caption_edits:
            if data.count(old) != 1:
                raise ValueError(f'F6 caption phrase not found exactly once in {name}: {old!r}')
            data = data.replace(old, new)
        files[name] = data
    expected_names = {'tabF6_thinking.' + extension for extension in ('csv', 'md', 'tex')}
    if set(files) != expected_names:
        raise ValueError('F6 renderer returned unexpected table filenames')
    frame = pd.read_csv(io.StringIO(files['tabF6_thinking.csv'].decode()), dtype=str, keep_default_na=False)
    expected_columns = ['Metric', 'Human (18)', 'Gemini (main study) (18)', 'HIGH (18)', 'LOW (18)',
                        'Δ HIGH−LOW [95% CI]', 'd_z', 'q']
    if frame.shape != (11, 8) or frame.columns.tolist() != expected_columns:
        raise ValueError('F6 renderer returned an unexpected table schema')
    for name, data in files.items():
        with open(os.path.join(OUT, name), 'wb') as stream:
            stream.write(data)
    record_provenance('tabF6_thinking', sources + [
        'scripts/robustness/gemini_thinking_analysis.py', 'paper_tables/scripts/make_tables.py',
        'paper_tables/scripts/tables_H.py', 'paper_tables/scripts/texsan.py'], frame.shape,
        generator_entry='make_tables.py tabF6_thinking')
    print('wrote', 'tabF6_thinking', frame.shape)


def tabF7_subset():
    """Render the saved subset means and six-model difference ranges."""
    import math
    source = 'results/robustness/subset_18/representativeness.csv'
    frame = pd.read_csv(os.path.join(ROOT, source), float_precision='round_trip')
    metrics = tables_H.METRICS + tables_H.DIMS
    expected = {(metric, model) for metric in metrics for model in tables_H.MODELS}
    if (len(frame) != len(expected) or frame.duplicated(['metric', 'model']).any()
            or set(zip(frame.metric, frame.model)) != expected
            or not frame.condition.eq('skeleton_only').all()
            or not frame.n_18.eq(18).all() or not frame.n_90.eq(90).all()):
        raise ValueError('F7 requires eleven metrics for all six SO models at n=18 and n=90')
    columns = [f'{prefix}_{n}' for n in (18, 90)
               for prefix in ('human_mean', 'llm_so_mean', 'human_minus_llm')]
    if not all(math.isfinite(value) for value in frame[columns].to_numpy(float).ravel()):
        raise ValueError('F7 saved means and differences must be finite')
    labels = dict(tables_H.MNAME, **tables_H.DNAME)
    rows = []
    for metric in metrics:
        group = frame[frame.metric == metric]
        decimals = 2 if metric in tables_H.DIMS else 3
        row = {'Metric': labels[metric]}
        for n in (18, 90):
            human = group[f'human_mean_{n}']
            if human.nunique() != 1:
                raise ValueError(f'F7 inconsistent human means: {metric}, n={n}')
            differences = group[f'human_minus_llm_{n}']
            if any(abs(h - llm - diff) > 1e-12 for h, llm, diff in
                   zip(human, group[f'llm_so_mean_{n}'], differences)):
                raise ValueError(f'F7 differences must be Human minus LLM: {metric}, n={n}')
            row[f'Human ({n})'] = f'{human.iloc[0]:.{decimals}f}'
            lower = f'{differences.min():+.{decimals}f}'.replace('-', '−')
            upper = f'{differences.max():+.{decimals}f}'.replace('-', '−')
            row[f'Human − LLM, {n} (range over six LLMs)'] = f'{lower} to {upper}'
        rows.append(row)
    columns = ['Metric', 'Human (18)', 'Human (90)',
               'Human − LLM, 18 (range over six LLMs)',
               'Human − LLM, 90 (range over six LLMs)']
    caption = ('The 18-article subset against the full corpus. Human means and the range over the six LLMs '
               'of the human–LLM difference under Skeleton-Only, on the subset and on all 90 reference '
               'articles. Distance dimensions are on the raw 1–5 scale.')
    colspec = (r'>{\raggedright\arraybackslash}p{0.24\linewidth}'
               + ''.join(r'>{\centering\arraybackslash}p{%s\linewidth}' % width
                         for width in ('0.10', '0.10', '0.23', '0.23')))
    write('tabF7_subset', pd.DataFrame(rows, columns=columns), caption, 'tab:subset',
          colspec=colspec, star=True,
          sources=[source, 'paper_tables/scripts/make_tables.py',
                   'paper_tables/scripts/tables_H.py', 'paper_tables/scripts/texsan.py'],
          generator_entry='make_tables.py tabF7_subset')


def tabF8_stability():
    """Render the saved three-draft stability summaries on the 18-article subset."""
    import math
    base = 'results/robustness/generation_stability/analysis/'
    sources = [base + name + '.csv' for name in ('within_between', 'icc', 'main_vs_drafts')]
    frames = [pd.read_csv(os.path.join(ROOT, source), float_precision='round_trip') for source in sources]
    frames[0] = frames[0].loc[frames[0].row_type == 'summary'].copy()
    metrics = tables_H.METRICS + tables_H.DIMS
    expected = {(model, metric) for model in ('qwen3max', 'gpt54') for metric in metrics}
    nonnumeric = [
        {'model_key', 'metric', 'row_type', 'article_id', 'article_draft_mean',
         'article_sample_sd', 'draft_1', 'draft_2', 'draft_3'},
        {'model_key', 'metric'},
        {'model_key', 'metric', 'article_ids_in_range', 'bca_excludes_zero'}]
    for frame, excluded in zip(frames, nonnumeric):
        if (len(frame) != 22 or frame.duplicated(['model_key', 'metric']).any()
                or set(zip(frame.model_key, frame.metric)) != expected
                or not frame.n_articles.eq(18).all() or not frame.drafts_per_article.eq(3).all()):
            raise ValueError('F8 requires eleven metrics for each of two models, with 18 articles and three drafts')
        statuses = [column for column in frame if column.endswith('_bca_status')]
        if not statuses or not frame[statuses].eq('ok').all().all():
            raise ValueError('F8 requires every saved BCa status to be ok')
        numeric = [column for column in frame if column not in excluded and column not in statuses]
        if not all(math.isfinite(value) for value in frame[numeric].to_numpy(float).ravel()):
            raise ValueError('F8 saved summary numeric values must be finite')
    within, icc, main = [frame.set_index(['model_key', 'metric']) for frame in frames]
    labels = dict(tables_H.MNAME, **tables_H.DNAME)
    rows = []
    for metric in metrics:
        decimals = 2 if metric in tables_H.DIMS else 3
        row = {'Metric': labels[metric]}
        for model, label in [('qwen3max', 'Qwen3-Max'), ('gpt54', 'GPT-5.4')]:
            key = (model, metric)
            row[f'Within-article SD, {label}'] = f'{within.loc[key, "within_sd"]:.{decimals}f}'
            row[f'ICC, {label}'] = f'{icc.loc[key, "icc"]:.2f}'
            values = [f'{main.loc[key, column]:+.{decimals}f}'.replace('-', '−') for column in
                      ('main_minus_drafts', 'main_minus_drafts_bca_low', 'main_minus_drafts_bca_high')]
            row[f'Main − drafts [95% CI], {label}'] = f'{values[0]} [{values[1]}, {values[2]}]'
        rows.append(row)
    columns = ['Metric', 'Within-article SD, Qwen3-Max', 'Within-article SD, GPT-5.4',
               'ICC, Qwen3-Max', 'ICC, GPT-5.4',
               'Main − drafts [95% CI], Qwen3-Max', 'Main − drafts [95% CI], GPT-5.4']
    frame = pd.DataFrame(rows, columns=columns)
    peak_rows = frame[frame.Metric.str.startswith('Peak position,')]
    if (peak_rows.shape[0] != 3
            or not peak_rows[columns[1:3]].astype(float).stack().between(0.183, 0.259).all()
            or not peak_rows[columns[3:5]].astype(float).stack().between(0.05, 0.55).all()
            or frame.loc[frame.Metric == labels['emotional_entropy'], columns[5]].iloc[0]
            != '+0.239 [+0.040, +0.427]'
            or frame.loc[frame.Metric == labels['D4_framing'], columns[6]].iloc[0]
            != '+0.07 [−0.07, +0.20]'):
        raise ValueError('F8 displayed validation cells differ from the specified saved results')
    caption = ('Stability of single-draft generation on the 18-article subset. Three further Skeleton-Only drafts per reference article from Qwen3-Max and GPT-5.4, sampled in September 2026 with the settings of Table B1. Within-article SD: square root of the mean over articles of the sample variance of the three drafts. ICC: one-way random-effects intraclass correlation of single drafts, ICC(1), three drafts per article. Main − drafts: the main-study article\'s value minus the mean of its three drafts, averaged over the 18 articles, with the 95% BCa bootstrap interval over articles (10,000 resamples). Emotion-dynamics metrics to three decimals, distance dimensions (1–5 scale) to two.')
    colspec = (r'>{\raggedright\arraybackslash}p{0.16\linewidth}'
               + ''.join(r'>{\centering\arraybackslash}p{%s\linewidth}' % w
                         for w in ('0.075', '0.075', '0.055', '0.055', '0.245', '0.245')))
    write('tabF8_stability', frame, caption, 'tab:stability', colspec=colspec, star=True, tabcolsep='2pt',
          tex_caption=_cap(caption).replace('Table B1', r'Table~\ref{tab:models}'),
          sources=sources + ['paper_tables/scripts/make_tables.py',
                             'paper_tables/scripts/tables_H.py', 'paper_tables/scripts/texsan.py'],
          generator_entry='make_tables.py tabF8_stability')


def tabF9_promptablation():
    """Render the saved prompt-ablation means and paired BCa intervals."""
    source = 'results/robustness/prompt_ablation/analysis/table_data.csv'
    frame = pd.read_csv(os.path.join(ROOT, source), float_precision='round_trip')
    if (frame.arm.tolist() != ['Human (18)', 'Original', 'A', 'N', 'C']
            or not frame.delta_definition.eq('Original_minus_arm').all()):
        raise ValueError('F9 requires the five specified arms in order and Original-minus-arm deltas')
    labels = ['Human (18)', 'Original (O)', 'Permission removed (A)', 'Minimal (N)', 'Prohibition (C)']
    rows = []
    for label, saved in zip(labels, frame.itertuples()):
        delta = share = '—'
        if saved.arm in ('A', 'N', 'C'):
            values = [f'{value:+.2f}'.replace('-', '−') for value in
                      (-saved.delta_vs_Original, -saved.delta_bca_high, -saved.delta_bca_low)]
            delta = f'{values[0]} [{values[1]}, {values[2]}]'
            share = f'{saved.share_of_Original_minus_Human_gap:.0%}'.replace('-', '−')
        acceptance = ('—' if saved.arm == 'Human (18)' else
                      f'{int(saved.first_attempt_accepted)}/{int(saved.first_attempt_total)}')
        rows.append({'Prompt': label, 'Interpretive framing': f'{saved.D4_mean:.2f}',
                     'Δ vs O [95% BCa]': delta, 'Share of O–human gap': share,
                     'Social/narrative positioning': f'{saved.D1_positioning:.2f}',
                     'Concreteness–abstraction': f'{saved.D2_abstraction:.2f}',
                     'Temporal immediacy': f'{saved.D3_temporal:.2f}',
                     'First-attempt acceptance': acceptance})
    out = pd.DataFrame(rows)
    if (out['Δ vs O [95% BCa]'].tolist()[2:]
            != ['−0.15 [−0.28, −0.01]', '+0.08 [−0.07, +0.30]', '−0.60 [−0.90, −0.42]']
            or out['Share of O–human gap'].tolist()[2:] != ['16%', '−9%', '67%']
            or out['First-attempt acceptance'].tolist()[1:] != ['18/18', '18/18', '18/18', '16/18']):
        raise ValueError('F9 displayed validation cells differ from the specified saved results')
    caption = ('Prompt ablation for the interpretive-framing gap on the 18-article subset. Qwen3-Max, Skeleton-Only, one article per reference article and prompt; the Original row is the main-study articles. Interpretive framing and the three other distance dimensions are rater-averaged means on the 1–5 scale. Δ vs O: the arm\'s mean minus the Original mean, with the 95% BCa bootstrap interval over the 18 article pairs (10,000 resamples). Share of gap: the reduction from Original, Original − arm, as a share of the Original − Human difference (0.90); negative when the arm scores above Original. First-attempt acceptance: articles within 800–1,500 words at the first content attempt. Prompt texts in Appendix B.5.')
    colspec = (r'>{\raggedright\arraybackslash}p{0.15\linewidth}'
               + ''.join(r'>{\centering\arraybackslash}p{%s\linewidth}' % w
                         for w in ('0.09', '0.19', '0.08', '0.09', '0.12', '0.09', '0.08')))
    write('tabF9_promptablation', out, caption, 'tab:promptablation', colspec=colspec, star=True, tabcolsep='2pt',
          tex_caption=_cap(caption).replace('Appendix B.5', r'Appendix~\ref{app:B.5}').replace('Δ', r'$\Delta$'),
          tex_columns=[esc(column).replace('Δ', r'$\Delta$') for column in out.columns],
          sources=[source, 'paper_tables/scripts/make_tables.py', 'paper_tables/scripts/texsan.py'],
          generator_entry='make_tables.py tabF9_promptablation')


# ---------------------------------------------------------------- Appendix G
def tabG1_testplan():
    tables_reference.fixed_table(ROOT, OUT, record_provenance, 'tabG1_testplan')


# ---------------------------------------------------------------- Appendix H (see tables_H.py)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tables_H
def _stats():
    return json.load(open(os.path.join(PAPER, 'stats.json')))
def tabH1(): tables_H.tabH1(ROOT, write, _stats(), OUT, record_provenance)
def tabH2(): tables_H.tabH2(ROOT, write, _stats())
def tabH3(): tables_H.tabH3(ROOT, write, _stats(), OUT, record_provenance)
def tabH4(): tables_H.tabH4(ROOT, write, _stats(), OUT, record_provenance)
def tabH5(): tables_H.tabH5(ROOT, write, _stats(), OUT, record_provenance)
def tabH6(): tables_H.tabH6(ROOT, write, _stats(), OUT, record_provenance)


# ---------------------------------------------------------------- Appendix I (see tables_I.py)
import tables_I
def tabI1(): tables_I.tabI1(ROOT, write, _stats())
def tabI2(): tables_I.tabI2(ROOT, write, _stats())


# ---------------------------------------------------------------- Appendix J
def tabJ1_release():
    rows = [
        ('Human reference corpus', 'Manifest of the 90 articles: identifier, topic, outlet, title, URL, publication date, word count; segment boundaries and per-segment hashes', 'Released'),
        ('', 'Article texts and their segment texts', 'Withheld (copyright; takedown clause applies to all derived records)'),
        ('Fact extraction', '90 Event Skeletons and 90 Shared Information Packages (JSON); extraction-review scores and adjudication notes (evidence quotes replaced by hashes)', 'Released'),
        ('Generated articles', '1,080 articles (6 LLMs × 2 conditions × 90 reference articles) with model, condition, and reference-article identifier; quality-audit judgments', 'Released'),
        ('Prompts', 'Corpus cleaning, extraction, extraction review, generation (system and both user prompts), VAD and Ekman-7 rating, distance questionnaire, quality audit', 'Released'),
        ('Code', 'Scripts for article collection from the four outlets, fact extraction, generation, and scoring', 'Released'),
        ('Emotion Dynamics track', 'Per-rater segment scores (3 raters × VAD and Ekman-7), consensus scores, article-level metrics, inter-rater and stability statistics, BERT 28-class outputs, K = 16 subset, per-call API ledger', 'Released'),
        ('Reader Emotional Distance track', 'All rater responses with scores and rationales (1,170 articles × 3 raters × 3 runs), per-item medians, dimension scores, agreement statistics', 'Released'),
        ('Analyses', 'Significance results, cross-track correlations, the script and JSON of every number in the paper, table-generation scripts', 'Released'),
        ('Human validation', 'Annotation instrument, task mapping, de-identified responses of the seven annotators, agreement statistics and the script that recomputes them', 'Released'),
        ('', 'Annotation packets containing human article text', 'Withheld'),
    ]
    df = pd.DataFrame(rows, columns=['Component', 'Contents', 'Status'])
    note = ('Code is released under the MIT License; annotations, scores, and generated articles under CC BY 4.0. Any record derived from a human article is removed on request of its publisher.')
    write('tabJ1_release', df, 'Contents of the PATHOS release.', 'tab:release', colspec='lp{0.55\\linewidth}p{0.22\\linewidth}', note=note, star=True,
          sources=['README.md', 'LICENSE'])


# ---------------------------------------------------------------- Main-text tables (see tables_M.py)
import tables_M
def tabM1(): tables_M.tabM1(ROOT, _stats(), OUT, record_provenance=record_provenance)
def tabM2(): tables_M.tabM2(ROOT, _stats(), OUT, record_provenance=record_provenance)
def tabM3(): tables_M.tabM3(ROOT, _stats(), OUT, record_provenance)
def tabM4(): tables_M.tabM4(ROOT, _stats(), OUT, record_provenance)



def tabB7_model_roles():
    tables_reference.fixed_table(ROOT, OUT, record_provenance, 'tabB7_model_roles')


def tabC5_metric_reference():
    tables_reference.fixed_table(ROOT, OUT, record_provenance, 'tabC5_metric_reference')


def tabE4_units():
    tables_reference.tabE4_units(ROOT, OUT, record_provenance)


def tabH7a_entropy_checks():
    tables_reference.tabH7a_entropy_checks(ROOT, OUT, record_provenance)


def tabH7b_arousal_checks():
    tables_reference.tabH7b_arousal_checks(ROOT, OUT, record_provenance)


def tabI3_caseC_segments():
    tables_reference.tabI3_caseC_segments(ROOT, OUT, record_provenance)

TABLES = {'tabM1': tabM1, 'tabM2': tabM2, 'tabM3': tabM3, 'tabM4': tabM4, 'tabJ1_release': tabJ1_release, 'tabI1': tabI1, 'tabI2': tabI2, 'tabH1': tabH1, 'tabH2': tabH2, 'tabH3': tabH3, 'tabH4': tabH4, 'tabH5': tabH5, 'tabH6': tabH6, 'tabG1_testplan': tabG1_testplan, 'tabF1_bert': tabF1_bert, 'tabF2_k16': tabF2_k16, 'tabF3_selfbias': tabF3_selfbias, 'tabF4_judgerank': tabF4_judgerank, 'tabF5_skeleton': tabF5_skeleton, 'tabF6_thinking': tabF6_thinking, 'tabF7_subset': tabF7_subset, 'tabF8_stability': tabF8_stability, 'tabF9_promptablation': tabF9_promptablation, 'tabE1_validation_design': tabE1_validation_design, 'tabE2_validation_results': tabE2_validation_results, 'tabE3_ai_impressions': tabE3_ai_impressions, 'tabD1_scale': tabD1_scale, 'tabD2_dist_agreement': tabD2_dist_agreement, 'tabD3_psychometrics': tabD3_psychometrics, 'tabC4_raters': tabC4_raters, 'tabC1_segmentation_example': tabC1_segmentation_example, 'tabC2_goemotions': tabC2_goemotions, 'tabC3_irr': tabC3_irr, 'tabB1_models': tabB1_models, 'tabB2_length': tabB2_length, 'tabB3_audit': tabB3_audit, 'tabB4_generation_record': tabB4_generation_record, 'tabB5_model_sizes': tabB5_model_sizes, 'tabB6_stage_resources': tabB6_stage_resources, 'tabA1_corpus': tabA1_corpus, 'tabA2_schema': tabA2_schema, 'tabA3_extraction_review': tabA3_extraction_review, 'tabA4_by_outlet': tabA4_by_outlet, 'tabA5_same_event': tabA5_same_event, 'tabA6_daa_subsets': tabA6_daa_subsets}

TABLES.update({name: globals()[name] for name in [
    'tabB7_model_roles', 'tabC5_metric_reference', 'tabE4_units',
    'tabH7a_entropy_checks', 'tabH7b_arousal_checks', 'tabI3_caseC_segments']})

if __name__ == '__main__':
    ids = sys.argv[1:] or list(TABLES)
    for t in ids:
        TABLES[t]()
