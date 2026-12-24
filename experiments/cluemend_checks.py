"""Controlled diagnostics for §4.4 and A.5: inherited rule error vs spurious option.

The readers use supplied answers, not real model calls or measured token prices.
"""
from pathlib import Path
import json

from storygraph.cluemend import build, Workspace
from storygraph.clue_scope import scope
from experiments.cluemend_dev import anchor, fact, record

BEATS = [dict(id=str(i), text=t) for i, t in enumerate([
    'Mira takes both keys.',
    'Either key opens the gate. Mira opens it.',
    'Both keys are required to open the chest. Mira opens it.',
    'Only the left key opens the drawer. Mira opens it.'], 1)]
EDIT = dict(id='1', text='Mira takes exactly one of the two keys.')


def extractor(*, inherited_error=False, impossible_option=False):
    def extract(beat, lookup):
        eid, text = beat['id'], beat['text']
        if eid == '1':
            if 'both keys' in text:
                return record(text, 'take', effects=[fact('L'), fact('R')])
            alternatives = {'L': 'left', 'R': 'right'}
            if impossible_option:
                alternatives['N'] = 'neither'
            return dict(choices=[dict(id='key', options=alternatives, anchor=anchor(text))],
                        claims=[dict(id=x, anchor=anchor(text), when={'key': x}, effects=[fact(x)])
                                for x in ('L', 'R')])
        if eid == '2' or eid == '3' and inherited_error:
            groups = {'either': [fact('L'), fact('R')]}
        elif eid == '3':
            groups = {'left': [fact('L')], 'right': [fact('R')]}
        else:
            groups = {'left': [fact('L')]}
        return record(text, 'open', groups=groups)
    return extract


def read_rule(request):
    by_wording = 'Both keys' in request['text']
    return dict(claim='open', groups=[[0], [1]] if by_wording else [[0, 1]],
                anchor=anchor(request['text']))


def read_options(request):
    text = request['evidence'][0]['text']
    start = text.index('exactly one')
    return dict(refuted=[dict(option='N', reason='Exactly one excludes taking neither.',
                              evidence=0, anchor=dict(start=start, end=start+11, quote='exactly one'))])


def main():
    parent, _ = build('locks', BEATS, extractor(inherited_error=True), model='scripted_A')
    baseline, _ = build('locks', BEATS, extractor(), model='scripted_B')
    rows = {}
    for name, budget, options in [('inherit', 0, 0), ('one_check', 1, 0), ('two_checks', 2, 0),
                                  ('rebuild', 0, 0), ('spurious', 0, 0), ('restrict', 0, 1)]:
        w = Workspace(parent if name in ('inherit', 'one_check', 'two_checks') else baseline)
        result = w.propose(EDIT, extractor(impossible_option=name in ('spurious', 'restrict')),
                           model='scripted_B', handoff=True, rule_budget=budget,
                           option_budget=options, read_rule=read_rule, read_options=read_options,
                           count_tokens=lambda request: 1, strategy='symbolic')
        committed = w.accept(result['proposal'])
        unchanged = scope(committed, committed, None)
        rows[name] = dict(labels=result['scope']['labels'], checks=result['audit']['rules'],
                          options=result['audit']['options'], feasible=result['scope']['stats']['feasible'],
                          unchanged_new_losses=[k for k, v in unchanged['details'].items() if v['possible']])
        print(name, rows[name]['labels'])
    report = dict(description='Synthetic deterministic calls, costs fixed to 1 for tie order. '
                  'All measurements here are logic checks, not model or cost estimates.',
                  beats=BEATS, edit=EDIT, results=rows)
    path = Path(__file__).parent / 'cluemend-results' / 'checks.json'
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')


if __name__ == '__main__':
    main()
