"""Controlled paired-reading checks, independent of text extraction."""
from copy import deepcopy
from itertools import combinations, product
import unittest

from storygraph.clue_worlds import MDD, WorldLimit, Worlds


def snapshot(*keys, forbidden=()):
    choices = [dict(id=k, options={'a': 'one', 'b': 'two'}) for k in keys]
    return dict(records={'s': dict(choices=choices)}, constraints=list(forbidden))


class DiagramTests(unittest.TestCase):
    def test_contraction_sharing_count_and_cofactors(self):
        m = MDD({'a': '012', 'b': '01', 'c': '0123'})
        node = m.cube({'b': '1'})
        self.assertEqual(m.nodes, 1)
        self.assertEqual(node, m.cube({'b': '1'}))
        self.assertEqual(m.or_(node, m.cube({'b': '0'})), 1)
        self.assertEqual(m.and_(node, m.cube({'b': '0'})), 0)
        self.assertEqual(m.count(node), 12)
        self.assertEqual(m.count(m.condition(node, 'b', '1'), ignore='b'), 12)
        self.assertEqual(m.condition(node, 'b', '0'), 0)
        self.assertEqual(m.first(node), {'a': '0', 'b': '1', 'c': '0'})
        self.assertIsNone(m.first(0))
        self.assertEqual(m.project(node, {'a', 'c'}), 1)

    def test_each_projection_against_independent_cartesian_filter(self):
        old = snapshot('x', 'y', 'z', 's', forbidden=[{'x': 'a', 'z': 'a'}])
        new = deepcopy(old)
        for side in (old, new):
            side['records']['s']['choices'][2]['options']['c'] = 'three'
        new['records']['s']['constraints'] = [{'y': 'b', 's': 'a'}, {'x': 'b', 'z': 'c'}]
        w = Worlds(old, new, backend='symbolic')
        valid = []
        for x, y, z, s in product('ab', 'ab', 'abc', 'ab'):
            if (x, z) not in [('a', 'a'), ('b', 'c')] and (y, s) != ('b', 'a'):
                valid.append(dict(zip((w.before[k] for k in 'xyzs'), (x, y, z, s))))
        self.assertEqual(w.feasible, len(valid))
        for k in range(5):
            for subset in combinations(w.order, k):
                seen = set()
                rows = w.project(subset)
                for row in rows:
                    matched = [a for a in valid if a.items() >= row['row'].items()]
                    self.assertEqual(row['count'], len(matched))
                    self.assertEqual(row['witness'], min(matched, key=lambda a: tuple(a[i] for i in w.order)))
                    for guard in seen:
                        self.assertEqual(w.mdd.and_(guard, row['guard']), 0)
                    seen.add(row['guard'])
                self.assertEqual(sum(r['count'] for r in rows), len(valid))


