"""Executable contrasts for the paired revision semantics, independent of model calls."""
import unittest
from copy import deepcopy

from storygraph.clue_scope import scope


def fact(key, value=True, *, source=None, perspective='world'):
    out = dict(scope=perspective, key=key, value=value)
    if source is not None:
        out['source'] = list(source)
    return out


def claim(*groups, cid='c', **extra):
    return dict(id=cid, requires={str(i): g for i, g in enumerate(groups)}, **extra)


def choice(key, **extra):
    return dict(id=key, options={'L': 'left', 'R': 'right'}, **extra)


def story(*records):
    beats, index = [], {}
    for eid, claims, *choices in records:
        beats.append(dict(id=eid, text=eid))
        for item in claims + choices:
            item['anchor'] = dict(start=0, end=len(eid), quote=eid)
        index[eid] = dict(claims=claims, choices=choices)
    return dict(story_id='test', version='base', beats=beats, records=index)


def keys():
    left, right = fact('left'), fact('right')
    a = story(('take', [claim(effects=[left, right])]),
              ('gate', [claim([left, right])]),
              ('chest', [claim([left], [right])]),
              ('drawer', [claim([left])]),
              ('both', [claim([left], cid='l'), claim([right], cid='r')]))
    b = deepcopy(a)
    b['version'] = 'one'
    b['records']['take'] = story(('take', [
        claim(cid='l', effects=[left], when={'key': 'L'}),
        claim(cid='r', effects=[right], when={'key': 'R'})], choice('key')))['records']['take']
    return a, b


