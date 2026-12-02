"""Render reference-paired results and supplementary tables from released files.

The functions format saved numerical results; they do not run hypothesis tests.
The role, metric-definition and test-plan tables contain fixed study design.
"""
import csv
import json
import os
import re
from decimal import Decimal, ROUND_HALF_UP

from texsan import sanitize

MODELS = [('gpt54', 'GPT-5.4'), ('opus47', 'Opus 4.7'), ('sonnet46', 'Sonnet 4.6'),
          ('gemini31', 'Gemini 3.1 Pro'), ('deepseek', 'DeepSeek-V3.2'), ('qwen3max', 'Qwen3-Max')]
METRICS = [('emotional_entropy', 'Dominant-emotion entropy'),
           ('variability_V', 'Variability, valence'), ('variability_A', 'Variability, arousal'),
           ('variability_D', 'Variability, dominance'),
           ('peak_position_V', 'Peak position, valence'), ('peak_position_A', 'Peak position, arousal'),
           ('peak_position_D', 'Peak position, dominance')]
DIMS = [('D1_positioning', 'Social/narrative positioning'),
        ('D2_abstraction', 'Concreteness–abstraction'),
        ('D3_temporal', 'Temporal immediacy'), ('D4_framing', 'Interpretive framing')]
RATERS = [('gpt54', 'GPT-5.4'), ('sonnet46', 'Sonnet 4.6'), ('deepseek_v4_pro', 'DeepSeek V4 Pro')]
PAIRED = 'results/robustness/paired_tests/'

