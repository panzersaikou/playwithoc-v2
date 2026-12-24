"""Offline evaluation of all four arms. Run python -m experiments.real_score dev|heldout."""
import argparse
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .cluemend_dev import csv_file, gold_rows
from .cluemend_score import LABELS, MISS, N, SEED, bootstrap, evaluate, read
from .real_direct import cases
from .real_model import ROOT, save
from storygraph.clue_schema import digest


ARMS = ('astra_direct', 'astra_graph', 'mini_direct', 'mini_graph')
PAIRS = (('astra_graph', 'astra_direct'), ('mini_graph', 'mini_direct'),
         ('mini_graph', 'astra_direct'))
COLUMNS = (*LABELS, MISS)


def _index(rows, gold):
    """Split rows by arm. Incomplete answers must not earn semantic REVIEW credit."""
    if not isinstance(rows, list):
        raise ValueError('Expected a list of predictions')
    indexed = {arm: {} for arm in ARMS}
    turns = {k[:2] for k in gold}
    seen = set()
    for row in rows:
        arm = f"{row['model']}_{row['method']}"
        turn = (row['story'], str(row['turn']))
        if arm not in indexed or turn not in turns:
            raise ValueError(f'Unknown arm or turn: {arm} {turn}')
        if (arm, turn) in seen:
            raise ValueError(f'Duplicate prediction: {arm} {turn}')
        seen.add((arm, turn))
        labels = row['labels']
        incomplete = row.get('incomplete', [])
        if not isinstance(labels, dict) or not isinstance(incomplete, list):
            raise ValueError(f'Invalid labels/incomplete fields: {arm} {turn}')
        for beat, label in labels.items():
            if (*turn, beat) not in gold or label not in (*COLUMNS, '', None):
                raise ValueError(f'Invalid beat or label: {arm} {turn} {beat} {label}')
            indexed[arm][*turn, beat] = label or MISS
        for beat in incomplete:
            key = (*turn, str(beat))
            if key not in gold:
                raise ValueError(f'Unknown incomplete beat: {arm} {key}')
            indexed[arm][key] = MISS
    return indexed


def _metrics(gold, flags, pred, path):
    csv_file(path, 'story turn beat label', ((*k, label) for k, label in pred.items()))
    result, clusters = evaluate(gold, flags, path)
    result.pop('file')
    cells = Counter((y, pred.get(k, MISS)) for k, y in gold.items())
    result['confusion'] = [[cells[y, p] for p in COLUMNS] for y in LABELS]
    result['beats'] = len(gold)
    result['turns'] = len({k[:2] for k in gold})
    result['subsets'] = {name: len(keys) for name, keys in flags.items()}
    result['accuracy'] = sum(cells[y, y] for y in LABELS) / len(gold)
    if not result['coverage']:
        result['warnings'].append('No completed predictions. Do not infer a model quality difference.')
    return result, clusters


def score(split, rows):
    """Recompute all measures from the frozen cases; never read labels from logs as gold."""
    if split not in ('dev', 'heldout'):
        raise ValueError('Unknown split')
    dataset = cases(split)
    with TemporaryDirectory() as temp:
        path = Path(temp) / 'rows.csv'
        csv_file(path, 'story turn beat label old_only far', gold_rows(dataset))
        gold, flags = read(path)
        by_arm = _index(rows, gold)
        stories = sorted({k[0] for k in gold})
        results, clusters = {}, {}
        for arm, pred in by_arm.items():
            results[arm], clusters[arm] = _metrics(gold, flags, pred, path)
            individual = results[arm]['by_story'] = {}
            for story in stories:
                subset = {k: y for k, y in gold.items() if k[0] == story}
                markers = {name: keys.intersection(subset) for name, keys in flags.items()}
                answers = {k: pred[k] for k in subset if k in pred}
                individual[story], _ = _metrics(subset, markers, answers, path)

    paired = {}
    if split == 'heldout':
        for first, second in PAIRS:
            # Sample whole matched story trajectories, pooling counts inside each draw.
            paired[f'{first}_minus_{second}'] = dict(
                first=first, second=second, metric='macro_f1', draws=N, seed=SEED,
                macro_f1_first_minus_second=results[first]['macro_f1'] - results[second]['macro_f1'],
                story_bootstrap_95_percentile_ci=bootstrap(clusters[first], clusters[second]))
    return dict(split=split, input_digest=digest(dataset), predictions_digest=digest(rows),
                stories=len(stories), turns=len({k[:2] for k in gold}), beats=len(gold),
                gold_counts=dict(Counter(gold.values())),
                subsets={name: len(keys) for name, keys in flags.items()},
                confusion_rows=list(LABELS), confusion_columns=list(COLUMNS),
                arms=results, paired=paired)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('split', choices=('dev', 'heldout'))
    split = parser.parse_args().split
    directory = ROOT / 'cluemend-live' / split
    rows = json.loads((directory / 'predictions.json').read_text(encoding='utf8'))
    result = score(split, rows)
    save(directory / 'scores.json', result)
    for arm, metrics in result['arms'].items():
        print(arm, 'macro_f1', metrics['macro_f1'], 'coverage', metrics['coverage'])
    for name, diff in result['paired'].items():
        print(name, diff['macro_f1_first_minus_second'], diff['story_bootstrap_95_percentile_ci'])


if __name__ == '__main__':
    main()
