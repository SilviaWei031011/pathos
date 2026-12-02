"""Appendix I case-study tables. Imported by make_tables.py."""
import os, json
import pandas as pd

CLS = ['anger', 'disgust', 'fear', 'joy', 'sadness', 'surprise', 'neutral']
HUMAN_Q = {1: 'More than 4,000 people have so far contacted a Foreign Office helpline',
           2: 'there have not been any confirmed UK deaths',
           3: 'trying to account for whole communities that have been devastated',
           4: 'We have got teams at the two main airports in Tokyo',
           5: '"Unless you are missing and presumed dead, they are not interested"',
           6: 'could not rule out a fuel rod meltdown',
           7: 'keep moving on until those hopes disappear',
           8: 'the death toll in the Miyagi region alone could top 10,000'}
SONNET_Q = {1: 'a catastrophic earthquake and tsunami tore through … the toll in the Miyagi region alone could ultimately exceed 10,000',
            2: 'a surge of anxious calls to the … emergency helpline',
            3: '"Thousands and thousands" of people were missing',
            4: 'survival in the main path of the tsunami destruction was unlikely',
            5: 'grounds for cautious hope that people could still be alive inside',
            6: 'raised the spectre of a fuel rod meltdown',
            7: 'Not all families had such relief',
            8: '"Unless you are missing and presumed dead, they are not interested"'}


def tabI1(ROOT, write, stats):
    ek = pd.read_csv(os.path.join(ROOT, 'results/emotion_dynamics/llm_judge/consensus_ekman7_K8.csv'))
    vad = pd.read_csv(os.path.join(ROOT, 'results/emotion_dynamics/llm_judge/consensus_vad_K8.csv'))
    def series(uid):
        e = ek[ek.article_uid == uid].sort_values('segment_idx'); v = vad[vad.article_uid == uid].sort_values('segment_idx')
        return [(int(r.segment_idx), float(vr.arousal), max(CLS, key=lambda c: r[c])) for (_, r), (_, vr) in zip(e.iterrows(), v.iterrows())]
    H = series('human__DAA_007'); S = series('sonnet46__skeleton_plus_sip__DAA_007'); O = series('sonnet46__skeleton_only__DAA_007')
    for (k, a, _), ref in zip(H, stats['caseA']['daa007_human']):
        assert abs(a - ref) < 0.001
    for (k, a, _), ref in zip(S, stats['caseA']['daa007_sonnet_sip']):
        assert abs(a - ref) < 0.001
    rows = []
    for (k, ha, hc), (_, sa, sc), (_, oa, _) in zip(H, S, O):
        rows.append({'Seg.': k, 'Human A': f'{ha:.2f}', 'Human dominant': hc, 'Human excerpt': HUMAN_Q[k],
                     'SIP A': f'{sa:.2f}', 'SIP dominant': sc, 'SIP excerpt': SONNET_Q[k], 'SO A': f'{oa:.2f}'})
    df = pd.DataFrame(rows)
    note = ('A = three-rater consensus arousal (0–1); dominant = category with the highest consensus score. Human = BBC News report DAA\\_007; SIP = Claude Sonnet 4.6, Skeleton-Plus-SIP (quoted in §5.6); '
            'SO A = arousal of the Claude Sonnet 4.6 Skeleton-Only article for the same reference article (the lighter line in Figure 3c). '
            'Excerpts are short quotations from the segment; ellipses mark omitted words. Peaks: human segment 8 (0.75); SIP segment 1 (0.77); SO segment 2 (0.82), the segment that carries the death toll in that version.')
    write('tabI1_caseA_segments', df, 'Case A (DAA\\_007): segment-by-segment arousal and dominant emotion for the human article and the Sonnet 4.6 SIP article, with the arousal of the Sonnet 4.6 SO article.',
          'tab:caseA', colspec='rrlp{0.26\\linewidth}rlp{0.26\\linewidth}r', note=note, star=True,
          sources=['results/emotion_dynamics/llm_judge/consensus_ekman7_K8.csv', 'results/emotion_dynamics/llm_judge/consensus_vad_K8.csv', 'paper_tables/stats.json'])


def tabI2(ROOT, write, stats):
    c = stats['caseB']
    DN = {'D1_positioning': 'Social/narrative positioning', 'D2_abstraction': 'Concreteness–abstraction', 'D3_temporal': 'Temporal immediacy', 'D4_framing': 'Interpretive framing'}
    rows = [{'Dimension': DN[d], 'Human': f'{c["human"][d]:.2f}', 'Qwen3-Max SO': f'{c["qwen_so"][d]:.2f}', 'Qwen3-Max SIP': f'{c["qwen_sip"][d]:.2f}'} for d in DN]
    df = pd.DataFrame(rows)
    note = ('Likert dimension scores (1–5, higher = farther) averaged over the three raters for the single reference article UCW\\_007 (Associated Press report on the Paris summit on security guarantees for Ukraine).')
    write('tabI2_caseB_scores', df, 'Case B (UCW\\_007): reader emotional distance of the human article and the two Qwen3-Max articles.',
          'tab:caseB', colspec='lrrr', note=note, sources=['paper_tables/stats.json'])
