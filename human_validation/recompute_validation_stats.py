#!/usr/bin/env python3
"""Recompute validation statistics from the four CSV files beside this script.

Inputs: responses_P01-P07.csv, expectations.csv, allocation.csv, task_mapping.csv.
Usage: python3 recompute_validation_stats.py
Outputs: recomputed/summary_by_study_recomputed.csv and
         recomputed/ai_impression_recomputed.csv.

Responses are compared on canonical A/B sides. Machine ties are omitted from
prediction-agreement denominators and directional majority counts. Reliability
uses every observed canonical judgment, including machine-tied units: nominal
Krippendorff alpha on task-by-annotator matrices, with task-by-dimension units for
pooled D1-D4 rows and unassigned annotators treated as missing. Three or four of
four votes establish a majority; two votes on each side constitute a tie.
Intervals are Wilson 95%; p-values are two-sided exact binomial tests against
0.5, calculated per participant-task judgment without dependence correction.

AI source accuracy is defined only for human-LLM pairs, using the actual LLM side
from task_mapping.csv. Cross-tabulations instead compare two human choices.
RDP comparisons use the selected farther-distance side. EDG includes separately
labelled comparisons against both the fewer-emotion side (opposite the richer
choice) and the directly selected richer side. These are distinct estimands.
Pooled cross-tabulations sum individual counts across pair types. Source accuracy
is never assigned to homogeneous pairs or their pooled all-pairs category.
The script does not read article text or any files outside these four inputs.
"""
from collections import Counter, defaultdict
import csv
import json
import math
from pathlib import Path
import re
import sys

import pandas as pd
from scipy.stats import binomtest, norm

STUDIES = {1: 'RDP', 2: 'SIP', 3: 'ARP', 4: 'EDG'}
DIMENSIONS = ['D1', 'D2', 'D3', 'D4']
PAIR_TYPES = ['human_llm', 'human_human', 'llm_llm']
REQUIRED_JUDGMENTS = {1: DIMENSIONS + ['ai_impression'], 2: DIMENSIONS,
                      3: ['higher_arousal'], 4: ['richer_emotion', 'ai_impression']}
AI_USE_VALUES = {'independent_confirmed', 'human_independent', 'ai_language_help', 'ai_direct'}
SUMMARY_COLUMNS = ['study', 'judgment', 'pair_type', 'n_tasks', 'n_judgments',
                   'agree_n', 'agree_share', 'wilson_low', 'wilson_high', 'binomial_p',
                   'majority_agree_n', 'majority_tie_n', 'alpha']
AI_COLUMNS = ['row_type', 'metric', 'study', 'judgment', 'pair_type', 'n_tasks',
              'n_judgments', 'displayed_A_n', 'displayed_B_n', 'canonical_A_n',
              'canonical_B_n', 'selected_human_n', 'selected_gpt54_n', 'correct_n',
              'correct_share', 'wilson_low', 'wilson_high', 'binomial_p',
              'majority_correct_n', 'majority_tie_n', 'alpha', 'comparison_rule',
              'ai_A_comparison_A_n', 'ai_A_comparison_B_n', 'ai_B_comparison_A_n',
              'ai_B_comparison_B_n', 'same_n', 'different_n', 'same_share',
              'same_wilson_low', 'same_wilson_high', 'same_binomial_p',
              'ai_side_equals_fewer_categories_n', 'ai_side_equals_farther_distance_n',
              'share', 'llm_named_as_ai_n', 'llm_named_as_ai_share']