CAPTIONS = {'tabA5_same_event': 'Sensitivity of the Human-vs-LLM tests to the two same-event pairs. Each row '
                     'removes one article of each pair (with the LLM articles written from it; n = '
                     '88). Columns give the number of significant emotion-dynamics contrasts (26 '
                     'of 42 in the full corpus), the number of cells whose decision crosses q = '
                     "0.05, sign changes, and the largest absolute change in Cohen's d for the "
                     'emotion-dynamics and reader-distance tests. The first row is the primary '
                     'set.',
 'tabB3_audit': 'Generation quality audit. Top: fabrication for all six models, by condition; each '
                'cell gives the value under the Claude Opus 4.6 judge and, after the slash, under '
                'the Gemini 3.1 Pro judge. Bottom: the three further tasks for GPT-5.4 and Gemini '
                '3.1 Pro, by condition and judge; column heads give generated model / judge (Opus '
                '= Claude Opus 4.6, Gemini = Gemini 3.1 Pro). n = 90 articles per cell. Reference '
                'quotes are the direct quotations in the human source article (89–90 articles per '
                'cell carry at least one), which the judge compares with the generated article; '
                'the SO model never sees the source text, so SO rows are a baseline, and the SIP '
                'model sees the quotations only as the paraphrased or, in 15 entries, quoted '
                'material described in Appendix~\\ref{app:A.3}. The lead measure counts how many '
                'of the six 5W1H elements (who, what, when, where, why, how) the lead states, a '
                "measure of the lead's factual completeness; it was scored by a single judge.",
 'tabH1_track1_hvsllm': 'Emotion Dynamics: human vs. LLM on the seven article-level metrics. '
                        'Skeleton-Only condition; each LLM article is paired with the human '
                        "article it was written from (n = 90 pairs per LLM). d = Cohen's d (LLM "
                        'minus human, pooled SD); $d_z$ = mean paired difference over the SD of '
                        'the differences, with its 95\\% percentile bootstrap interval (10,000 '
                        'resamples of reference articles); q = Benjamini–Hochberg-adjusted p of '
                        'the paired t test within the 42-test family; * q $<$ 0.05. Peak position '
                        'is the argmax segment index divided by K = 8. Negative values mean the '
                        'LLM scores lower than human: fewer dominant-emotion categories, smaller '
                        'variability, or an earlier peak.',
 'tabH3_per_class': 'Ekman-7 category means: human vs. LLM under Skeleton-Only. Per-article mean '
                    'consensus score of each category over the eight segments (three-rater '
                    'consensus of the uncalibrated multi-label scores of Section 4.1); each LLM '
                    'article is paired with the human article it was written from (n = 90 pairs '
                    "per LLM). Parentheses give Cohen's d (LLM minus human); * q $<$ 0.05 in the "
                    'paired t test within the 42-test family. Thirty cells are significant.',
 'tabH4a_dist_models': 'Reader emotional distance by model and dimension. Skeleton-Only condition; '
                       'Likert means (1–5, higher = farther) averaged over the three raters; n = '
                       "90 per source. Parentheses give Cohen's d vs. human computed on "
                       'article-level scores (the mean of the three raters), the values quoted in '
                       '§5.3. In the paired test on per-reference differences all 24 contrasts are '
                       'significant (q $<$ 0.001), with $d_z$ from 0.62 to 1.87.',
 'tabH4b_dist_tests': 'Reader emotional distance: human vs. LLM tests by rater and dimension. '
                      'Skeleton-Only; per rater, each human article is paired with the mean of the '
                      "six LLM articles written from it (n = 90 pairs). d = Cohen's d (pooled SD); "
                      '$d_z$ = mean paired difference over the SD of the differences, with its '
                      '95\\% percentile bootstrap interval (10,000 resamples of reference '
                      'articles); q = Benjamini–Hochberg-adjusted p of the paired t test within '
                      'the 12-test family.',
 'tabH5b_sip_distance': 'SIP ablation on the Reader Emotional Distance track by rater and '
                        'dimension. For each reference article the Skeleton-Plus-SIP and '
                        'Skeleton-Only scores are averaged over the six LLMs (n = 90 pairs); $d_z$ '
                        '= SIP minus SO (negative = closer under SIP) with its 95\\% percentile '
                        'bootstrap interval (10,000 resamples of reference articles); Wilcoxon '
                        'signed-rank test; q within the 12-test family for the three raters and '
                        'within a separate family for the three-rater mean (the four dimensions '
                        'and their mean); * q $<$ 0.05.',
 'tabH6_cross_track': 'Cross-track correlations between Emotion Dynamics metrics and distance '
                      'dimensions, by source. Spearman $\\rho$ over 90 articles per source '
                      '(Skeleton-Only for LLMs); * p $<$ 0.05 within cell, uncorrected; ** also q '
                      '$<$ 0.05 after Benjamini–Hochberg correction over the 28 correlations of '
                      'the source (Appendix G.3). Recurring pairs (same sign, p $<$ 0.05 in at '
                      'least 4 of 6 LLMs): Peak position, arousal $\\times$ Temporal immediacy '
                      '(4/6); Dominant-emotion entropy $\\times$ Concreteness–\\allowbreak '
                      'abstraction (4/6); Dominant-emotion entropy $\\times$ Temporal immediacy '
                      '(6/6); Peak position, dominance $\\times$ Concreteness–\\allowbreak '
                      'abstraction (4/6).',
 'tabH7a_entropy_checks': 'Checks on dominant-emotion entropy under Skeleton-Only. Cells give the '
                          'mean over the 90 articles of a source; * marks an LLM that differs from '
                          'the human articles in the paired t test on per-reference differences (q '
                          '$<$ 0.05, Benjamini–Hochberg over the six LLMs of a measure). In the '
                          'three rows with ties, a segment whose two highest category scores '
                          'differ by less than the threshold takes the most frequent dominant '
                          'category of the article, so that a label resting on a small margin '
                          'cannot add a category.',
 'tabH7b_arousal_checks': 'Checks on arousal peak position under Skeleton-Only, with the '
                          'conventions of Table~\\ref{tab:entropychecks}. The three share rows '
                          'give the share of articles whose highest-arousal segment falls in the '
                          'stated segments. Peak prominence is the highest segment minus the mean '
                          'of the other seven, the slope is the least-squares slope of arousal on '
                          'segment index, and the centre of mass is the arousal-weighted mean '
                          'position of the segments (k/8).',
 'tabE4_units': 'Human validation with the task as the unit, for all seven annotators, the five '
                'external annotators and the two authors. Agreement is the share of judgments that '
                'chose the side indicated by the machine scores. Tasks are counted by whether '
                'their agreement share lies above, below or at one half, and the sign test '
                'compares the first two counts. The interval is a 95\\% percentile interval from a '
                'bootstrap that resamples tasks and annotators together (10,000 resamples).',
 'tabI3_caseC_segments': 'Case C (CLJ\\_005): consensus arousal by segment for the human article '
                         'and for the mean of the six Skeleton-Only articles, with what each '
                         'segment of the human article covers. A = three-rater consensus arousal '
                         '(0--1). Human = Associated Press report CLJ\\_005. Peaks: human segment '
                         '7, six-model mean segment 1.',
 'tabM1_dynamics': 'Emotion Dynamics under Skeleton-Only. Each cell gives the mean of the metric '
                   "over the 90 articles of a source, with Cohen's d of the LLM against the human "
                   'articles in parentheses. Bold marks a difference that is significant in the '
                   'paired test on per-reference differences (q $<$ 0.05). Details are in '
                   'Table~\\ref{tab:track1}.',
 'tabM2_distance': "Skeleton-Only reader-distance means (1–5, higher = farther) with Cohen's d vs. "
                   'human in parentheses, computed on article-level scores averaged over the three '
                   "raters (shaded: each model's largest gap; all 24 differences are significant "
                   'in the paired test, q $<$ 0.001) and, below, means pooled over the six models '
                   'under both conditions with the share of the gap to human that enrichment '
                   'closes; details in Tables H4a and H5c.'}

