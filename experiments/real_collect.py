"""Replay every paid response offline, verify trajectory coverage and export predictions."""
import sys

from .real_direct import cases, direct
from .real_graph import graph
from .real_model import MODELS, ROOT, save


def replay(split):
    rows = []
    dataset = cases(split)
    assert len(dataset) == {'dev': 2, 'heldout': 12}[split]
    for case in dataset:
        for model in MODELS:
            for run in (direct, graph):
                turns = run(split, model, case, False)
                assert len(turns) == len(case['turns']) == 6
                for t, (row, edit) in enumerate(zip(turns, case['turns']), 1):
                    expected = {str(i) for i in range(1, len(case['beats'])+1) if i != edit['target']}
                    assert t == row['turn'] and set(row['labels']) == expected
                    rows.append(dict(story=case['story'], model=model, method=run.__name__, **row))
    return rows


def collect(split):
    rows = replay(split)
    save(ROOT / 'cluemend-live' / split / 'predictions.json', rows)
    print(split, len(rows), 'method-turns', sum(len(r['labels']) for r in rows), 'predictions')


if __name__ == '__main__':
    collect(sys.argv[1])
