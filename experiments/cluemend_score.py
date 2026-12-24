"""Offline paired evaluation. Usage: python score.py gold.csv pred.csv [other.csv]."""
import csv
import json
import random
import sys
from collections import Counter, defaultdict

LABELS = ('REPAIR', 'REVIEW', 'PRESERVE')
MISS = 'INCOMPLETE'
KEY = ('story', 'turn', 'beat')
N, SEED = 10000, 2026


def read(path, gold=None):
    rows, flags = {}, {}
    with open(path, encoding='utf-8-sig', newline='') as f:
        source = csv.DictReader(f, strict=True)
        columns = source.fieldnames or []
        if len(set(columns)) != len(columns) or not set(KEY + ('label',)) <= set(columns):
            raise ValueError(f'{path}: expected unique headers including story,turn,beat,label')
        if gold is None:
            flags = {name: set() for name in ('old_only', 'far') if name in columns}
        for row in source:
            loc = f'{path}:{source.line_num}'
            if None in row or None in row.values():
                raise ValueError(f'{loc}: inconsistent column count')
            k = tuple(row[c].strip() for c in KEY)
            if not all(k) or k in rows:
                raise ValueError(f'{loc}: empty or duplicate key {k}')
            y = row['label'].strip()
            if gold is not None:
                if k not in gold:
                    raise ValueError(f'{loc}: unexpected key {k}')
                y = y or MISS
            if y not in LABELS and not (gold is not None and y == MISS):
                raise ValueError(f'{loc}: invalid label {y!r}')
            rows[k] = y
            for name, keys in flags.items():
                flag = row[name].strip()
                required = 'REPAIR' if name == 'far' else 'REVIEW'
                if flag not in ('', '0', '1') or (flag == '1' and y != required):
                    raise ValueError(f'{loc}: invalid {name} for {y}')
                if flag == '1':
                    keys.add(k)
    if gold is None and not rows:
        raise ValueError('empty gold')
    return rows, flags


def ratio(a, b):
    return a / b if b else None


def f1s(stats):
    # Each denominator is gold count + predicted count; missing answers only add gold.
    return [2 * a / b if b else 0.0 for a, b in zip(stats[:3], stats[3:])]


def evaluate(gold, flags, path):
    rows, _ = read(path, gold)
    pred = {k: rows.get(k, MISS) for k in gold}
    counts = Counter(pred.values())
    totals = Counter(gold.values())
    turns = {k[:2] for k in gold}
    failed = {k[:2] for k in gold if gold[k] != pred[k]}
    blocked = sum(gold[k] == 'PRESERVE' and pred[k] != 'PRESERVE' for k in gold)
    missed = sum(gold[k] == 'REPAIR' and pred[k] == 'PRESERVE' for k in gold)
    cluster = defaultdict(lambda: [0] * 6)
    for k, a in gold.items():
        b, v = pred[k], cluster[k[0]]
        i = LABELS.index(a)
        v[i] += int(a == b)
        v[i + 3] += 1
        if b != MISS:
            v[LABELS.index(b) + 3] += 1
    stats = list(map(sum, zip(*cluster.values())))
    f = f1s(stats)
    n = len(gold)
    out = dict(file=path, predictions=dict(counts), missing_rows=n-len(rows),
               f1=dict(zip(LABELS, f)), macro_f1=sum(f)/3,
               coverage=1-counts[MISS]/n, turn_exact_match=1-len(failed)/len(turns),
               repair_recall=ratio(stats[0], totals['REPAIR']),
               alerts_per_100=100*(n-counts['PRESERVE'])/n, false_blocks_per_100=100*blocked/n,
               repair_to_preserve_count=missed, repair_to_preserve_rate=ratio(missed, totals['REPAIR']),
               warnings=[f'{x}: absent in gold; macro-F1 retains all 3 classes, undefined F1 = 0'
                         for x in LABELS if not totals[x]])
    for name, metric in [('old_only', 'old_only_repair_rate'), ('far', 'far_repair_recall')]:
        keys = flags.get(name, set())
        out[metric] = ratio(sum(pred[k] == 'REPAIR' for k in keys), len(keys))
    return out, cluster


def bootstrap(first, second):
    pairs = [(first[k], second[k]) for k in sorted(first)]
    rng, deltas = random.Random(SEED), []
    for _ in range(N):
        left, right = zip(*rng.choices(pairs, k=len(pairs)))
        a, b = (sum(f1s(list(map(sum, zip(*arm)))))/3 for arm in (left, right))
        deltas.append(a-b)
    deltas.sort()

    def quantile(p):
        x = p * (N-1)
        i = int(x)
        return deltas[i] + (x-i)*(deltas[i+1]-deltas[i])

    return [quantile(.025), quantile(.975)]


def main(paths):
    if len(paths) not in (2, 3):
        raise ValueError('usage: python score.py gold.csv pred.csv [other.csv]')
    gold, flags = read(paths[0])
    results, clusters = zip(*(evaluate(gold, flags, p) for p in paths[1:]))
    out = dict(beats=len(gold), stories=len(clusters[0]), turns=len({k[:2] for k in gold}),
               gold_counts=dict(Counter(gold.values())), subsets={k: len(v) for k,v in flags.items()},
               results=results)
    if len(results) == 2:
        out['paired'] = dict(macro_f1_first_minus_second=results[0]['macro_f1']-results[1]['macro_f1'],
                             story_bootstrap_95_percentile_ci=bootstrap(*clusters), draws=N, seed=SEED)
        if out['stories'] < 2:
            out['paired']['warning'] = 'Only one story; bootstrap cannot measure between-story variation.'
    return out


if __name__ == '__main__':
    try:
        print(json.dumps(main(sys.argv[1:]), ensure_ascii=False, indent=2, allow_nan=False))
    except (OSError, ValueError, csv.Error) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False))
        sys.exit(1)