FIXED_TABLES = {'tabB7_model_roles': '\\begin{table*}[tp]\n'
                      '\\centering\n'
                      '\\footnotesize\n'
                      '\\setlength{\\tabcolsep}{4pt}\n'
                      '\\begin{tabular}{lccccccc}\n'
                      '\\toprule\n'
                      'Model & Text cleaning & Extraction & Extraction review & Adjudication & '
                      'Generation & Rating & Quality audit \\\\\n'
                      '\\midrule\n'
                      'GPT-5.4 &  & \\checkmark &  &  & \\checkmark & \\checkmark &  \\\\\n'
                      'Claude Opus 4.7 &  &  &  &  & \\checkmark &  &  \\\\\n'
                      'Claude Sonnet 4.6 & \\checkmark &  &  &  & \\checkmark & \\checkmark &  '
                      '\\\\\n'
                      'Gemini 3.1 Pro & \\checkmark &  & \\checkmark &  & \\checkmark &  & '
                      '\\checkmark \\\\\n'
                      'DeepSeek-V3.2 &  &  &  &  & \\checkmark &  &  \\\\\n'
                      'Qwen3-Max &  &  &  &  & \\checkmark &  &  \\\\\n'
                      '\\midrule\n'
                      'DeepSeek V4 Pro &  &  &  &  &  & \\checkmark &  \\\\\n'
                      'Claude Opus 4.6 &  &  & \\checkmark & \\checkmark &  &  & \\checkmark \\\\\n'
                      '\\bottomrule\n'
                      '\\end{tabular}\n'
                      '\\caption{Language models used in this work and their roles. Text cleaning '
                      'means flagging non-news material in the reference texts, with every change '
                      'decided by the authors (Appendix~\\ref{app:A.4}). Extraction review and '
                      'adjudication are described in Appendix~\\ref{app:A.4} and the quality audit '
                      'in Appendix~\\ref{app:B.4}. The two GoEmotions classifiers of '
                      'Appendix~\\ref{app:F.1} are not language models and are omitted.}\n'
                      '\\label{tab:modelroles}\n'
                      '\\end{table*}\n',
 'tabC5_metric_reference': '\\begin{table*}[tp]\n'
                           '\\centering\n'
                           '\\footnotesize\n'
                           '\\setlength{\\tabcolsep}{4pt}\n'
                           '\\begin{tabular}{>{\\raggedright\\arraybackslash}p{0.14\\linewidth}>{\\raggedright\\arraybackslash}p{0.21\\linewidth}>{\\raggedright\\arraybackslash}p{0.31\\linewidth}>{\\raggedright\\arraybackslash}p{0.26\\linewidth}}\n'
                           '\\toprule\n'
                           'Track & Measure & What it captures & How to read it \\\\\n'
                           '\\midrule\n'
                           'Emotion Dynamics & Variability (valence, arousal, dominance) & '
                           'Standard deviation of the eight segment scores on that dimension & '
                           'Higher means larger swings within the article; lower means a flatter '
                           'arc \\\\\n'
                           ' & Peak position (valence, arousal, dominance) & Index of the '
                           'highest-scoring segment divided by $K$, in (0, 1] & Lower means the '
                           'peak falls earlier in the article \\\\\n'
                           ' & Dominant-emotion entropy & Shannon entropy of the dominant '
                           'categories of the eight segments, 0 to 2.75 bits & Higher means more '
                           'distinct dominant emotions; 0 means one category throughout \\\\\n'
                           '\\midrule\n'
                           'Reader Emotional Distance & Social/\\allowbreak narrative positioning '
                           '& Whether events are presented through institutions and roles or '
                           'through identifiable individuals & 1 to 5; higher means more '
                           'institutional \\\\\n'
                           ' & Concreteness–\\allowbreak abstraction & Whether the language is '
                           'tangible and scene-level or formal and conceptual & 1 to 5; higher '
                           'means more abstract \\\\\n'
                           ' & Temporal immediacy & Whether the event reads as still unfolding or '
                           'as completed and retrospective & 1 to 5; higher means more '
                           'retrospective \\\\\n'
                           ' & Interpretive framing & Whether the article reports the facts or '
                           'interprets their significance & 1 to 5; higher means more '
                           'interpretation \\\\\n'
                           '\\bottomrule\n'
                           '\\end{tabular}\n'
                           '\\caption{How to read the measures of the two tracks. The Emotion '
                           'Dynamics measures are computed per article from the consensus scores '
                           'of its $K$ = 8 segments (§4.1); each Reader Emotional Distance '
                           'dimension is the mean of three questionnaire items scored after '
                           'reading the whole article (§4.2).}\n'
                           '\\label{tab:metricref}\n'
                           '\\end{table*}\n',
 'tabG1_testplan': '\\begin{table*}[tp]\n'
                   '\\centering\n'
                   '\\footnotesize\n'
                   '\\setlength{\\tabcolsep}{4pt}\n'
                   '\\begin{tabular}{>{\\raggedright\\arraybackslash}p{0.11\\linewidth}>{\\raggedright\\arraybackslash}p{0.25\\linewidth}>{\\raggedright\\arraybackslash}p{0.10\\linewidth}>{\\raggedright\\arraybackslash}p{0.09\\linewidth}>{\\raggedright\\arraybackslash}p{0.17\\linewidth}r>{\\raggedright\\arraybackslash}p{0.11\\linewidth}}\n'
                   '\\toprule\n'
                   'Track & Family & Test & Effect size & n & m & Reported in \\\\\n'
                   '\\midrule\n'
                   'Emotion Dynamics & Human vs. LLM, 7 metrics $\\times$ 6 LLMs & paired t & '
                   "Cohen's d, $d_z$ & 90 pairs per LLM (SO) & 42 & §5.1, §5.2 \\\\\n"
                   ' & SO vs. SIP, 7 metrics $\\times$ 6 LLMs & paired Wilcoxon & $d_z$ & 90 pairs '
                   'per LLM & 42 & §5.5 \\\\\n'
                   " & Human vs. LLM, 7 class means $\\times$ 6 LLMs & paired t & Cohen's d, $d_z$ "
                   '& 90 pairs per LLM (SO) & 42 & Appendix H.3 \\\\\n'
                   'Reader Emotional Distance & Human vs. LLM, 4 dimensions $\\times$ 3 raters & '
                   "paired t & Cohen's d, $d_z$ & 90 pairs per rater (SO) & 12 & §5.3 \\\\\n"
                   ' & Human vs. each LLM, 4 dimensions $\\times$ 6 LLMs, three-rater mean & '
                   "paired t & Cohen's d, $d_z$ & 90 pairs per LLM (SO) & 24 & §5.3 \\\\\n"
                   ' & SO vs. SIP, 4 dimensions $\\times$ 3 raters & paired Wilcoxon & $d_z$ & 90 '
                   'pairs per rater & 12 & §5.5 \\\\\n'
                   ' & SO vs. SIP, 4 dimensions and their mean, three-rater mean & paired Wilcoxon '
                   '& $d_z$ & 90 pairs & 5 & §5.5 \\\\\n'
                   " & Rater self-bias, 4 dimensions $\\times$ 3 raters & Welch's t & Cohen's d & "
                   '180 vs. 900 articles (SO + SIP) & 12 & §5.3, Appendix F.3 \\\\\n'
                   '\\bottomrule\n'
                   '\\end{tabular}\n'
                   '\\caption{The eight families of hypothesis tests and their multiple-comparison '
                   'correction. m = number of tests in the family; a pair is a human reference '
                   'article and the article or articles written from it. Benjamini–Hochberg '
                   'correction ($\\alpha$ = 0.05) is applied within each family; q-values are '
                   'therefore local to the family. Total: 191 tests.}\n'
                   '\\label{tab:testplan}\n'
                   '\\end{table*}\n'}


