"""Synthetic protocol checks. No external model or workspace access."""
import unittest
from copy import deepcopy

from storygraph.clue_refresh import refresh, RefreshError


def blank(*texts):
    return dict(story_id='story', version='draft', initial=[], records={},
                beats=[dict(id=f'e{i}', text=t) for i, t in enumerate(texts, 1)])


def claim(beat, cid='role', **values):
    text = beat['text']
    return dict(id=cid, anchor=dict(start=0, end=len(text), quote=text), **values)


def found(beat, lookup):
    if beat['id'] == 'e1':
        item = claim(beat, entity='Mira', relation='found', fields={'object': beat['text']})
    else:
        field = 'object' if beat['id'] == 'e2' else 'entity'
        answer = lookup(dict(kind='record', entity='Mira', relation='found', fields=[field]))
        item = claim(beat, fields={'source': answer[0]['fields'][field]})
    return dict(claims=[item])


class RefreshTests(unittest.TestCase):
    def test_projection_sensitive_refresh_and_provenance(self):
        initial = blank('Note', 'She copies its code.', 'She enters the tower.')
        p, stats = refresh(initial, None, found, model='A')
        self.assertEqual(stats['extracted'], ['e1', 'e2', 'e3'])
        self.assertEqual(initial['records'], {})
        original = deepcopy(p)
        same, stats = refresh(p, None, self.fail, model='B')
        self.assertEqual(stats['reused'], ['e1', 'e2', 'e3'])
        self.assertEqual(same, p)
        edit = {'id': 'e1', 'text': 'Map'}
        q, stats = refresh(p, edit, found, model='B')
        self.assertEqual(stats['extracted'], ['e1', 'e2'])
        self.assertEqual(stats['reasons']['e2'], 'context')
        self.assertEqual(q['records']['e2']['claims'][0]['fields']['source'], 'Map')
        self.assertEqual(q['parent_version'], p['version'])
        self.assertEqual(q['records']['e1']['extraction_version'], q['version'])
        self.assertEqual(q['records']['e1']['model'], 'B')
        self.assertEqual(q['records']['e3'], p['records']['e3'])
        self.assertEqual(refresh(p, edit, found, model='B')[0], q)
        q['records']['e3']['claims'].clear()
        self.assertEqual(p, original)

    def test_empty_query_new_antecedent_and_whole_record_replacement(self):
        def extract(b, lookup):
            if b['id'] == 'e1':
                return {'claims': [claim(b, entity=b['text'])]}
            if b['text'] == 'stop':
                return {'claims': []}
            matches = lookup(dict(kind='record', entity='Mira', fields=['entity']))
            return dict(claims=[claim(b, effects=[dict(scope='world', key='seen', value=bool(matches))])])

        p, _ = refresh(blank('Ari', 'continue'), None, extract, model='A')
        self.assertEqual(p['records']['e2']['lookups'][0]['answer'], [])
        q, stats = refresh(p, dict(id='e1', text='Mira'), extract, model='A')
        self.assertEqual(stats['extracted'], ['e1', 'e2'])
        self.assertTrue(q['records']['e2']['claims'][0]['effects'][0]['value'])
        r, _ = refresh(q, dict(id='e2', text='stop'), extract, model='A')
        self.assertEqual(r['records']['e2']['lookups'], [])
        self.assertEqual(r['records']['e2']['claims'], [])

    def test_later_text_and_full_text_track_edits(self):
        def extract(b, lookup):
            if b['id'] == 'e1':
                query = {'kind': 'text', 'id': 'e3'}
                answer = lookup(query)
                query.clear()
                answer['text'] = 'mutated'
            if b['id'] == 'e2':
                lookup({'kind': 'text'}).clear()
            b['text'] = 'mutated'
            return dict(claims=[], model='forged', lookups=[])

        p, _ = refresh(blank('first', 'second', 'last'), None, extract, model='A')
        self.assertEqual(p['records']['e1']['lookups'][0]['answer'], p['beats'][2])
        self.assertEqual(p['records']['e2']['lookups'][0]['answer'], p['beats'])
        self.assertEqual(p['records']['e1']['model'], 'A')
        q, stats = refresh(p, dict(id='e3', text='new'), extract, model='A')
        self.assertEqual(stats['extracted'], ['e1', 'e2', 'e3'])
        self.assertEqual(q['beats'][0]['text'], 'first')
        self.assertEqual(q['beats'][2]['text'], 'new')

    def test_ordered_fields_and_type_changes(self):
        def extract(b, lookup):
            if b['id'] == 'e3':
                lookup(dict(kind='record', fields=['fields.code', 'unknown']))
                return {'claims': []}
            val = True if b['text'] == 'yes' else 1
            return {'claims': [claim(b, cid, fields={'code': val}) for cid in ('z', 'a')]}

        p, _ = refresh(blank('one', 'one', 'check'), None, extract, model='A')
        ans = p['records']['e3']['lookups'][0]['answer']
        self.assertEqual([(x['beat'], x['id']) for x in ans],
                         [('e1', 'a'), ('e1', 'z'), ('e2', 'a'), ('e2', 'z')])
        self.assertEqual(ans[0]['fields'], {'fields.code': 1})
        _, stats = refresh(p, dict(id='e1', text='yes'), extract, model='A')
        self.assertEqual(stats['extracted'], ['e1', 'e3'])

    def test_corrupt_cache_policy_and_forced_rebuild(self):
        p, _ = refresh(blank('Note', 'Code'), None, found, model='A')
        changed = deepcopy(p)
        changed['records']['e1']['claims'][0]['fields']['object'] = 'Map'
        q, stats = refresh(changed, None, found, model='B')
        self.assertEqual(stats['extracted'], ['e1'])
        self.assertEqual(q['records']['e1']['claims'], p['records']['e1']['claims'])
        for kwargs in ({'policy': 'v2'}, {'force': True}):
            _, stats = refresh(p, None, found, model='A', **kwargs)
            self.assertEqual(stats['extracted'], ['e1', 'e2'])

    def test_parent_rule_correction_invalidates_later_staged_correction(self):
        rule = {'key': [dict(scope='world', key='key', value=True)]}

        def extract(b, lookup):
            inputs = []
            if b['id'] == 'e2':
                inputs = lookup({'kind': 'record', 'beat': 'e1', 'fields': ['requires']})
            return {'claims': [claim(b, requires={}, fields={'inputs': inputs})]}

        p, _ = refresh(blank('Open', 'Enter'), None, extract, model='A')
        staged = {'e1': {'role': rule}, 'e2': {'role': rule}}
        q, stats = refresh(p, None, extract, model='B', corrections=staged)
        self.assertEqual(stats['corrected'], ['e1'])
        self.assertEqual(stats['discarded_corrections'], ['e2'])
        self.assertEqual(stats['extracted'], ['e2'])
        self.assertEqual(q['records']['e1']['claims'][0]['requires'], rule)
        self.assertEqual(q['records']['e2']['claims'][0]['requires'], {})
        self.assertEqual(q['records']['e1']['model'], 'A')
        self.assertEqual(q['records']['e1']['correction_model'], 'B')
        self.assertEqual(refresh(q, None, self.fail, model='B')[0], q)
        self.assertEqual(p['records']['e1']['claims'][0]['requires'], {})

    def test_invalid_links_queries_and_extraction_do_not_commit(self):
        p, _ = refresh(blank('Note', 'Copy'), None, found, model='A')
        before = deepcopy(p)

        def invalid(b, lookup):
            ref = dict(scope='world', key='code', value='417', source=['e2', 'unknown'])
            return {'claims': [claim(b, requires={'source': [ref]})]}

        def reads_future(b, lookup):
            lookup(dict(kind='record', beat='e2', fields=['id']))
            return {'claims': []}

        with self.assertRaises(ValueError):
            refresh(p, dict(id='e2', text='Edited'), invalid, model='B')
        with self.assertRaises(RefreshError):
            refresh(p, dict(id='e1', text='Edited'), reads_future, model='B')
        with self.assertRaises(RefreshError):
            refresh(p, dict(id='e8', text='unknown'), self.fail, model='B')
        with self.assertRaises(ValueError):
            refresh(p, None, self.fail, model='B', corrections={'e2': {'bad': {}}})
        self.assertEqual(p, before)
