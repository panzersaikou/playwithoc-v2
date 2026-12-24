"""Offline §4.3 diagnostic. Run from the repository root with python -m experiments.cluemend_scale."""
import json
import platform
from copy import deepcopy
from pathlib import Path
from time import perf_counter

from storygraph.clue_scope import scope
from storygraph.clue_worlds import Worlds

SMALL = (2, 4, 8, 10)
LARGE = (16, 24)
FAMILIES = ('independent', 'correlated', 'dense')
LOCKS = ('gate', 'chest', 'drawer')
MAX_NODES = 200_000


def fact(key):
    return dict(scope='world', key=key, value=True)


def scenario(family, size):
    lights = [f'lamp{i:02}' for i in range(1, size)]
    parent = dict(story_id=f'{family}-{size}', version='old', beats=[], records={},
                  initial=[], constraints=[])

    def add(snapshot, eid, text, claims, choice=None):
        anchor = dict(start=0, end=len(text), quote=text)
        beat = dict(id=eid, text=text)
        if eid in snapshot['records']:
            snapshot['beats'][0] = beat  # Only the key beat is replaced.
        else:
            snapshot['beats'].append(beat)
        snapshot['records'][eid] = dict(
            claims=[dict(anchor=anchor, **c) for c in claims],
            choices=[] if choice is None else [dict(anchor=anchor, **choice)])

    add(parent, 'keys', 'Mira takes both keys.',
        [dict(id='take', effects=[fact('L'), fact('R')])])
    for key in lights:
        add(parent, key, f'{key} may be lit.', [
            dict(id='lit', when={key: 'on'}, effects=[fact(key)])
        ], dict(id=key, options={'on': 'Lit', 'off': 'Dark'}))
    rules = {
        'gate': {'either': [fact('L'), fact('R')]},
        'chest': {'left': [fact('L')], 'right': [fact('R')]},
        'drawer': {'left': [fact('L')]},
    }
    for lock, groups in rules.items():
        if family == 'dense':
            groups.update({key: [fact(key)] for key in lights})
        add(parent, lock, f'Mira opens the {lock}.', [dict(id='open', requires=groups)])

    child = deepcopy(parent)
    child['version'] = 'new'
    add(child, 'keys', 'Mira takes exactly one key.',
        [dict(id=k, when={'key': k}, effects=[fact(k)]) for k in ('L', 'R')],
        dict(id='key', options={'L': 'Left', 'R': 'Right'}))
    if family == 'correlated':
        # A constraint outside the locks' support closure skews the row weights.
        parent['constraints'] = [{x: 'off', y: 'off'} for x, y in zip(lights, lights[1:])]
        child['constraints'] = parent['constraints'] + [{'key': 'R', lights[0]: 'off'}]
    return parent, child


def inspect_run(pair, strategy, limit):
    opts = dict(max_worlds=limit, max_nodes=MAX_NODES)
    start = perf_counter()
    report = scope(*pair, 'keys', strategy=strategy, **opts)
    ms = (perf_counter() - start) * 1000
    stats = report['stats']
    incomplete = {b: report['details'][b]['reason'] for b in report['incomplete']}
    values = {b: [label, report['details'][b]['loss_pairs'], report['details'][b]['unsupported_pairs']]
              for b, label in report['labels'].items() if b not in incomplete}
    # Count the union of the locks' actual projected witnesses without timing
    # this diagnostic second projection or rerunning the concrete evaluator.
    lock_k = None
    if set(LOCKS) <= values.keys():
        worlds = Worlds(*pair, backend=strategy, **opts)
        lock_k = len({tuple(sorted(row['witness'].items())) for b in LOCKS
                      for row in worlds.project(report['details'][b]['relevant'])})
    metrics = dict(strategy=strategy, candidates=stats['candidates'], feasible=stats['feasible'],
                   K_all=stats['replays'], K_locks=lock_k, mdd_nodes=stats['nodes'],
                   max_completed_rows=stats['max_projection'], elapsed_ms=round(ms, 3),
                   completed=len(values), incomplete=incomplete)
    return metrics, values


def experiment(family, size):
    pair = scenario(family, size)
    limit = 1024 if size in SMALL else 128
    case = dict(family=family, binary_variables=size, max_worlds=limit,
                queries=len(pair[0]['beats']) - 1, runs=[], comparison=None)
    if size in SMALL:
        run, exhaustive = inspect_run(pair, 'enumerate', limit)
        case['runs'].append(run)
    run, symbolic = inspect_run(pair, 'symbolic', limit)
    case['runs'].append(run)
    case['symbolic_completed'] = symbolic
    if size in SMALL:
        mismatch = {b: dict(enumerate=exhaustive.get(b), symbolic=symbolic.get(b))
                    for b in sorted(exhaustive.keys() | symbolic.keys())
                    if exhaustive.get(b) != symbolic.get(b)}
        case['comparison'] = dict(
            compared=len(exhaustive.keys() & symbolic.keys()), mismatches=mismatch,
            all_equal=not mismatch and len(exhaustive) == case['queries']
                      and case['runs'][0]['feasible'] == run['feasible'])
    return case


def main():
    cases = [experiment(family, size) for size in SMALL + LARGE for family in FAMILIES]
    checks = [c['comparison'] for c in cases if c['comparison'] is not None]
    report = dict(
        method='Synthetic fixed records, one key edit, no extraction, API, sensitivity or cross-edit cache.',
        variables='One new binary key choice plus m-1 shared binary lamps. Each lamp is a non-target query.',
        families=dict(independent='Only the key enters the lock closures.',
                      correlated='No consecutive dark lamps. Right key requires lamp 1 lit. Lamp choices remain outside lock closures.',
                      dense='Every lock additionally requires every lamp to be lit, one group per lamp.'),
        limits=dict(max_nodes=MAX_NODES, both_backends=SMALL, symbolic_only=LARGE,
                    max_worlds_small=1024, max_worlds_large=128),
        accounting=dict(
            K_all='Observed distinct paired replays over the full manuscript, including lamp queries.',
            K_locks='Distinct projected witness assignments for the three locks alone. Null if any lock is incomplete.',
            mdd_nodes='Nonterminal nodes allocated by this implementation, including row guards on both backends.',
            elapsed_ms='One local wall-clock scope call. Excludes scenario creation and lock-only diagnostic. Descriptive only.',
            symbolic_completed='Per completed non-target [label, loss_pairs, unsupported_pairs]. Incomplete queries are abstentions.',
            comparison='All three fields by beat, plus global feasible count. Null when enumeration is skipped. Both backends share the concrete evaluator.'),
        python=platform.python_version(),
        summary=dict(paired_cases=len(checks), compared_queries=sum(c['compared'] for c in checks),
                     all_equal=all(c['all_equal'] for c in checks),
                     incomplete_symbolic=sum(len(c['runs'][-1]['incomplete']) for c in cases)),
        cases=cases)
    path = Path(__file__).parent / 'cluemend-results' / 'scale.json'
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf8')
    print(report['summary'])
    for case in cases:
        print(case['binary_variables'], case['family'],
              [(r['strategy'], r['feasible'], r['K_all'], r['K_locks'], r['elapsed_ms'])
               for r in case['runs']])
    if not report['summary']['all_equal']:
        raise SystemExit('Backend comparison failed')


if __name__ == '__main__':
    main()