def read_rows(root, rel):
    with open(os.path.join(root, rel), newline='', encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


def indexed(root, rel, keys, condition=None):
    rows = read_rows(root, rel)
    if condition is not None:
        rows = [row for row in rows if row['condition'] == condition]
    result = {tuple(row[key] for key in keys): row for row in rows}
    if len(result) != len(rows):
        raise ValueError('Duplicate result keys in ' + rel)
    return result


def number(value, digits=2, signed=False):
    return format(float(value), ('+' if signed else '') + '.' + str(digits) + 'f')


def qvalue(value):
    value = float(value)
    return '< 0.001' if value < 0.001 else f'{value:.3f}'


def interval(row):
    return '[' + number(row['dz_ci_low'], signed=True) + ', ' + number(row['dz_ci_high'], signed=True) + ']'


def plain(value):
    text = str(value).replace(r'\checkmark', 'yes').replace(r'\%', '%').replace(r'\_', '_')
    text = text.replace('$-$', '-').replace(r'\times', '×').replace(r'\rho', 'ρ')
    text = re.sub(r'\\allowbreak\s*', '', text)
    text = re.sub(r'\\(?:toprule|midrule|bottomrule)', '', text)
    text = re.sub(r'\\(?:textbf|emph|textit)', '', text)
    return re.sub(r'\s+', ' ', re.sub(r'[{}$]', '', text)).strip()


def texcell(value):
    return sanitize(str(value).replace('%', r'\%').replace('_', r'\_'))


def emit(root, out, record, tid, header, rows, label, sources, caption=None,
         tex_rows=None, tex_header=None, group_rules=(), csv_rows=None, csv_header=None):
    caption = CAPTIONS[tid] if caption is None else caption
    data_header = csv_header or header
    data_rows = rows if csv_rows is None else csv_rows
    with open(os.path.join(out, tid + '.csv'), 'w', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow([plain(x) for x in data_header])
        writer.writerows([[plain(x) for x in row] for row in data_rows])
    lines = ['**' + label + '.** ' + plain(caption), '',
             '| ' + ' | '.join(plain(x).replace('|', r'\|') for x in header) + ' |',
             '|' + '|'.join(['---'] * len(header)) + '|']
    lines += ['| ' + ' | '.join(plain(x).replace('|', r'\|') for x in row) + ' |' for row in rows]
    with open(os.path.join(out, tid + '.md'), 'w', encoding='utf-8') as stream:
        stream.write('\n'.join(lines) + '\n')
    if tex_rows is None:
        tex_rows = [' & '.join(texcell(x) for x in row) + r' \\' for row in rows]
    tex = [r'\begin{table*}[tp]', r'\centering', r'\footnotesize',
           r'\setlength{\tabcolsep}{3pt}', r'\resizebox{\linewidth}{!}{%',
           r'\begin{tabular}{' + 'l' * len(header) + '}', r'\toprule',
           ' & '.join(tex_header or [texcell(x) for x in header]) + r' \\', r'\midrule']
    for index, line in enumerate(tex_rows):
        tex.append(line)
        if index in group_rules:
            tex.append(r'\midrule')
    tex += [r'\bottomrule', r'\end{tabular}}', r'\caption{' + caption + '}',
            r'\label{' + label + '}', r'\end{table*}']
    with open(os.path.join(out, tid + '.tex'), 'w', encoding='utf-8') as stream:
        stream.write('\n'.join(tex) + '\n')
    if record:
        record(tid, list(sources) + ['paper_tables/scripts/tables_reference.py'],
               (len(data_rows), len(data_header)), generator_entry='tables_reference.' + tid)
    print('wrote', tid, (len(data_rows), len(data_header)))


def fixed_table(root, out, record, tid):
    text = FIXED_TABLES[tid]
    body = re.search(r'\\begin\{tabular\}.*?\n(.*?)\\end\{tabular\}', text, re.S).group(1)
    parsed = [[plain(x) for x in row.split('&')] for row in body.split(r'\\')]
    parsed = [row for row in parsed if any(row)]
    header, rows = parsed[0], parsed[1:]
    with open(os.path.join(out, tid + '.csv'), 'w', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream); writer.writerow(header); writer.writerows(rows)
    label = re.search(r'\\label\{([^}]*)\}', text).group(1)
    caption = re.search(r'\\caption\{(.*)\}\n\\label', text, re.S).group(1)
    markdown = ['**' + label + '.** ' + plain(caption), '', '| ' + ' | '.join(header) + ' |',
                '|' + '|'.join(['---'] * len(header)) + '|']
    markdown += ['| ' + ' | '.join(row) + ' |' for row in rows]
    for ext, content in [('tex', text), ('md', '\n'.join(markdown) + '\n')]:
        with open(os.path.join(out, tid + '.' + ext), 'w', encoding='utf-8') as stream:
            stream.write(content)
    record(tid, ['paper_tables/scripts/tables_reference.py'], (len(rows), len(header)),
           generator_entry='tables_reference.fixed_table:' + tid)
    print('wrote', tid, (len(rows), len(header)))


def tabA5_same_event(root, out, record):
    source = 'results/robustness/same_event_paired/summary.csv'
    data = read_rows(root, source)
    baseline = [row for row in data if row['removed'] == 'none']
    if len(baseline) != 1 or len(data) != 5:
        raise ValueError('A5 requires one full corpus and four exclusion results')
    order = ['DAA_003, HEA_010', 'DAA_002, HEA_010', 'DAA_003, HEA_009', 'DAA_002, HEA_009']
    selected = {row['removed']: row for row in data if row['removed'] != 'none'}
    if set(selected) != set(order):
        raise ValueError('A5 exclusion combinations do not match the study design')
    rows = []
    for removed in order:
        row = selected[removed]
        rows.append([removed, row['n'], row['significant_emotion_dynamics'], row['cells_crossing_q'],
                     row['sign_changes'], number(row['max_abs_delta_d_emotion']),
                     number(row['max_abs_delta_d_distance'])])
    caption = CAPTIONS['tabA5_same_event'].replace('26 of 42', baseline[0]['significant_emotion_dynamics'] + ' of 42')
    emit(root, out, record, 'tabA5_same_event',
         ['Removed', 'n', 'Significant (of 42)', 'Cells crossing q = 0.05', 'Sign changes',
          'Max |Δd|, emotion', 'Max |Δd|, distance'], rows, 'tab:sameevent', [source], caption=caption,
         tex_header=['Removed', 'n', 'Significant (of 42)', 'Cells crossing q = 0.05', 'Sign changes',
                     r'Max $|\Delta d|$, emotion', r'Max $|\Delta d|$, distance'])


def tabM1_dynamics(root, out, record):
    source = PAIRED + 'emotion_dynamics.csv'
    data = indexed(root, source, ['model', 'measure'], 'skeleton_only')
    rows, tex = [], []
    for key, label in METRICS:
        human = data[(MODELS[0][0], key)]['mean_second']
        row = [label, number(human, 3)]
        cells = [texcell(x) for x in row]
        for model, _ in MODELS:
            result = data[(model, key)]
            assert abs(float(result['mean_second']) - float(human)) < 1e-12
            cell = number(result['mean_first'], 3) + ' (' + number(result['cohens_d'], signed=True) + ')'
            row.append(cell)
            cells.append(r'\textbf{' + texcell(cell) + '}' if float(result['q_t']) < .05 else texcell(cell))
        rows.append(row); tex.append(' & '.join(cells) + r' \\')
    emit(root, out, record, 'tabM1_dynamics', ['Metric', 'Human'] + [name for _, name in MODELS],
         rows, 'tab:main-dynamics', [source], tex_rows=tex, group_rules=(0, 3))


def tabH1_track1_hvsllm(root, out, record):
    source = PAIRED + 'emotion_dynamics.csv'
    data = indexed(root, source, ['model', 'measure'], 'skeleton_only')
    rows = []
    for key, label in METRICS:
        for i, (model, name) in enumerate(MODELS):
            row = data[(model, key)]
            rows.append([label if i == 0 else '', name, number(row['mean_first'], 3),
                         number(row['mean_second'], 3) if i == 0 else '', number(row['cohens_d'], signed=True),
                         number(row['dz'], signed=True), interval(row), qvalue(row['q_t']),
                         '*' if float(row['q_t']) < .05 else ''])
    emit(root, out, record, 'tabH1_track1_hvsllm',
         ['Metric', 'LLM', 'LLM mean', 'Human mean', 'd', 'd_z', '95% CI of d_z', 'q', 'Sig.'],
         rows, 'tab:track1', [source],
         tex_header=['Metric', 'LLM', 'LLM mean', 'Human mean', 'd', '$d_z$', r'95\% CI of $d_z$', 'q', 'Sig.'])


def tabH3_per_class(root, out, record):
    source = PAIRED + 'emotion_class.csv'
    data = indexed(root, source, ['model', 'measure'], 'skeleton_only')
    rows = []
    for category in ['anger', 'disgust', 'fear', 'joy', 'sadness', 'surprise', 'neutral']:
        row = [category, number(data[('gpt54', category)]['mean_second'], 3)]
        for model, _ in MODELS:
            result = data[(model, category)]
            row.append(number(result['mean_first'], 3) + ' (' + number(result['cohens_d'], signed=True) + ')'
                       + ('*' if float(result['q_t']) < .05 else ''))
        rows.append(row)
    significant = sum(float(row['q_t']) < .05 for row in data.values())
    assert significant == 30
    emit(root, out, record, 'tabH3_per_class', ['Category', 'Human'] + [name for _, name in MODELS],
         rows, 'tab:perclass', [source])


def model_distance_rows(root):
    source = PAIRED + 'distance_by_model.csv'
    data = indexed(root, source, ['model', 'measure'], 'skeleton_only')
    rows = []
    for model, name in MODELS:
        row = [name]
        for key, _ in DIMS:
            result = data[(model, key)]
            assert float(result['q_t']) < .001
            row.append(number(result['mean_first']) + ' (' + number(result['cohens_d'], signed=True) + ')')
        rows.append(row + [number(data[(model, 'mean_of_dimensions')]['mean_first'])])
    rows.append(['Human'] + [number(data[('gpt54', key)]['mean_second'])
                            for key, _ in DIMS + [('mean_of_dimensions', 'Overall')]])
    return source, data, rows


def tabH4a_dist_models(root, out, record):
    source, data, rows = model_distance_rows(root)
    dz = [float(data[(model, key)]['dz']) for model, _ in MODELS for key, _ in DIMS]
    caption = re.sub(r'from [\d.]+ to [\d.]+\.', f'from {min(dz):.2f} to {max(dz):.2f}.', CAPTIONS['tabH4a_dist_models'])
    emit(root, out, record, 'tabH4a_dist_models', ['Source'] + [name for _, name in DIMS] + ['Overall'],
         rows, 'tab:distmodels', [source], caption=caption)


def tabM2_distance(root, out, record, stats):
    source, data, rows = model_distance_rows(root)
    gap = stats['sip_gap_closure']
    means = {name: sum(gap[key][name] for key, _ in DIMS) / 4 for name in ['so', 'sip', 'human']}
    for condition, label in [('so', 'All six LLMs, Skeleton-Only'), ('sip', 'All six LLMs, Skeleton-Plus-SIP')]:
        rows.append([label] + [number(gap[key][condition]) for key, _ in DIMS] + [number(means[condition])])
    rows.append(['Gap to human closed by enrichment'] +
                [f"{100 * gap[key]['closure']:.0f}%" for key, _ in DIMS] +
                [f"{100 * (means['so'] - means['sip']) / (means['so'] - means['human']):.0f}%"])
    rendered = []
    for i, row in enumerate(rows):
        cells = [texcell(cell) for cell in row]
        if i < 6:
            greatest = max(range(4), key=lambda j: float(data[(MODELS[i][0], DIMS[j][0])]['cohens_d'])) + 1
            cells[greatest] = r'\textbf{' + cells[greatest] + '}'
        if i in (7, 8, 9):
            split = {7: ['All six LLMs,', 'Skeleton-Only'], 8: ['All six LLMs,', 'Skeleton-Plus-SIP'],
                     9: ['Gap to human closed', 'by enrichment']}[i]
            cells[0] = r'\shortstack[l]{' + r'\\'.join(split) + '}'
        rendered.append(' & '.join(cells) + r' \\')
    emit(root, out, record, 'tabM2_distance', ['Source'] + [name for _, name in DIMS] + ['Overall'],
         rows, 'tab:main-distance', [source, 'paper_tables/stats.json'], tex_rows=rendered, group_rules=(5, 6))


def tabH4b_dist_tests(root, out, record):
    source = PAIRED + 'distance_by_rater.csv'
    data = indexed(root, source, ['rater', 'measure'], 'skeleton_only')
    rows = []
    for rater, name in RATERS:
        for i, (key, label) in enumerate(DIMS):
            row = data[(rater, key)]
            rows.append([name if i == 0 else '', label, number(row['mean_first']), number(row['mean_second']),
                         number(row['cohens_d'], signed=True), number(row['dz'], signed=True), interval(row), qvalue(row['q_t'])])
    emit(root, out, record, 'tabH4b_dist_tests',
         ['Rater', 'Dimension', 'LLM mean', 'Human mean', 'd', 'd_z', '95% CI of d_z', 'q'],
         rows, 'tab:disttests', [source],
         tex_header=['Rater', 'Dimension', 'LLM mean', 'Human mean', 'd', '$d_z$', r'95\% CI of $d_z$', 'q'])


def tabH5b_sip_distance(root, out, record):
    source = PAIRED + 'distance_so_vs_sip.csv'
    data = indexed(root, source, ['rater', 'measure'])
    rows = []
    for rater, name in RATERS + [('three_rater_mean', 'Three-rater mean')]:
        for i, (key, label) in enumerate(DIMS):
            row = data[(rater, key)]
            rows.append([name if i == 0 else '', label, number(row['mean_second']), number(row['mean_first']),
                         number(row['dz'], signed=True), interval(row), qvalue(row['q_w']),
                         '*' if float(row['q_w']) < .05 else ''])
    emit(root, out, record, 'tabH5b_sip_distance',
         ['Rater', 'Dimension', 'SO mean', 'SIP mean', 'd_z', '95% CI', 'q', 'Sig.'],
         rows, 'tab:sipdist', [source], group_rules=(11,),
         tex_header=['Rater', 'Dimension', 'SO mean', 'SIP mean', '$d_z$', r'95\% CI', 'q', 'Sig.'])


def tabH6_cross_track(root, out, record):
    source = 'results/robustness/cross_track_fdr/correlations.csv'
    data = indexed(root, source, ['source', 'emotion_metric', 'distance_dimension'])
    sources = [('human', 'Human')] + MODELS
    rows, pcounts, qcounts = [], [0] * 7, [0] * 7
    for metric, metric_name in METRICS:
        for i, (dimension, dimension_name) in enumerate(DIMS):
            row = [metric_name if i == 0 else '', dimension_name]
            for j, (key, _) in enumerate(sources):
                result = data[(key, metric, dimension)]
                p, q = float(result['p']), float(result['q_within_source'])
                pcounts[j] += p < .05; qcounts[j] += q < .05
                row.append(number(result['rho'], signed=True) + ('*' if p < .05 else '') + ('*' if q < .05 else ''))
            rows.append(row)
    rows += [['Pairs with p < 0.05', ''] + pcounts, ['Pairs with q < 0.05 within source', ''] + qcounts]
    tex = [' & '.join(texcell(x) for x in row) + r' \\' for row in rows[:-2]]
    tex += [r'\multicolumn{2}{l}{' + texcell(row[0]) + '} & ' + ' & '.join(str(x) for x in row[2:]) + r' \\' for row in rows[-2:]]
    emit(root, out, record, 'tabH6_cross_track',
         ['Emotion metric', 'Distance dimension'] + [name for _, name in sources],
         rows, 'tab:crosstrack', [source], tex_rows=tex, group_rules=(27,))


def metric_checks(root, out, record, tid, filename, measures, label):
    source = 'results/robustness/emotion_metric_checks/' + filename
    data = indexed(root, source, ['model', 'measure'], 'skeleton_only')
    rows = []
    for key, name, digits in measures:
        human = data[('gpt54', key)]['mean_human']
        row = [name, number(human, digits)]
        for model, _ in MODELS:
            result = data[(model, key)]
            assert abs(float(human) - float(result['mean_human'])) < 1e-12
            row.append(number(result['mean_llm'], digits) + ('*' if float(result['q_t']) < .05 else ''))
        rows.append(row)
    emit(root, out, record, tid, ['Measure', 'Human'] + [name for _, name in MODELS], rows, label, [source])


def tabH7a_entropy_checks(root, out, record):
    metric_checks(root, out, record, 'tabH7a_entropy_checks', 'entropy_checks.csv', [
        ('entropy', 'Dominant-emotion entropy (bits)', 3),
        ('entropy_margin_0.02', 'Entropy, ties within 0.02', 3),
        ('entropy_margin_0.05', 'Entropy, ties within 0.05', 3),
        ('entropy_margin_0.10', 'Entropy, ties within 0.10', 3),
        ('distinct_categories', 'Distinct dominant categories', 2),
        ('distinct_nonneutral_categories', 'Distinct non-neutral categories', 2),
        ('neutral_segments', 'Neutral-dominant segments (of 8)', 2),
        ('entropy_nonneutral', 'Entropy, non-neutral segments (bits)', 3)], 'tab:entropychecks')


def tabH7b_arousal_checks(root, out, record):
    metric_checks(root, out, record, 'tabH7b_arousal_checks', 'arousal_checks.csv', [
        ('peak_position', 'Peak position', 3),
        ('peak_in_first_segment', 'Peak in the first segment (share)', 2),
        ('peak_in_first_two_segments', 'Peak in the first two segments (share)', 2),
        ('peak_in_last_two_segments', 'Peak in the last two segments (share)', 2),
        ('peak_prominence', 'Peak prominence', 3),
        ('slope', 'Slope of arousal over the segments', 3),
        ('centre_of_mass', 'Centre of mass, raw arousal', 3),
        ('centre_of_mass_above_minimum', 'Centre of mass, above the minimum', 3)], 'tab:arousalchecks')


def tabE4_units(root, out, record):
    source = 'results/robustness/human_validation_annotator_groups/group_summary.csv'
    data = [row for row in read_rows(root, source) if row['pair_type'] == 'all']
    data = {(row['study'], row['group']): row for row in data}
    if len(data) != 12:
        raise ValueError('E4 requires four studies for three annotator groups')
    studies = [('1', 'Study 1 (reader distance)'), ('2', 'Study 2 (SIP ablation)'),
               ('3', 'Study 3 (arousal region)'), ('4', 'Study 4 (dominant-emotion variety)')]
    groups = [('all_annotators', 'All seven'), ('external_annotators', 'Five external'), ('author_annotators', 'Two authors')]
    rows = []
    for study, name in studies:
        for index, (group, label) in enumerate(groups):
            row = data[(study, group)]
            rows.append([name if index == 0 else '', label,
                         row['agree_n'] + ' / ' + row['n_judgments'] + f" ({100 * float(row['agree_share']):.1f}%)",
                         ' / '.join(row[key] for key in ['tasks_above_half', 'tasks_below_half', 'tasks_at_half']),
                         qvalue(row['sign_test_p']), '[' + number(row['bootstrap_ci_low']) + ', ' + number(row['bootstrap_ci_high']) + ']'])
    emit(root, out, record, 'tabE4_units',
         ['Study', 'Annotators', 'Judgments agreeing', 'Tasks above / below / at one half', 'Sign test p', '95% interval'],
         rows, 'tab:validationunits', [source])


CASE_C_SUMMARIES = [
    'What the defendant admits and what he denies; his lawyers ask the state Supreme Court to overturn the murder convictions',
    "The defense arguments on missing physical evidence and on a court clerk who influenced jurors; the prosecutors' reply",
    'Public fascination with the case; the 40-year federal sentence he faces whatever the appeal decides',
    "His lawyer's remarks after the hearing; the clerk's guilty plea",
    'The justices question the prosecutor about the jurors; no immediate ruling',
    "The chief justice on a fair trial; the prosecutors' brief recounts his collapsing finances and his account of the night",
    'The phone video that undid that account; the thefts presented as motive',
    'The chief justice questions the weight of the financial evidence; the political stakes of the ruling',
]


def tabI3_caseC_segments(root, out, record):
    source = 'results/robustness/representative_case/selected_case_segments.csv'
    data = read_rows(root, source)
    assert [int(row['segment_idx']) for row in data] == list(range(1, 9))
    def rounded(value):
        return str(Decimal(value).quantize(Decimal('.01'), rounding=ROUND_HALF_UP))
    rows = [[row['segment_idx'], rounded(row['human_arousal']), summary, rounded(row['llm_mean_arousal'])]
            for row, summary in zip(data, CASE_C_SUMMARIES)]
    human_peak = max(data, key=lambda row: float(row['human_arousal']))['segment_idx']
    llm_peak = max(data, key=lambda row: float(row['llm_mean_arousal']))['segment_idx']
    caption = CAPTIONS['tabI3_caseC_segments'].replace('human segment 7, six-model mean segment 1',
                                                    'human segment ' + human_peak + ', six-model mean segment ' + llm_peak)
    emit(root, out, record, 'tabI3_caseC_segments',
         ['Seg.', 'Human A', 'What the human segment covers', 'Six-model mean A'], rows, 'tab:caseC', [source], caption=caption)


def tabB3_audit(root, out, record):
    prefix = 'results/generation_evaluation/aggregates/'
    files = {name: indexed(root, prefix + name + '.csv', ['model', 'condition', 'judge'])
             for name in ['fabrication', 'info_usage', 'quotation', 'lead']}
    rows, numeric_rows = [], []
    for measure, field, digits in [('Severity (0–100, lower better)', 'mean_severity', 1),
                                    ('Present (share of articles)', 'fabrication_present_rate', 2)]:
        for i, (condition, short) in enumerate([('skeleton_only', 'SO'), ('skeleton_plus_sip', 'SIP')]):
            row = [measure if i == 0 else '', short]
            for model, _ in MODELS:
                values = []
                for judge in ['claude', 'gemini']:
                    result = files['fabrication'][(model, condition, judge)]
                    assert result['n'] == '90'
                    value = number(result[field], digits); values.append(value)
                    numeric_rows.append(['Fabrication', measure, short, model, judge, value])
                row.append(' / '.join(values))
            rows.append(row)
    caption = CAPTIONS['tabB3_audit']
    header = ['Fabrication', 'Cond.'] + [name for _, name in MODELS]
    emit(root, out, None, 'tabB3_audit', header, rows, 'tab:audit', [], caption=caption)
    lower_header = ['Measure', 'Cond.', 'GPT-5.4 / Opus', 'GPT-5.4 / Gemini', 'Gemini 3.1 Pro / Opus', 'Gemini 3.1 Pro / Gemini']
    lower_rows = []
    for measure, source, field, digits in [
        ('Input elements used faithfully (0–100)', 'info_usage', 'mean_overall_faithfulness', 1),
        ('Source quotes preserved verbatim (share)', 'quotation', 'mean_preservation_rate', 2),
        ('Source quotes as indirect speech (share)', 'quotation', 'mean_indirect_rate', 2),
        ('5W1H elements in lead (of 6; Opus judge only)', 'lead', 'mean_5w1h_present', 2)]:
        for i, (condition, short) in enumerate([('skeleton_only', 'SO'), ('skeleton_plus_sip', 'SIP')]):
            row = [measure if i == 0 else '', short]
            for model in ['gpt54', 'gemini31']:
                for judge in ['claude', 'gemini']:
                    result = files[source].get((model, condition, judge))
                    value = number(result[field], digits) if result else '—'
                    row.append(value)
                    numeric_rows.append(['Further tasks', measure, short, model, judge, value])
            lower_rows.append(row)
    tex_file = os.path.join(out, 'tabB3_audit.tex')
    with open(tex_file, encoding='utf-8') as stream:
        text = stream.read()
    block = [r'\vspace{6pt}', r'\resizebox{\linewidth}{!}{%', r'\begin{tabular}{llllll}', r'\toprule',
             ' & '.join(texcell(cell) for cell in lower_header) + r' \\', r'\midrule']
    block += [' & '.join(texcell(cell) for cell in row) + r' \\' for row in lower_rows]
    block += [r'\bottomrule', r'\end{tabular}}']
    text = text.replace(r'\caption{', '\n'.join(block) + '\n' + r'\caption{', 1)
    with open(tex_file, 'w', encoding='utf-8') as stream:
        stream.write(text)
    with open(os.path.join(out, 'tabB3_audit.md'), 'a', encoding='utf-8') as stream:
        stream.write('\n| ' + ' | '.join(lower_header) + ' |\n' + '|' + '|'.join(['---'] * 6) + '|\n')
        for row in lower_rows:
            stream.write('| ' + ' | '.join(row) + ' |\n')
    with open(os.path.join(out, 'tabB3_audit.csv'), 'w', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(['Block', 'Measure', 'Condition', 'Model', 'Judge', 'Value'])
        writer.writerows(numeric_rows)
    record('tabB3_audit', [prefix + name + '.csv' for name in files] + ['paper_tables/scripts/tables_reference.py'],
           (len(numeric_rows), 6), generator_entry='tables_reference.tabB3_audit')