class PairedScope(unittest.TestCase):
    def test_one_lost_group_is_enough_and_losses_are_combined_within_a_pair(self):
        a, b = keys()
        report = scope(a, b, 'take', sensitivity=True)
        self.assertEqual(report['labels'], dict(gate='PRESERVE', chest='REPAIR',
                                                drawer='REVIEW', both='REPAIR'))
        self.assertIn(['gate', 'c'], report['changed_rules'])
        self.assertEqual(report['details']['both']['loss_pairs'], 2)
        self.assertEqual(report['ranking'][0]['key'], 'after:key')
        self.assertGreater(report['ranking'][0]['score'], 0)
        self.assertEqual(report['details']['drawer']['examples']['loss']['witness'],
                         {'after:key': 'R'})
        c = deepcopy(b)
        c['records']['take'] = {'claims': []}
        report = scope(b, c, 'take')
        self.assertEqual(report['labels']['chest'], 'REPAIR')  # already lacked one key
        self.assertEqual(report['labels']['drawer'], 'REVIEW')  # new loss only on L
        self.assertFalse(report['details']['drawer']['old_only'])
        same = scope(b, b, None)
        self.assertEqual(same['labels']['chest'], 'REVIEW')
        self.assertTrue(same['details']['chest']['old_only'])
        self.assertFalse(same['changed_rules'])

    def test_revised_cache_rechecks_global_feasibility_and_never_caches_a_label(self):
        a, b = keys()
        cache = {}
        scope(a, b, 'take', support_cache=cache, strategy='symbolic')
        c = deepcopy(b)
        c['constraints'] = [{'key': 'R'}]
        report = scope(b, c, None, support_cache=deepcopy(cache), strategy='symbolic')
        self.assertEqual(report['labels']['drawer'], 'PRESERVE')
        self.assertEqual(report['labels']['chest'], 'REVIEW')
        self.assertGreater(report['stats']['cache_hits'], 0)
        self.assertEqual(report['stats']['feasible'], 1)
        altered = deepcopy(c)
        altered['records']['drawer']['claims'][0]['requires']['0'] = [fact('right')]
        fresh = scope(altered, altered, None, support_cache=cache, strategy='symbolic')
        self.assertEqual(fresh['labels']['drawer'], 'REVIEW')

    def test_global_constraints_filter_irrelevant_choices_and_backends_agree(self):
        a, b = keys()
        for current in (a, b):
            for i in range(5):
                eid = f'lamp{i}'
                lamp = story((eid, [], choice(eid)))
                current['beats'].extend(lamp['beats'])
                current['records'].update(lamp['records'])
        b['constraints'] = [{'key': 'L', 'lamp0': 'L'}, {'key': 'L', 'lamp0': 'R'}]
        exact = scope(a, b, 'take', strategy='enumerate')
        local = scope(a, b, 'take', max_worlds=2, sensitivity=True)
        self.assertEqual(exact['labels'], local['labels'])
        self.assertEqual(local['labels']['drawer'], 'REPAIR')
        self.assertEqual(local['stats']['backend'], 'symbolic')
        self.assertEqual(local['stats']['feasible'], 32)
        self.assertEqual(local['details']['drawer']['loss_pairs'], 32)
        self.assertEqual(local['details']['drawer']['rows'], 1)
        self.assertLess(local['stats']['replays'], exact['stats']['replays'])
        self.assertEqual(sum(item['score'] for item in local['ranking']), 0)

    def test_conditional_flashback_clock_and_indirect_support(self):
        a = story(('enter', [claim([fact('paid')], effects=[fact('inside')])]),
                  ('seat', [claim([fact('inside')])]),
                  ('pay', [claim(effects=[fact('paid')])], choice('when', times={'L': 0, 'R': 0})))
        b = deepcopy(a)
        b['records']['pay']['choices'][0]['times']['R'] = None
        for mode in ('enumerate', 'symbolic'):
            result = scope(a, b, 'pay', strategy=mode)
            self.assertEqual(result['labels'], dict(enter='REVIEW', seat='REVIEW'))
            self.assertEqual(result['details']['seat']['loss_pairs'], 1)
            self.assertIn('pay', result['closures']['seat'])
            self.assertIn('shared:when', result['details']['seat']['relevant'])
            one = scope(a, b, 'pay', strategy=mode, excluded={'shared:when': ['L']})
            self.assertEqual(one['labels']['seat'], 'REPAIR')

    def test_withdrawal_of_one_source_does_not_erase_another(self):
        v = fact('code', 7)
        a = story(('note', [claim(effects=[v])]),
                  ('map', [claim(effects=[v])]),
                  ('remove', [claim()]),
                  ('entry', [claim([v])]),
                  ('credit', [claim([fact('code', 7, source=('note', 'c'))])]))
        b = deepcopy(a)
        b['records']['remove']['claims'][0]['withdraw'] = [
            dict(scope='world', key='code', source=['note', 'c'])]
        report = scope(a, b, 'remove')
        self.assertEqual(report['labels']['entry'], 'PRESERVE')
        self.assertEqual(report['labels']['credit'], 'REPAIR')
        self.assertIn('remove', report['closures']['entry'])

    def test_slot_types_perspectives_and_no_same_beat_support(self):
        a = story(('tell', [claim(effects=[fact('code', 1), fact('ticket', None)])]),
                  ('listen', [claim([fact('code', 1)], effects=[fact('pass')]),
                              claim([fact('pass')], cid='claim2')]),
                  ('belief', [claim([fact('code', 1, perspective='Mira')])]),
                  ('check', [claim([fact('ticket', None)])]))
        b = deepcopy(a)
        b['records']['tell']['claims'][0]['effects'] = [fact('code', True)]
        report = scope(a, b, 'tell')
        self.assertEqual(report['labels'], dict(listen='REPAIR', belief='REVIEW', check='REPAIR'))
        self.assertEqual(report['details']['listen']['examples']['loss']['before']['claim2'],
                         {'0': [False]})

    def test_different_choices_and_remote_condition(self):
        a = story(('source', [], choice('switch', bindings=['one'])),
                  ('maker', [claim(when={'switch': 'L'}, effects=[fact('token')])]),
                  ('reader', [claim([fact('token')])]))
        b = deepcopy(a)
        b['records']['source']['choices'][0]['bindings'] = ['two']
        res = scope(a, b, 'source', strategy='symbolic')
        self.assertEqual(res['stats']['feasible'], 4)
        self.assertIn('reader', res['affected'])
        self.assertEqual(res['details']['reader']['loss_pairs'], 1)
        self.assertEqual(res['labels']['maker'], 'PRESERVE')
        self.assertEqual(res['labels']['reader'], 'REVIEW')

    def test_local_alignment_failure_does_not_issue_downstream_certificates(self):
        a = story(('a', [claim(effects=[fact('key')])]),
                  ('b', [claim([fact('key')], effects=[fact('token')])]),
                  ('c', [claim([fact('token')])]), ('d', [claim()]))
        b = deepcopy(a)
        b['records']['b']['claims'][0]['id'] = 'unknown_role'
        res = scope(a, b, 'a')
        self.assertEqual(res['incomplete'], ['b', 'c'])
        self.assertEqual(res['labels']['d'], 'PRESERVE')
        b['beats'][1]['text'] += '!'
        with self.assertRaises(ValueError):
            scope(a, b, 'a')

    def test_same_id_but_different_clause_is_incomplete(self):
        a = story(('edit', [claim()]), ('red blue', [claim()]))
        b = deepcopy(a)
        b['records']['red blue']['claims'][0]['anchor'] = dict(start=4, end=8, quote='blue')
        report = scope(a, b, 'edit')
        self.assertFalse(report['complete'])
        self.assertEqual(report['incomplete'], ['red blue'])

    def test_activating_a_previously_inactive_claim_is_not_an_aligned_loss(self):
        a = story(('edit', [], choice('x')),
                  ('line', [claim([fact('missing')], when={'x': 'L'})]))
        b = deepcopy(a)
        b['records']['line']['claims'][0]['when'] = {'x': 'R'}
        report = scope(a, b, 'edit')
        self.assertTrue(report['complete'])
        self.assertEqual(report['labels']['line'], 'REVIEW')
        self.assertFalse(report['details']['line']['possible'])
        self.assertFalse(report['details']['line']['old_only'])

    def test_no_other_beat_cannot_mask_globally_impossible_edit(self):
        a = story(('edit', [claim()]))
        b = deepcopy(a)
        b['constraints'] = [{}]
        report = scope(a, b, 'edit')
        self.assertFalse(report['complete'])
        self.assertEqual(report['labels'], {})

    def test_local_limit_vs_infeasible_global_scope(self):
        a = story(('plain', [claim()]), ('ask', [claim()], choice('x'), choice('y')))
        for mode in ('symbolic', 'enumerate'):
            r = scope(a, a, None, strategy=mode, max_worlds=2)
            self.assertEqual(r['incomplete'], ['ask'] if mode == 'symbolic' else ['plain', 'ask'])
            self.assertEqual(r['labels']['ask'], 'REVIEW')
        impossible = deepcopy(a)
        impossible['constraints'] = [{}]
        r = scope(a, impossible, None)
        self.assertEqual(r['stats']['feasible'], 0)
        self.assertEqual(r['incomplete'], ['plain', 'ask'])
        self.assertEqual(set(r['labels'].values()), {'REVIEW'})
