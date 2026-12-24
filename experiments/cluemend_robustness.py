"""Hold prose, edit, target set and gold fixed. Remove evidence, never labels.

Mechanism stress test on development items. No API calls or model scores.
"""
from collections import Counter
from copy import deepcopy
import json
from random import Random
from statistics import mean

from experiments.cluemend_dev import DATA, OUT, manuscript, station, fair, gold_rows
from storygraph.cluemend import build, refresh, scope

SEEDS = (17, 53, 101)


def rows():
    for path in sorted(DATA.glob('dev_*.json')):
        case = json.loads(path.read_text(encoding='utf8'))
        extractor = {'dev_A': station, 'dev_B': fair}[case['story']]
        parent, _ = build(case['story'], manuscript(case), extractor, model='manual')
        for turn, edit in enumerate(case['turns'], 1):
            target = str(edit['target'])
            child, _ = refresh(parent, dict(id=target, text=edit['text']), extractor, model='manual')
            yield case['story'], turn, parent, child, target
            if edit['accept']:
                parent = child


def mask(pair, targets):
    # Copy both sides; preserve claim/group alignment and the underlying reading space.
    before, after = deepcopy(pair)
    for snapshot in (before, after):
        for eid, record in snapshot['records'].items():
            for c in record['claims']:
                for g in list(c.get('requires', {})):
                    if (eid, c['id'], g) in targets:
                        del c['requires'][g]
    return before, after


def main():
    trials = list(rows())
    gold = {(s, t, str(i)): y for s, t, i, y, *_ in gold_rows(
        [json.loads(p.read_text(encoding='utf8')) for p in sorted(DATA.glob('dev_*.json'))])}
    # One mask per story across all turns. Keep the same prefix for 25% and 50%.
    universe = {}
    for s, _, before, after, _ in trials:
        universe.setdefault(s, set()).update(
            (eid, c['id'], g) for version in (before, after) for eid, r in version['records'].items()
            for c in r['claims'] for g in c.get('requires', {}))
    runs = []
    for seed in SEEDS:
        rng = Random(seed)
        pools = {s: rng.sample(sorted(keys), len(keys)) for s, keys in universe.items()}
        for pct in (0, 25, 50):
            if not pct and seed != SEEDS[0]:
                continue
            masked = {s: pool[:round(len(pool)*pct/100)] for s, pool in pools.items()}
            counts, mistakes = Counter(), []
            for s, t, before, after, target in trials:
                x, y = mask((before, after), masked[s])
                result = scope(x, y, target, strategy='symbolic')
                for eid, label in result['labels'].items():
                    if eid in result['incomplete']:
                        label = 'INCOMPLETE'
                    truth = gold[s, t, eid]
                    counts['total'] += 1
                    counts['complete'] += label != 'INCOMPLETE'
                    counts['correct'] += label == truth
                    counts['missed_repair'] += truth == 'REPAIR' and label == 'PRESERVE'
                    counts['wrong_definitive'] += label in ('REPAIR', 'PRESERVE') and label != truth
                    if truth != label:
                        mistakes.append([s, t, eid, truth, label])
            runs.append(dict(seed=seed, percent=pct, removed=masked, counts=counts, errors=mistakes))
    means = {p: {k: mean(r['counts'][k] for r in runs if r['percent'] == p)
                 for k in runs[0]['counts']} for p in (0, 25, 50)}
    report = dict(protocol='Fixed structured dev evidence. Drop complete prerequisite groups on both '
                  'sides of all edits, sampled by (beat,claim,group) without replacement per story. '
                  'Round per story. Repeated masks are NOT independent stories.',
                  population={s: len(keys) for s, keys in universe.items()}, means=means, runs=runs)
    OUT.mkdir(exist_ok=True)
    (OUT/'robustness.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    print(means)


if __name__ == '__main__':
    main()
