"""Controlled sequential revision experiment. No API, no gold labels during extraction."""
from copy import deepcopy
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from storygraph.cluemend import Workspace, build
from storygraph.clue_schema import digest
from experiments.cluemend_score import read, evaluate

ROOT = Path(__file__).parent
DATA, OUT = ROOT / 'cluemend-data', ROOT / 'cluemend-results'


def anchor(text):
    return dict(start=0, end=len(text), quote=text)


def fact(key, value=True):
    return dict(scope='world', key=key, value=value)


def record(text, role, *, groups=None, effects=(), **extra):
    return {'claims': [dict(id=role, anchor=anchor(text), requires=groups or {},
                            effects=list(effects), **extra)]}


def station(beat, lookup):
    """Manually specified interpretations. Dynamic lookups for rules and anaphora."""
    i, t = int(beat['id']), beat['text']
    if i == 1:
        if '一枚' in t:
            return dict(choices=[dict(id='disc', options={'red': '红片', 'blue': '蓝片'},
                                      anchor=anchor(t))],
                        claims=[dict(id=x, anchor=anchor(t), effects=[fact(x)], when={'disc': x})
                                for x in ('red', 'blue')])
        return record(t, 'kit', effects=[fact(x, '空手' not in t) for x in ('red', 'blue')])
    if i == 2:
        return record(t, 'rules', entity='站', relation='校验',
                      fields={'gate': [['red', 'blue']], 'safe': [['red'], ['blue']],
                              'camera': [['red']]})
    if i in (3, 4, 5):
        device = {3: 'gate', 4: 'safe', 5: 'camera'}[i]
        rules = lookup(dict(kind='record', entity='站', relation='校验', fields=[device]))
        groups = {f'g{k}': list(map(fact, g)) for k, g in enumerate(rules[0]['fields'][device])}
        return record(t, device, groups=groups)
    if i == 6:
        item = 'card' if '明信片' in t else 'ticket'
        return record(t, 'find', entity='方临', relation='拾到', fields={'item': item},
                      effects=[fact('object', item)])
    if i == 7:
        answer = lookup(dict(kind='record', entity='方临', relation='拾到', fields=['item']))
        item = answer[-1]['fields']['item']
        return record(t, 'copy', groups={'source': [fact('object', item)]},
                      effects=[fact('has_code'), fact('copied_from', item)])
    if i == 8:
        return record(t, 'send', groups={'code': [fact('has_code')]})
    if i == 9:
        return record(t, 'credit', groups={'origin': [fact('copied_from', 'card')]})
    return record(t, 'light')


def fair(beat, lookup):
    i, t = int(beat['id']), beat['text']
    if i == 2:
        effects = [] if '都没能' in t else [fact('thread'), fact('sender', t[0])]
        return record(t, 'delivery', effects=effects)
    if i == 3:
        return record(t, 'ledger', groups={'origin': [fact('sender', '东' if '东库' in t else '西')]})
    if i == 4:
        if '鹤纹' in t:
            return dict(choices=[dict(id='pattern', options={'deer': '鹿纹', 'crane': '鹤纹'},
                                      anchor=anchor(t))],
                        claims=[dict(id=x, anchor=anchor(t), when={'pattern': x},
                                     requires={'thread': [fact('thread')]},
                                     effects=[fact('pattern', x)]) for x in ('deer', 'crane')])
        return record(t, 'embroider', groups={'thread': [fact('thread')]},
                      effects=[fact('pattern', 'deer')])
    chain = {6: (fact('pattern', 'deer'), 'voucher'), 8: (fact('voucher'), 'portrait'),
             10: (fact('portrait'), 'gift')}
    if i in chain:
        pre, product = chain[i]
        return record(t, product, groups={'requires': [pre]}, effects=[fact(product)])
    return record(t, 'background')


def manuscript(case):
    return [dict(id=str(i), text=t) for i, t in enumerate(case['beats'], 1)]


