from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from storygraph.legacy import LegacyBridge, atomic_json, convert, stable_id, text_hash
from storygraph.llm import Model, ModelUnavailable
from storygraph.model import ValidationError
from storygraph.service import Service
from storygraph.store import Store, ConflictError


class LegacyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / 'sagas'
        self.ep = self.root / 'saga/episodes/chapter'
        atomic_json(self.ep / 'init/director.json', {'episode_title': 'Existing story',
                    'saga_id': 'saga', 'episode_id': 'chapter', 'chapter_place': 'Archive'})
        atomic_json(self.ep / 'init/world.json', {'name': 'Original world', 'locations': ['Archive']})
        atomic_json(self.ep / 'init/ocs.json', [{'name': 'Alice', 'personality': 'Careful'}, {'name': 'Mira'}])
        self.write_beat('beat_1', 1, 'Alice', 'Alice finds code 07 in the archive.')
        self.write_beat('beat_2', 2, 'Mira', 'Mira uses code 07 to open the door.')
        atomic_json(self.ep / 'subepisodes/beat_1/candidate/revision.json', {'story': 'UNACCEPTED'})
        (self.ep / 'subepisodes/beat_1/candidate/story.txt').write_text('UNACCEPTED')
        self.store = Store(Path(self.temp.name) / 'graph.db')
        self.bridge = LegacyBridge(self.root, self.store)
        with patch.dict(os.environ, {}, clear=True):
            self.model = Model()
        self.service = Service(self.store, self.model)

    def tearDown(self):
        self.temp.cleanup()

    def write_beat(self, name, order, actor, text, branch='main', parent=''):
        folder = self.ep / 'subepisodes' / name
        atomic_json(folder / 'init/director.json', {'title': name, 'characters': [actor],
                    'beat_index': order, 'branch_id': branch, 'branch_from': parent, 'status': 'accepted'})
        (folder / 'final').mkdir()
        (folder / 'final/story.txt').write_text(text)

    def imported(self):
        return self.bridge.import_episode('saga', 'chapter')

    def annotation(self, story):
        fact = {'scope': 'world', 'key': 'door_code', 'value': '07'}
        return {'events': [{'id': e['id'], 'requires': [] if i == 0 else [[fact]],
                            'effects': [fact] if i == 0 else [], 'references': [],
                            'important': i == 0, 'importance_reason': 'source' if i == 0 else '',
                            'location_id': e['location_id']} for i, e in enumerate(story['events'])],
                'new_locations': [], 'initial_facts': []}

    def annotated(self):
        p = self.imported()
        with patch.object(self.model, 'call', side_effect=[self.annotation(p['story']),
                          {'ok': True, 'issues': []}, {'ok': True, 'issues': []}]):
            return self.service.annotate(p['id'], {'version': p['version']})

    def test_import_preserves_prose_profiles_and_excludes_pending_candidate(self):
        p = self.imported()
        self.assertNotIn('UNACCEPTED', json.dumps(p['story']))
        self.assertEqual(p['story']['events'][0]['text'], 'Alice finds code 07 in the archive.')
        self.assertEqual(p['story']['characters'][0]['profile']['personality'], 'Careful')
        self.assertEqual(p['story']['context']['world']['name'], 'Original world')
        self.assertEqual(p['story']['provenance']['annotation_status'], 'pending')

    def test_branch_includes_only_ancestors_and_locks_them(self):
        self.write_beat('branch_1', 2, 'Alice', 'A different future.', 'alternate', 'beat_1')
        self.write_beat('branch_2', 3, 'Mira', 'An alternative continuation.', 'alternate')
        s = convert(self.ep, 'alternate')
        self.assertEqual([e['source_beat_id'] for e in s['events']], ['beat_1', 'branch_1', 'branch_2'])
        self.assertTrue(s['events'][0]['locked'])
        self.assertFalse(s['events'][1]['locked'])

    def test_annotation_preserves_text_and_makes_cross_character_dependency(self):
        p = self.annotated()
        self.assertEqual(p['story']['events'][0]['text'], 'Alice finds code 07 in the archive.')
        plan = self.service.preview(p['id'], {'version': p['version'], 'target_id': stable_id('e_', 'beat_1'),
                                           'patch': {'status': 'cancelled'}})
        self.assertEqual([r['event_id'] for r in plan['impacts'] if r['mandatory']], [stable_id('e_', 'beat_2')])

    def test_invalid_annotation_does_not_save(self):
        p = self.imported()
        payload = self.annotation(p['story'])
        payload['events'][0]['text'] = 'Replacement prose'
        with patch.object(self.model, 'call', return_value=payload), self.assertRaises(ValidationError):
            self.service.annotate(p['id'], {'version': 1})
        self.assertEqual(self.store.get(p['id'])['version'], 1)

    def test_publish_preserves_backup_and_rejects_stale_original(self):
        p = self.annotated()
        result = self.bridge.publish(p['id'], p['version'])
        self.assertTrue(Path(result['backup']).is_dir())
        again = convert(self.ep)
        self.assertEqual(again['provenance']['annotation_status'], 'structured')
        self.assertEqual(again['events'][1]['requires'][0][0]['value'], '07')
        (self.ep / 'subepisodes/beat_2/final/story.txt').write_text('Externally changed')
        with self.assertRaises(ConflictError):
            self.bridge.publish(p['id'], result['version'])

    def test_revision_roundtrip_and_cancelled_beat(self):
        p = self.annotated()
        a, b = [e['id'] for e in p['story']['events']]
        plan = self.service.preview(p['id'], {'version': p['version'], 'target_id': a, 'patch': {'status': 'cancelled'}})
        fixed = self.service.commit(p['id'], {'plan_id': plan['plan_id'], 'repairs': {b: {'status': 'cancelled'}}})
        self.bridge.publish(p['id'], fixed['version'])
        self.assertEqual([e['status'] for e in convert(self.ep)['events']], ['cancelled', 'cancelled'])

    def test_publish_failure_rolls_back_original(self):
        p = self.annotated()
        before = convert(self.ep)['provenance']['source_fingerprint']
        with patch('storygraph.legacy.atomic_json', side_effect=OSError('simulated write failure')):
            with self.assertRaises(OSError):
                self.bridge.publish(p['id'], p['version'])
        self.assertEqual(convert(self.ep)['provenance']['source_fingerprint'], before)
        self.assertEqual(self.store.get(p['id'])['version'], p['version'])

    def test_independent_graph_branch_cannot_overwrite_source(self):
        p = self.annotated()
        branch = self.store.branch(p['id'])
        with self.assertRaises(ValidationError):
            self.bridge.publish(branch['id'], branch['version'])

    def test_workspace_path_escape_rejected(self):
        with self.assertRaises(ValidationError):
            self.bridge.import_episode('../saga', 'chapter')

    def test_inherited_generation_and_finalize_keep_contract_with_prose(self):
        source = Path(__file__).resolve().parents[1] / 'backend_new/story_client/demo_workspace_service.py'
        spec = importlib.util.spec_from_file_location('inherited_test_engine', source)
        engine = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(engine)
        prose = 'Alice compared the archive notes and checked the door carefully. ' * 18
        contract = {'requires': [], 'effects': [{'scope': 'world', 'key': 'receipt_found', 'value': True}],
                    'references': [], 'important': True, 'importance_reason': 'New evidence',
                    'location_id': stable_id('l_', 'Archive'), 'new_locations': []}
        generated = {'story': prose, 'summary': 'A receipt is found.', 'title': 'Receipt',
                     'commitments': [], 'character_state_delta': {}, 'graph_contract': contract, 'llm_used': True}
        with patch.object(engine, 'SESS_ROOT', str(self.root)), patch.object(engine, '_call_llm_json', return_value=generated) as call:
            result = engine.initialize_sub_episode('saga', 'chapter', 'Find a receipt.', ['Alice'])
            self.assertIn('graph_contract', call.call_args.args[0])
            request = json.loads(call.call_args.args[1])
            self.assertEqual(request['graph_context']['characters'][0]['id'], stable_id('c_', 'Alice'))
            engine.finalize_subepisode_story_only('saga', 'chapter', result['subepisode_id'])
        imported = convert(self.ep)
        new = next(e for e in imported['events'] if e['source_beat_id'] == result['subepisode_id'])
        self.assertEqual(new['effects'][0]['key'], 'receipt_found')
        self.assertEqual(new['text'].strip(), prose.strip())

    def test_malformed_generated_prose_is_not_silently_replaced(self):
        source = Path(__file__).resolve().parents[1] / 'backend_new/story_client/demo_workspace_service.py'
        spec = importlib.util.spec_from_file_location('inherited_invalid_engine', source)
        engine = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(engine)
        with patch.object(engine, 'SESS_ROOT', str(self.root)), patch.object(engine, 'ALLOW_STORY_FALLBACK', False), \
             patch.object(engine, '_call_llm_json', return_value={'llm_used': True, 'story': 'Too short'}):
            with self.assertRaises(RuntimeError):
                engine.initialize_sub_episode('saga', 'chapter', 'Find a receipt.', ['Alice'])
        self.assertEqual(len(convert(self.ep)['events']), 2)

    def test_missing_model_story_does_not_save_fallback(self):
        source = Path(__file__).resolve().parents[1] / 'backend_new/story_client/demo_workspace_service.py'
        spec = importlib.util.spec_from_file_location('inherited_empty_engine', source)
        engine = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(engine)
        with patch.object(engine, 'SESS_ROOT', str(self.root)), patch.object(engine, 'ALLOW_STORY_FALLBACK', False), \
             patch.object(engine, 'USE_LLM', True), patch.object(engine, 'call_single_json', return_value={}):
            with self.assertRaises(RuntimeError):
                engine.initialize_sub_episode('saga', 'chapter', 'Find a receipt.', ['Alice'])
        self.assertEqual(len(convert(self.ep)['events']), 2)

    def test_finalize_does_not_restore_old_prose_after_graph_apply(self):
        p = self.annotated()
        target = p['story']['events'][0]['id']
        updated_text = 'Alice checks the archive and confirms the same code 07.'
        plan = self.service.preview(p['id'], {'version': p['version'], 'target_id': target,
                                            'patch': {'text': updated_text}})
        result = self.service.commit(p['id'], {'plan_id': plan['plan_id']})
        self.bridge.publish(p['id'], result['version'])
        source = Path(__file__).resolve().parents[1] / 'backend_new/story_client/demo_workspace_service.py'
        spec = importlib.util.spec_from_file_location('inherited_finalize_engine', source)
        engine = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(engine)
        with patch.object(engine, 'SESS_ROOT', str(self.root)):
            result = engine.finalize_subepisode_story_only('saga', 'chapter', 'beat_1')
        self.assertEqual(result['story'], updated_text)

    def test_original_provider_configuration_and_call_are_reused(self):
        with patch.dict(os.environ, {'LLM_PROVIDER': 'deepseek', 'DEEPSEEK_API_KEY': 'test-only',
                                     'DEEPSEEK_MODEL': 'test-model'}, clear=True):
            model = Model()
            self.assertTrue(model.configured)
            self.assertEqual(model.model, 'test-model')
            with patch.object(model.legacy_client, 'call_single_json', return_value={'answer': 1}) as call:
                self.assertEqual(model.call('system', {'x': 1}), {'answer': 1})
                self.assertEqual(json.loads(call.call_args.args[1]), {'x': 1})

    @unittest.skipUnless(importlib.util.find_spec('flask') and importlib.util.find_spec('neo4j'), 'Install inherited backend requirements')
    def test_real_inherited_api_and_graph_routes_share_workspace(self):
        from storygraph.legacy_server import create_app
        with patch.dict(os.environ, {'STORY_WORKSPACE_ROOT': str(self.root),
                                     'GRAPH_DB_PATH': str(Path(self.temp.name) / 'http.db')}, clear=True):
            app = create_app()
        app.testing = True
        client = app.test_client()
        self.assertEqual(client.get('/api/v1/health').status_code, 200)
        data = client.get('/api/v1/director/timeline?saga_id=saga&episode_id=chapter').get_json()
        self.assertNotIn('UNACCEPTED', json.dumps([b['story'] for b in data['data']['beats']]))
        with client.get('/graph/') as response:
            self.assertEqual(response.status_code, 200)
        cfg = client.get('/api/config').get_json()
        self.assertTrue(cfg['legacy']['enabled'])
        self.assertEqual(client.post('/api/legacy/import', json={}).status_code, 403)
        headers = {'X-Workspace-Token': cfg['token']}
        r = client.post('/api/legacy/import', headers=headers, json={'saga_id': 'saga', 'episode_id': 'chapter'})
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(r.get_json()['story']['title'], 'Existing story')
        service = app.extensions['storygraph']['service']
        with patch.object(service.model, 'call', side_effect=ModelUnavailable('not configured')):
            r2 = client.post('/api/projects/' + r.get_json()['id'] + '/annotate', headers=headers, json={'version': 1})
        self.assertEqual(r2.status_code, 503)


if __name__ == '__main__':
    unittest.main()
