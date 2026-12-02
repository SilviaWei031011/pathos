"""Main-text tables M1–M4 with visual encoding (gray fill + bold for significant / highlighted cells).
Imported by make_tables.py. Requires \\usepackage[table]{xcolor} and booktabs in the LaTeX preamble."""
import os, json
import numpy as np
import pandas as pd
import tables_H as H
from texsan import sanitize
import tables_reference

OUT = None  # set by make_tables (tables dir)

def _cap(s):
    return str(s).replace('&', '\\&').replace('%', '\\%').replace('d_z', '$d_z$').replace('_', '\\_').replace('$d\\_z$', '$d_z$')

def _esc(s):
    return sanitize(str(s).replace('&', '\\&').replace('%', '\\%'))


def _highlight_alignments(tid, colspec):
    """Use the fixed column alignments of the paper tables."""
    centered = r'>{\centering\arraybackslash}p{%s\linewidth}'
    overrides = {
        'tabM2_distance': 'l' + (centered % '0.15') * 4 + 'r',
        'tabM3_sip': r'p{0.36\linewidth}rrrr',
        'tabM4_crosstrack': 'l' + (centered % '0.16') * 4,
    }
    effective = overrides.get(tid, colspec)
    # Ignore widths and modifiers inside braces; p/m/b cells use centered boxes.
    alignments, depth = [], 0
    for char in effective:
        if char == '{':
            depth += 1
        elif char == '}':
            depth -= 1
        elif depth == 0 and char in 'lcrpmb':
            alignments.append('r' if char == 'r' else 'c')
    return alignments


def _highlight_width_setup(rows):
    """Keep all ties for longest displayed string, then compare their TeX widths."""
    highlighted = [text for row in rows for text, highlight in row if highlight]
    if not highlighted:
        return []
    longest = max(map(len, highlighted))
    candidates = list(dict.fromkeys(_esc(text) for text in highlighted if len(text) == longest))
    setup = r'\settowidth{\hlw}{\textbf{' + candidates[0] + r'}}'
    for candidate in candidates[1:]:
        setup += (r'\settowidth{\dimen0}{\textbf{' + candidate + r'}}'
                  r'\ifdim\dimen0>\hlw\setlength{\hlw}{\dimen0}\fi')
    setup += r'\addtolength{\hlw}{1pt}'
    all_values = list(dict.fromkeys(_esc(text) for text in highlighted))
    height = r'\def\hlall{' + ''.join(r'\textbf{' + text + '}' for text in all_values) + '}'
    return [r'\ifdefined\hlw\else\newlength{\hlw}\fi', setup,
            height, r'\setlength{\fboxsep}{0.5pt}']

def emit(tid, header, rows, caption, label, colspec, note='', star=True, group_rules=(), extra_rows=None, tables_dir=None, provenance=None, block_headers=None, cell_breaks=None):
    """rows: list of lists of (text, highlight:bool). group_rules: row indices after which to draw \\midrule."""
    tables_dir = tables_dir or OUT
    block_headers = block_headers or {}
    cell_breaks = cell_breaks or {}
    # markdown
    md = ['**' + label + '.** ' + caption, '', '| ' + ' | '.join(header) + ' |', '|' + '|'.join(['---'] * len(header)) + '|']
    for i, r in enumerate(rows):
        if i in block_headers:
            md.append('| **' + block_headers[i] + '** |' + ' |' * (len(header) - 1))
        md.append('| ' + ' | '.join(('**' + t.replace('|', r'\|') + '**') if h else t.replace('|', r'\|') for t, h in r) + ' |')
    if note:
        md += ['', '*Note.* ' + note]
    open(os.path.join(tables_dir, tid + '.md'), 'w').write('\n'.join(md) + '\n')
    # CSV contains the displayed values.
    pd.DataFrame([[t for t, _ in r] for r in rows], columns=header).to_csv(os.path.join(tables_dir, tid + '.csv'), index=False)
    # tex
    env = 'table*' if star else 'table'
    alignments = _highlight_alignments(tid, colspec)
    assert len(alignments) == len(header), (tid, alignments)
    tex = ['\\begin{%s}[t]' % env, '\\centering', '\\footnotesize'] + _highlight_width_setup(rows) + ['\\setlength{\\tabcolsep}{3pt}', '\\resizebox{\\linewidth}{!}{%',
           '\\begin{tabular}{%s}' % colspec, '\\toprule', ' & '.join(_esc(h) for h in header) + ' \\\\', '\\midrule']
    for i, r in enumerate(rows):
        if i in block_headers:
            tex.append('\\multicolumn{%d}{l}{\\emph{%s}} \\\\' % (len(header), _esc(block_headers[i])))
        cells = []
        for col, (t, h) in enumerate(r):
            cell = _esc(t)
            if (i, col) in cell_breaks:
                parts = cell_breaks[(i, col)]
                assert ' '.join(parts) == t
                cell = '\\shortstack[l]{' + r'\\'.join(_esc(part) for part in parts) + '}'
            if h:
                alignment = alignments[col]
                cell = (r'\smash{\colorbox{gray!20}{\makebox[\hlw][' + alignment + r']{\textbf{' + cell + r'}\vphantom{\hlall}'
                        + (r'\kern0.5pt' if alignment == 'r' else '') + '}}}'
                        + (r'\kern-1pt' if alignment == 'r' else ''))
            cells.append(cell)
        tex.append(' & '.join(cells) + ' \\\\')
        if i in group_rules:
            tex.append('\\midrule')
    if extra_rows:
        tex.append('\\midrule')
        tex += extra_rows
    tex += ['\\bottomrule', '\\end{tabular}}', '\\caption{%s%s}' % (sanitize(_cap(caption)), sanitize(' ' + _cap(note)) if note else ''), '\\label{%s}' % label, '\\end{%s}' % env]
    open(os.path.join(tables_dir, tid + '.tex'), 'w').write('\n'.join(tex) + '\n')
    if provenance is not None:
        recorder, sources, entry = provenance
        if recorder is not None:
            recorder(tid, sources, (len(rows), len(header)), generator_entry=entry)
    print('wrote', tid, len(rows), 'x', len(header))




