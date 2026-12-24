"""No paid requests. Exercise the boundary between refresh, scope and author approval."""
import unittest
from copy import deepcopy
from storygraph.cluemend import Workspace, build
from storygraph.clue_refresh import RefreshError
from storygraph.clue_adapter import model_extractor


def make(beat, lookup):
    tag = {'start': 0, 'end': len(beat['text']), 'quote': beat['text']}
    fact = dict(scope='world', key='x', value=True)
    if beat['id'] == 'a':
        return {'claims': [dict(id='give', effects=[fact] if beat['text'] == 'yes' else [], anchor=tag)]}
    return {'claims': [dict(id='use', requires={'g': [fact]}, anchor=tag)]}


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.beats = [dict(id='a', text='yes'), dict(id='b', text='open')]
        self.snapshot, _ = build('s', self.beats, make, model='local')
        self.ws = Workspace(self.snapshot)
        self.edit = dict(id='a', text='no')

    def test_commit_reject_isolation(self):
        one = self.ws.propose(self.edit, make, model='local')
        two = self.ws.propose(dict(id='a', text='neither'), make, model='local')
        self.assertEqual(one['scope']['labels'], {'b': 'REPAIR'})
        self.ws.reject(two['proposal'])
        self.assertEqual(self.ws.snapshot, self.snapshot)
        copy = self.ws.accept(one['proposal'])
        copy['beats'][0]['text'] = 'oops'
        self.assertEqual(self.ws.snapshot['beats'][0]['text'], 'no')
        with self.assertRaises(ValueError):
            self.ws.accept(two['proposal'])
        with self.assertRaises(ValueError):
            self.ws.propose(self.edit, make, model='local', parent_version=self.snapshot['version'])

    def test_incomplete(self):
        def impossible(beat, lookup):
            return dict(make(beat, lookup), constraints=[{}])
        report = self.ws.propose(self.edit, impossible, model='local')
        self.assertIsNone(report['proposal'])
        self.assertFalse(report['scope']['complete'])
        self.assertEqual(self.ws.snapshot, self.snapshot)
        with self.assertRaises(RefreshError):
            self.ws.propose(self.edit, model_extractor(lambda *_: {'lookup': {'kind': 'text'}},
                                                       max_lookups=1), model='local')
        self.assertEqual(self.ws.snapshot, self.snapshot)

    def test_adapter_rechecks_recorded_text(self):
        def fake_call(prompt, data):
            if data['beat']['id'] == 'b' and not data['context']:
                return {'lookup': {'kind': 'text', 'id': 'a'}}
            return make(data['beat'], None)
        adapter = model_extractor(fake_call)
        orig, _ = build('s', deepcopy(self.beats), adapter, model='local')
        result = Workspace(orig).propose(self.edit, adapter, model='local')
        self.assertEqual(result['audit']['update']['reasons'], {'a': 'text', 'b': 'context'})