class WorldTests(unittest.TestCase):
    def test_empty_assignment_is_different_from_infeasible(self):
        w = Worlds(snapshot(), snapshot())
        self.assertEqual(list(w.rows([])), [({}, {}, 1)])
        for mode in ('enumerate', 'symbolic'):
            impossible = Worlds(snapshot(), snapshot(forbidden=[{}]), backend=mode)
            self.assertEqual(impossible.feasible, 0)
            self.assertEqual(impossible.project(set()), [])

    def test_paired_identity_source_bindings_and_option_meanings(self):
        old = snapshot('x', 'y', 'z')
        new = deepcopy(old)
        x, y, z = new['records']['s']['choices']
        x['times'] = {'b': 8}
        y['bindings'] = ['new source']
        z['options']['a'] = 'changed'
        paired = Worlds(old, new)
        self.assertEqual(paired.before['x'], paired.after['x'])
        for key in 'yz':
            self.assertNotEqual(paired.before[key], paired.after[key])
        self.assertEqual(paired.candidates, 32)
        for row in paired.project(set()):
            a, b = paired.split(row['witness'])
            self.assertEqual(a['x'], b['x'])
        old['records']['extra'] = {'choices': [z]}
        with self.assertRaises(ValueError):
            Worlds(old, new)

    def test_incompatible_writes_are_beat_local_and_typed(self):
        def write(when, value):
            return dict(when=when, effects=[dict(scope='world', key='f', value=value)])

        old = snapshot('x', 'y')
        old['records']['s']['claims'] = [
            write({'x': 'a'}, True), write({'x': 'b'}, 1), write({'y': 'b'}, 1)]
        old['records']['later'] = dict(claims=[write({}, 'overwrite freely')])
        for mode in ('symbolic', 'enumerate'):
            w = Worlds(old, snapshot(), backend=mode)
            self.assertEqual(w.feasible, 3)
            choices = [w.split(row['witness'])[0] for row in w.project(w.order)]
            self.assertNotIn({'x': 'a', 'y': 'b'}, choices)
            self.assertIn({'x': 'b', 'y': 'b'}, choices)
        old['records']['later']['claims'].append(write({}, None))
        self.assertEqual(Worlds(old, snapshot()).feasible, 0)

    def test_restriction_reselects_witness_without_mutating_cache(self):
        w = Worlds(snapshot(), snapshot('x', 'y'), backend='symbolic')
        x, y = w.after['x'], w.after['y']
        rows = w.project({x})
        self.assertEqual(rows[0]['count'], 2)
        rows[0]['witness'][y] = 'untrusted'
        self.assertEqual(w.project({x})[0]['witness'][y], 'a')
        self.assertTrue(w.exclude(y, ['a']))
        self.assertEqual(w.project({x})[0]['witness'][y], 'b')
        self.assertEqual(w.project({x})[0]['count'], 1)
        self.assertFalse(w.exclude(y, ['a']))
        self.assertFalse(w.exclude(y, ['b']))
        self.assertEqual(w.feasible, 2)
        restricted = Worlds(snapshot(), snapshot('x', 'y'), excluded={y: ['a']})
        self.assertEqual(restricted.feasible, 2)

    def test_global_and_local_limits(self):
        big = snapshot(*(f'choice{i}' for i in range(60)))
        w = Worlds(big, big)
        self.assertEqual(w.backend, 'symbolic')
        self.assertEqual(w.feasible, 2 ** 60)
        with self.assertRaises(WorldLimit):
            w.project(w.order)
        self.assertEqual([r['count'] for r in w.project(w.order[:1])], [2 ** 59] * 2)
        with self.assertRaises(WorldLimit):
            Worlds(big, big, backend='enumerate')
        with self.assertRaises(WorldLimit):
            Worlds(snapshot(), snapshot('x', forbidden=[{'x': 'a'}]), max_nodes=0)


class SensitivityTests(unittest.TestCase):
    def outcomes(self, w):
        rows = []
        for r in w.project({w.after['x']}):
            flag = r['witness'][w.after['x']] == 'b'
            rows.append({**r, 'loss': flag, 'supported': not flag,
                         'before': {'q': True}, 'after': {'q': False} if flag else {}})
        return {'beat': rows}

    def test_pivotal_pair_count_is_union_over_decisions(self):
        for backend in ('symbolic', 'enumerate'):
            w = Worlds(snapshot(), snapshot('x', 'y'), backend=backend)
            first, last = w.rank(self.outcomes(w))
            self.assertEqual(first['key'], w.after['x'])
            self.assertEqual(first['score'], 2)  # beat and absent vs unsupported claim
            self.assertEqual(first['pairs'], 2)  # two values of y, not four decision hits
            self.assertEqual(last['score'], 0)
            a, b = first['witness']
            self.assertEqual(a[w.after['y']], b[w.after['y']])
            self.assertNotEqual(a[w.after['x']], b[w.after['x']])

    def test_joint_influence_under_coupled_choices(self):
        linked = snapshot('x', 'y', forbidden=[{'x': 'a', 'y': 'b'}, {'x': 'b', 'y': 'a'}])
        w = Worlds(snapshot(), linked, backend='symbolic')
        ranking = w.rank(self.outcomes(w))
        self.assertEqual([r['score'] for r in ranking], [0, 0])
        self.assertEqual([r['joint'] for r in ranking], [2, 2])