def run(case, variant):
    extractor = {'dev_A': station, 'dev_B': fair}[case['story']]
    model = 'manually-specified'
    parent, initial = build(case['story'], manuscript(case), extractor, model=model)
    workspace = Workspace(parent)
    for turn, row in enumerate(case['turns'], 1):
        # Observational diagnostic: compare meanings to a fresh deterministic
        # extraction, not to provenance stamps or labels. No extra extraction.
        output = deepcopy(workspace.snapshot['records'])
        edit = dict(id=str(row['target']), text=row['text'])
        if variant == 'target_only':
            # Disable context invalidation for this comparator only. Never alter
            # the author's real records. Simulate selection via frozen replies.
            saved = workspace.snapshot['records']

            def read(beat, lookup):
                if beat['id'] == edit['id']:
                    return extractor(beat, lookup)
                return deepcopy(saved[beat['id']])
        else:
            read = extractor
        def logged(beat, lookup):
            item = read(beat, lookup)
            output[beat['id']] = item
            return item

        result = workspace.propose(edit, logged, model=model, force=variant != 'incremental',
                                   strategy='symbolic')
        report = result['scope']
        if result['proposal'] is None:
            raise ValueError('Incomplete controlled trajectory; do not change its parent silently')
        if row['accept']:
            workspace.accept(result['proposal'])
        else:
            workspace.reject(result['proposal'])
        selected = result['audit']['update']['extracted'] if variant != 'target_only' else [edit['id']]
        yield dict(story=case['story'], turn=turn, target=edit['id'], accepted=row['accept'],
                   model=model, initial_records=len(initial['extracted']) if turn == 1 else 0,
                   extracted=selected, labels=report['labels'], stats=report['stats'],
                   record_hashes={eid: digest([r['claims'], r.get('choices', []), r.get('constraints', [])])
                                  for eid, r in output.items()},
                   parent=result['audit']['base'], resulting_head=workspace.snapshot['version'])


def gold_rows(cases):
    for case in cases:
        for turn, row in enumerate(case['turns'], 1):
            for i in range(1, len(case['beats']) + 1):
                if i == row['target']:
                    continue
                gold = 'REPAIR' if i in row['repair'] else 'REVIEW' if i in row['review'] else 'PRESERVE'
                yield case['story'], turn, i, gold, int(i in row['old_only']), int(i in row['far'])


def csv_file(path, header, rows):
    with path.open('w', encoding='utf8', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(header.split())
        writer.writerows(rows)


def main():
    cases = [json.loads(path.read_text(encoding='utf8')) for path in sorted(DATA.glob('dev_*.json'))]
    OUT.mkdir(exist_ok=True)
    csv_file(OUT / 'gold.csv', 'story turn beat label old_only far', gold_rows(cases))
    gold, flags = read(OUT / 'gold.csv')
    summary = {'scope': 'Hand-specified development trajectories, NOT a model benchmark',
               'input_digest': digest(cases), 'n': len(gold)}
    reference = {}
    for method in ('full', 'target_only', 'incremental'):
        results = [r for case in cases for r in run(case, method)]
        (OUT / f'{method}.json').write_text(json.dumps(results, ensure_ascii=False, indent=2)+'\n')
        predictions = {(r['story'], str(r['turn']), eid): label for r in results
                       for eid, label in r['labels'].items()}
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'pred.csv'
            csv_file(path, 'story turn beat label', ((*k, v) for k, v in predictions.items()))
            metrics, _ = evaluate(gold, flags, path)
        metrics.pop('file')
        metrics['wrong'] = [list(k) + [v, predictions.get(k)] for k, v in gold.items()
                            if predictions.get(k) != v]
        metrics['initial_records'] = sum(r['initial_records'] for r in results)
        metrics['refreshed_records'] = sum(len(r['extracted']) for r in results)
        mismatches = []
        for row in results:
            for eid, value in row['record_hashes'].items():
                key = (row['story'], row['turn'], eid)
                if method == 'full':
                    reference[key] = value
                elif eid not in row['extracted'] and reference[key] != value:
                    mismatches.append(key)
        metrics['reused_records'] = sum(len(r['record_hashes']) - len(r['extracted']) for r in results)
        metrics['reuse_disagrees_with_full'] = mismatches
        summary[method] = metrics
        print(method, metrics['refreshed_records'], metrics['wrong'])
    (OUT / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2)+'\n')


if __name__ == '__main__':
    main()