def tabM1(ROOT, stats, tables_dir, record_provenance=None):
    tables_reference.tabM1_dynamics(ROOT, tables_dir, record_provenance)


def tabM2(ROOT, stats, tables_dir, record_provenance=None):
    tables_reference.tabM2_distance(ROOT, tables_dir, record_provenance, stats)


def tabM3(ROOT, stats, tables_dir, record_provenance=None):
    g = stats['sip_gap_closure']
    header = ['Dimension', 'SO', 'SIP', 'Human', 'Gap closed']
    rows = []
    for dd in H.DIMS:
        c = g[dd]
        rows.append([(H.DNAME[dd], False), (f'{c["so"]:.2f}', False), (f'{c["sip"]:.2f}', False), (f'{c["human"]:.2f}', False), (f'{100 * c["closure"]:.0f}\\%' if False else f'{100 * c["closure"]:.0f}%', c['closure'] >= 0.5)])
    extra = ['\\multicolumn{5}{l}{\\emph{Emotion Dynamics: %d of %d paired tests significant (largest $|d_z|$ = %.2f)}} \\\\' % (stats['track1_so_vs_sip_n_sig'], len(stats['track1_so_vs_sip']), max(abs(row['dz']) for row in stats['track1_so_vs_sip']))]
    note = 'Reader Emotional Distance: rater-averaged Likert means over the 540 Skeleton-Only, 540 SIP and 90 human articles; gap closed = (SO − SIP) / (SO − human), shaded when at least half. Paired tests in Tables H5a–H5b; per-model closure in Table H5c.'
    emit('tabM3_sip', header, rows, 'Effect of factual enrichment (SIP) on the two tracks.', 'tab:main-sip', 'lrrrr', note=note, star=False, extra_rows=extra, tables_dir=tables_dir,
         provenance=(record_provenance, ['paper_tables/stats.json', 'paper_tables/scripts/tables_M.py'], 'tables_M.tabM3'))


def tabM4(ROOT, stats, tables_dir, record_provenance=None):
    xt = pd.read_csv(os.path.join(ROOT, 'results/cross_track_correlation.csv'))
    XT_ID = {'gpt54': 'gpt54', 'opus47': 'opus47', 'sonnet46': 'sonnet46', 'gemini31': 'gemini31pro', 'deepseek': 'deepseek_v3_2', 'qwen3max': 'qwen3_max'}
    C = stats['cross_track']
    header = ['Source', 'Significant pairs (of 28)', 'Largest ρ (abs.)', 'Entropy × temporal immediacy', 'Entropy × concreteness–abstraction']
    rows = []
    for label, key, src, cond in [('Human', 'human', 'human', 'original')] + [(H.PRETTY[m], m, XT_ID[m], 'skeleton_only') for m in H.MODELS]:
        def cell(dd):
            x = xt[(xt.source == src) & (xt.condition == cond) & (xt.emotion_metric == 'emotional_entropy') & (xt.distance_dimension == dd)].iloc[0]
            return (f'{x.spearman_r:+.2f}', bool(x.spearman_p < 0.05))
        n = C[key]['n_sig']
        rows.append([(label, False), (str(n), n >= 4), (f'{C[key]["max_abs_rho"]:.2f}', False), cell('D3_temporal'), cell('D2_abstraction')])
    note = 'Spearman correlations between the seven Emotion Dynamics metrics and the four distance dimensions over 90 articles per source (Skeleton-Only for LLMs), significant at p < 0.05 within the source (Appendix G.3). Shaded: at least four significant pairs or a significant entropy correlation. Full matrix in Table H6.'
    emit('tabM4_crosstrack', header, rows, 'Cross-track correlations by source.', 'tab:main-crosstrack', 'lrrrr', note=note, group_rules=(0,), tables_dir=tables_dir,
         provenance=(record_provenance, ['results/cross_track_correlation.csv', 'paper_tables/stats.json',
                                        'paper_tables/scripts/tables_M.py'], 'tables_M.tabM4'))