SCHEMAS = {
    'responses_P01-P07.csv': ['participant', 'experiment', 'task_id', 'judgment',
                             'displayed_answer', 'canonical_answer', 'expected_canonical',
                             'agrees_with_expected', 'ai_use_check'],
    'expectations.csv': ['task_id', 'judgment', 'expected_canonical'],
    'allocation.csv': ['participant', 'task_id', 'sides_swapped'],
    'task_mapping.csv': ['experiment_id', 'task_id', 'task_type', 'pair_type',
                         'canonical_side', 'article_id', 'manifest_article_id',
                         'reference_article_id', 'source', 'model', 'condition',
                         'text_kind', 'generated_text_path', 'human_source_metadata_path',
                         'display_excerpt_order', 'segment_id', 'original_segment_index',
                         'linked_comparison_ids', 'paired_task_ids'],
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_input(directory, name):
    with (directory / name).open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        require(reader.fieldnames is not None and
                len(reader.fieldnames) == len(set(reader.fieldnames)) and
                set(reader.fieldnames) == set(SCHEMAS[name]), 'Unexpected schema: ' + name)
        rows = list(reader)
    require(bool(rows), 'Empty input: ' + name)
    require(all(None not in row and all(value is not None for value in row.values()) for row in rows),
            'Malformed CSV row: ' + name)
    return rows


def nominal_alpha(matrix):
    """Standard nominal coincidence alpha; rows are units and blanks are missing.

    Each unit with m >= 2 contributes n_c*(n_d-I[c=d])/(m-1) ordered
    coincidences. Singleton units do not enter the marginals. The ratio of
    off-diagonal observed to expected coincidences gives 1-alpha. An absent
    expected disagreement is undefined, returned as NaN.
    """
    marginal = Counter()
    observed = 0.0
    for row in matrix:
        values = [value for value in row if value is not None and
                  not pd.isna(value) and value != '']
        count = len(values)
        if count < 2:
            continue
        categories = Counter(values)
        marginal.update(categories)
        observed += (count * count - sum(n * n for n in categories.values())) / (count - 1)
    total = sum(marginal.values())
    if total < 2:
        return math.nan
    expected = (total * total - sum(n * n for n in marginal.values())) / (total - 1)
    return 1 - observed / expected if expected else math.nan


def proportion(k, n):
    require(0 <= k <= n, 'Invalid binomial counts')
    if n == 0:
        return dict(agree_n=k, n_judgments=n, agree_share=math.nan,
                    wilson_low=math.nan, wilson_high=math.nan, binomial_p=math.nan)
    share = k / n
    z = float(norm.ppf(0.975))
    denominator = 1 + z * z / n
    center = (share + z * z / (2 * n)) / denominator
    radius = z * math.sqrt(share * (1 - share) / n + z * z / (4 * n * n)) / denominator
    return dict(agree_n=k, n_judgments=n, agree_share=share,
                wilson_low=max(0.0, center - radius), wilson_high=min(1.0, center + radius),
                binomial_p=float(binomtest(k, n, p=0.5, alternative='two-sided').pvalue))


def parse_mapping(rows):
    """Validate repeated segment metadata before reducing to task/side metadata."""
    varying = {'display_excerpt_order', 'segment_id', 'original_segment_index'}
    stable_columns = [column for column in SCHEMAS['task_mapping.csv'] if column not in varying]
    side_rows = defaultdict(list)
    seen_segments = set()
    for row in rows:
        require(row['canonical_side'] in {'A', 'B'}, 'Unknown mapping canonical side')
        require(row['source'] in {'human', 'llm'}, 'Unknown mapping source')
        require(row['experiment_id'] in {'1', '2', '3', '4'}, 'Unknown mapping experiment')
        key = (row['task_id'], row['canonical_side'], row['segment_id'])
        require(key not in seen_segments, 'Duplicate mapping segment key: ' + str(key))
        seen_segments.add(key)
        side_rows[key[:2]].append(row)
    sides = {}
    for key, group in side_rows.items():
        for column in stable_columns:
            require(len({row[column] for row in group}) == 1,
                    'Inconsistent segment metadata: {} {}'.format(key, column))
        sides[key] = {column: group[0][column] for column in stable_columns}
    task_ids = {task for task, _ in sides}
    tasks = {}
    for task_id in sorted(task_ids):
        require((task_id, 'A') in sides and (task_id, 'B') in sides, 'Mapping must contain both task sides')
        left, right = sides[(task_id, 'A')], sides[(task_id, 'B')]
        for field in ['experiment_id', 'task_type', 'pair_type', 'linked_comparison_ids', 'paired_task_ids']:
            require(left[field] == right[field], 'Conflicting task metadata: {} {}'.format(task_id, field))
        experiment = int(left['experiment_id'])
        prefix = {1: 'RDP', 2: 'SIPD', 3: 'ARP', 4: 'EDG'}[experiment]
        require(bool(re.fullmatch(prefix + r'\d{3}', task_id)), 'Task prefix disagrees with experiment')
        source_types = [left['source'], right['source']]
        pair_type = left['pair_type']
        if experiment in {1, 4}:
            actual_type = 'human_llm' if len(set(source_types)) == 2 else source_types[0] + '_' + source_types[0]
            require(pair_type == actual_type, 'Pair type disagrees with source metadata: ' + task_id)
        if experiment == 2:
            require(pair_type == 'so_sip' and set(source_types) == {'llm'} and
                    {left['condition'], right['condition']} == {'skeleton_only', 'skeleton_plus_sip'},
                    'Invalid matched condition metadata: ' + task_id)
        if experiment == 3:
            require(pair_type == 'same_article_high_low_regions' and
                    left['source'] == right['source'] and left['model'] == right['model'] and
                    left['article_id'] == right['article_id'], 'Invalid within-article mapping: ' + task_id)
        tasks[task_id] = dict(experiment=experiment, study=STUDIES[experiment], pair_type=pair_type,
                              sides={'A': left, 'B': right}, linked_comparison_ids=left['linked_comparison_ids'],
                              paired_task_ids=left['paired_task_ids'])
    return tasks


def arousal_comparison_count(tasks):
    """Derive distinct comparison IDs and verify one human/one LLM task each."""
    comparisons = defaultdict(set)
    declared_partners = {}
    for task_id, task in tasks.items():
        if task['study'] != 'ARP':
            require(not task['linked_comparison_ids'] and not task['paired_task_ids'],
                    'Non-ARP task declares arousal comparisons')
            continue
        ids = task['linked_comparison_ids'].split('|') if task['linked_comparison_ids'] else []
        partners = task['paired_task_ids'].split('|') if task['paired_task_ids'] else []
        require(bool(ids) and len(ids) == len(set(ids)), 'ARP comparison IDs must be unique and nonempty')
        require(len(partners) == len(set(partners)) and bool(partners), 'ARP partners must be unique and nonempty')
        declared_partners[task_id] = set(partners)
        for comparison_id in ids:
            require(bool(re.fullmatch(r'APC\d+', comparison_id)), 'Malformed arousal comparison ID')
            comparisons[comparison_id].add(task_id)
    actual_partners = defaultdict(set)
    for comparison_id, pair in comparisons.items():
        require(len(pair) == 2, 'Arousal comparison needs exactly two distinct tasks: ' + comparison_id)
        first, second = sorted(pair)
        require({tasks[first]['sides']['A']['source'], tasks[second]['sides']['A']['source']} == {'human', 'llm'},
                'Arousal comparison needs one human and one LLM task: ' + comparison_id)
        require(tasks[first]['sides']['A']['reference_article_id'] == tasks[second]['sides']['A']['reference_article_id'],
                'Arousal comparison reference IDs disagree: ' + comparison_id)
        actual_partners[first].add(second)
        actual_partners[second].add(first)
    require(dict(actual_partners) == declared_partners, 'Arousal partner declarations disagree with comparisons')
    return len(comparisons)


def validated_inputs(directory):
    mapping = read_input(directory, 'task_mapping.csv')
    tasks = parse_mapping(mapping)
    expectations = read_input(directory, 'expectations.csv')
    expected = {}
    for row in expectations:
        key = (row['task_id'], row['judgment'])
        require(key not in expected and row['task_id'] in tasks, 'Duplicate or unknown expectation key')
        require(row['expected_canonical'] in {'', 'A', 'B'}, 'Invalid expected canonical side')
        require(row['judgment'] != 'ai_impression' or row['expected_canonical'] == '',
                'AI impression expectation must remain separate from source accuracy')
        expected[key] = row['expected_canonical']
    needed_expectations = {(task_id, judgment) for task_id, task in tasks.items()
                           for judgment in REQUIRED_JUDGMENTS[task['experiment']]}
    require(set(expected) == needed_expectations, 'Missing or unexpected task expectations')
    allocations = read_input(directory, 'allocation.csv')
    allocation = {}
    task_participants = defaultdict(set)
    for row in allocations:
        key = (row['participant'], row['task_id'])
        require(key not in allocation and row['task_id'] in tasks, 'Duplicate or unknown allocation key')
        require(bool(re.fullmatch(r'P\d+', row['participant'])), 'Malformed participant code')
        require(row['sides_swapped'] in {'0', '1'}, 'Invalid sides_swapped value')
        allocation[key] = row['sides_swapped'] == '1'
        task_participants[row['task_id']].add(row['participant'])
    require(set(task_participants) == set(tasks) and all(len(p) == 4 for p in task_participants.values()),
            'Every mapped task requires exactly four assigned participants')
    require({participant for participant, _ in allocation} == {'P01', 'P02', 'P03', 'P04', 'P05', 'P06', 'P07'},
            'Allocation participant codes must be exactly P01 through P07')
    responses = read_input(directory, 'responses_P01-P07.csv')
    response_keys = set()
    submission_ai = defaultdict(set)
    for row in responses:
        task_id, participant, judgment = row['task_id'], row['participant'], row['judgment']
        key = (participant, task_id, judgment)
        require(key not in response_keys, 'Duplicate response key: ' + str(key))
        response_keys.add(key)
        require((participant, task_id) in allocation and (task_id, judgment) in expected,
                'Response is unassigned or has an unknown judgment')
        task = tasks[task_id]
        require(row['experiment'] == str(task['experiment']), 'Response experiment disagrees with mapping')
        require(row['displayed_answer'] in {'A', 'B'} and row['canonical_answer'] in {'A', 'B'},
                'Invalid response side')
        canonical = {'A': 'B', 'B': 'A'}[row['displayed_answer']] if allocation[(participant, task_id)] else row['displayed_answer']
        require(row['canonical_answer'] == canonical, 'Displayed-to-canonical swap mismatch: ' + str(key))
        target = expected[(task_id, judgment)]
        require(row['expected_canonical'] == target, 'Response expectation disagrees with expectations.csv')
        agreement = str(int(canonical == target)) if target else ''
        require(row['agrees_with_expected'] == agreement, 'Response agreement indicator is inconsistent')
        require(row['ai_use_check'] in AI_USE_VALUES, 'Unknown ai_use_check value')
        submission_ai[(participant, task_id)].add(row['ai_use_check'])
        row.update(study=task['study'], pair_type=task['pair_type'],
                   source=task['sides'][canonical]['source'], model=task['sides'][canonical]['model'])
    needed_responses = {(person, task_id, judgment) for person, task_id in allocation
                        for judgment in REQUIRED_JUDGMENTS[tasks[task_id]['experiment']]}
    require(response_keys == needed_responses, 'Missing or unexpected participant-task judgments')
    require(all(len(values) == 1 for values in submission_ai.values()), 'Inconsistent per-task ai_use_check values')
    return pd.DataFrame(responses), tasks, sorted({person for person, _ in allocation}), arousal_comparison_count(tasks)


def llm_side(task):
    require(task['pair_type'] == 'human_llm', 'Source accuracy is defined only for human-LLM pairs')
    choices = [side for side, meta in task['sides'].items() if meta['source'] == 'llm']
    require(len(choices) == 1, 'Expected exactly one LLM side')
    if task['study'] == 'EDG':
        require(task['sides'][choices[0]]['model'] == 'gpt54', 'EDG mixed-pair LLM must be GPT-5.4')
    return choices[0]


def select_group(data, study, judgment, pair_type):
    judgments = DIMENSIONS if judgment == 'D1-D4' else [judgment]
    group = data[(data['study'] == study) & data['judgment'].isin(judgments)].copy()
    if pair_type != 'all':
        group = group[group['pair_type'] == pair_type]
    require(len(group) > 0, 'Empty requested analysis group')
    return group


def agreement_summary(data, tasks, participants, study, judgment, pair_type, source_accuracy=False):
    group = select_group(data, study, judgment, pair_type)
    matrix = group.pivot(index=['task_id', 'judgment'], columns='participant', values='canonical_answer')
    matrix = matrix.reindex(columns=participants)
    alpha = nominal_alpha(matrix.to_numpy())
    group['target'] = ([llm_side(tasks[t]) for t in group['task_id']] if source_accuracy
                       else group['expected_canonical'])
    directional = group[group['target'].isin(['A', 'B'])]
    stats = proportion(int((directional['canonical_answer'] == directional['target']).sum()), len(directional))
    majority_agree = majority_tie = 0
    for _, unit in directional.groupby(['task_id', 'judgment'], sort=True):
        require(len(unit) == 4 and unit['target'].nunique() == 1, 'Invalid four-vote directional unit')
        counts = Counter(unit['canonical_answer'])
        majority = 'A' if counts['A'] >= 3 else 'B' if counts['B'] >= 3 else ''
        majority_tie += int(not majority)
        majority_agree += int(majority == unit['target'].iloc[0])
    return dict(study=study, judgment=judgment, pair_type=pair_type,
                n_tasks=len(directional[['task_id', 'judgment']].drop_duplicates()),
                **stats, majority_agree_n=majority_agree, majority_tie_n=majority_tie, alpha=alpha)


def source_rows(data, tasks, participants, study):
    rows = []
    for pair_type in PAIR_TYPES:
        group = select_group(data, study, 'ai_impression', pair_type)
        row = dict(row_type='source_identification_summary' if pair_type == 'human_llm' else 'source_selection_distribution',
                   metric='ai_source_identification' if pair_type == 'human_llm' else 'ai_side_selection',
                   study=study, judgment='ai_impression', pair_type=pair_type,
                   n_tasks=group['task_id'].nunique(), n_judgments=len(group),
                   displayed_A_n=int((group['displayed_answer'] == 'A').sum()),
                   displayed_B_n=int((group['displayed_answer'] == 'B').sum()),
                   canonical_A_n=int((group['canonical_answer'] == 'A').sum()),
                   canonical_B_n=int((group['canonical_answer'] == 'B').sum()),
                   selected_human_n=int((group['source'] == 'human').sum()),
                   selected_gpt54_n=int((group['model'] == 'gpt54').sum()))
        if pair_type == 'human_llm':
            stats = agreement_summary(data, tasks, participants, study, 'ai_impression', pair_type, source_accuracy=True)
            row.update(correct_n=stats['agree_n'], correct_share=stats['agree_share'],
                       **{field: stats[field] for field in ['wilson_low', 'wilson_high', 'binomial_p', 'majority_tie_n', 'alpha']},
                       majority_correct_n=stats['majority_agree_n'])
        rows.append(row)
    return rows


def paired_comparison(data, study, judgment, rule):
    require(rule in {'opposite_richer_emotion', 'selected_farther_distance', 'selected_richer_emotion'},
            'Unknown cross-tabulation comparison rule')
    subset = data[data['study'] == study]
    keys = ['participant', 'task_id']
    ai = subset[subset['judgment'] == 'ai_impression'][keys + ['canonical_answer', 'pair_type']]
    main = subset[subset['judgment'] == judgment][keys + ['canonical_answer', 'pair_type']]
    require(not ai.duplicated(keys).any() and not main.duplicated(keys).any(), 'Duplicate cross-tabulation join key')
    require(set(ai[keys].itertuples(index=False, name=None)) == set(main[keys].itertuples(index=False, name=None)),
            'Missing paired AI/main judgment')
    pairs = ai.merge(main, on=keys, how='outer', validate='one_to_one', suffixes=('_ai', '_main'))
    require(len(pairs) > 0 and (pairs['pair_type_ai'] == pairs['pair_type_main']).all(), 'Invalid paired task metadata')
    pairs['ai_side'] = pairs['canonical_answer_ai']
    pairs['comparison_side'] = (pairs['canonical_answer_main'].map({'A': 'B', 'B': 'A'})
                                if rule == 'opposite_richer_emotion' else pairs['canonical_answer_main'])
    pairs['pair_type'] = pairs['pair_type_ai']
    return pairs


def cross_rows(data, tasks, study, judgment, rule, pooled=False):
    pairs = paired_comparison(data, study, judgment, rule)
    metric = {'opposite_richer_emotion': 'ai_side_vs_fewer_emotions',
              'selected_richer_emotion': 'ai_side_vs_richer_emotions',
              'selected_farther_distance': 'ai_side_vs_farther_distance'}[rule]
    rows = []
    for pair_type in PAIR_TYPES + (['all'] if pooled else []):
        group = pairs if pair_type == 'all' else pairs[pairs['pair_type'] == pair_type]
        require(len(group) > 0, 'Empty cross-tabulation group')
        row = dict(row_type='judgment_cross_pooled' if pooled else
                            'judgment_cross_summary' if pair_type == 'human_llm' else 'judgment_cross_distribution',
                   metric=metric, study=study, judgment=judgment, pair_type=pair_type,
                   comparison_rule=rule, n_tasks=group['task_id'].nunique(), n_judgments=len(group))
        for ai_side in ['A', 'B']:
            for comparison_side in ['A', 'B']:
                row['ai_{}_comparison_{}_n'.format(ai_side, comparison_side)] = int(
                    ((group['ai_side'] == ai_side) & (group['comparison_side'] == comparison_side)).sum())
        if pooled or pair_type == 'human_llm':
            same = int((group['ai_side'] == group['comparison_side']).sum())
            stats = proportion(same, len(group))
            row.update(same_n=same, different_n=len(group) - same, same_share=stats['agree_share'],
                       same_wilson_low=stats['wilson_low'], same_wilson_high=stats['wilson_high'],
                       same_binomial_p=stats['binomial_p'])
            if pooled:
                row.update(share=stats['agree_share'], **{field: stats[field] for field in ['wilson_low', 'wilson_high', 'binomial_p']})
                if rule == 'opposite_richer_emotion':
                    row['ai_side_equals_fewer_categories_n'] = same
                elif rule == 'selected_farther_distance':
                    row['ai_side_equals_farther_distance_n'] = same
                if pair_type == 'human_llm':
                    named = sum(item.ai_side == llm_side(tasks[item.task_id]) for item in group.itertuples(index=False))
                    row.update(llm_named_as_ai_n=named, llm_named_as_ai_share=named / len(group))
        rows.append(row)
    return rows


def recompute(directory):
    data, tasks, participants, comparisons = validated_inputs(directory)
    configs = [('ARP', 'higher_arousal', 'all')]
    configs += [('EDG', 'richer_emotion', pair) for pair in PAIR_TYPES + ['all']]
    configs += [('RDP', dimension, pair) for dimension in DIMENSIONS + ['D1-D4'] for pair in PAIR_TYPES + ['all']]
    configs += [('SIP', dimension, 'so_sip') for dimension in DIMENSIONS + ['D1-D4']]
    summary = [agreement_summary(data, tasks, participants, *config) for config in configs]
    ai = source_rows(data, tasks, participants, 'EDG')
    ai += cross_rows(data, tasks, 'EDG', 'richer_emotion', 'opposite_richer_emotion')
    ai += source_rows(data, tasks, participants, 'RDP')
    for dimension in DIMENSIONS:
        ai += cross_rows(data, tasks, 'RDP', dimension, 'selected_farther_distance')
    for dimension in DIMENSIONS:
        ai += cross_rows(data, tasks, 'RDP', dimension, 'selected_farther_distance', pooled=True)
    ai += cross_rows(data, tasks, 'EDG', 'richer_emotion', 'opposite_richer_emotion', pooled=True)
    ai += cross_rows(data, tasks, 'EDG', 'richer_emotion', 'selected_richer_emotion', pooled=True)
    output = directory / 'recomputed'
    names = {'summary_by_study_recomputed.csv', 'ai_impression_recomputed.csv'}
    require(not output.exists() or all(path.name in names for path in output.iterdir()),
            'Output directory contains unexpected files; no files were removed')
    output.mkdir(exist_ok=True)
    pd.DataFrame(summary, columns=SUMMARY_COLUMNS).to_csv(output / 'summary_by_study_recomputed.csv',
                                                        index=False, encoding='utf-8', float_format='%.15g')
    pd.DataFrame([{column: row.get(column, '') for column in AI_COLUMNS} for row in ai],
                 columns=AI_COLUMNS).to_csv(output / 'ai_impression_recomputed.csv',
                                           index=False, encoding='utf-8', float_format='%.15g')
    return dict(arousal_comparison_count=comparisons, summary_rows=len(summary), ai_impression_rows=len(ai),
                valid_judgments=len(data), complete_submission_rows=data[['participant', 'task_id']].drop_duplicates().shape[0],
                ai_use_check_submission_counts=data.drop_duplicates(['participant', 'task_id'])['ai_use_check'].value_counts().to_dict(),
                excluded_submission_rows=0)


def main():
    require(len(sys.argv) == 1, 'Usage: python3 recompute_validation_stats.py')
    result = recompute(Path(__file__).resolve().parent)
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
