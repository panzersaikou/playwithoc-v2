from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend_new'))
from story_client import demo_workspace_service as engine
from storygraph.cast import add_character, additions_at, episode_for_path
from storygraph.engine import analyze, build_graph
from storygraph.fixtures import event
from storygraph.legacy import LegacyBridge, atomic_json, convert, stable_id, text_hash
from storygraph.locations import add_location
from storygraph.llm import Model
from storygraph.model import validate_story
from storygraph.service import Service
from storygraph.store import Store


class CastLocationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / 'sagas'
        self.ep = self.root / 'saga/episodes/chapter'
        self.archive = {'id': stable_id('l_', 'Archive'), 'name': 'Archive', 'status': 'confirmed'}
        atomic_json(self.ep / 'init/director.json', {'saga_id': 'saga', 'episode_id': 'chapter',
                    'episode_title': 'An existing story', 'selected_characters': ['Alice'], 'chapter_place': ''})
        atomic_json(self.ep / 'init/ocs.json', [{'name': 'Alice', 'personality': 'Careful'}])
        atomic_json(self.ep / 'init/world.json', {'locations': ['Archive']})
        self.write_beat('b1', 1)
        self.root_patch = patch.object(engine, 'SESS_ROOT', str(self.root))
        self.root_patch.start()
        self.store = Store(Path(self.temp.name) / 'graph.db')
        self.bridge = LegacyBridge(self.root, self.store)
        self.service = Service(self.store, Model())

    def tearDown(self):
        self.root_patch.stop()
        self.temp.cleanup()

    def write_beat(self, bid, order, branch='main', parent='', actor='Alice', refs=None):
        base = self.ep / 'subepisodes' / bid
        story = f'{actor} reads the letter in the Archive.'
        contract = {'location_id': self.archive['id'], 'new_locations': [], 'requires': [],
                    'effects': [], 'references': refs or [], 'important': False}
        atomic_json(base / 'init/director.json', {'title': bid, 'subepisode_id': bid,
                    'beat_index': order, 'branch_id': branch, 'branch_from': parent,
                    'parent_beat_id': parent, 'characters': [actor], 'status': 'accepted',
                    'graph_contract': contract, 'graph_text_hash': text_hash(story), 'scene_location': self.archive})
        (base / 'final').mkdir()
        (base / 'final/story.txt').write_text(story)

    def add(self, name='Nora', **kwargs):
        options = dict(after_beat_id='b1', related_character='Alice', relationship='Her estranged sister', linked_beat_id='b1')
        options.update(kwargs)
        return add_character(self.root, 'saga', 'chapter', {'name': name, 'goal': 'Find the letter',
                             'personality': 'Patient', 'background': 'A traveler'}, 'Arrives carrying the missing key.', **options)

    def test_registration_persists_profiles_without_changing_history_or_creating_false_appearance(self):
        before = {p: p.read_bytes() for p in self.ep.rglob('*') if p.is_file()}
        result = self.add()
        for path, content in before.items():
            self.assertEqual(path.read_bytes(), content)
        self.assertEqual(result['character_id'], stable_id('c_', 'Nora'))
        self.assertEqual(additions_at(self.ep)[0]['story_entry']['linked_event_id'], stable_id('e_', 'b1'))
        timeline = engine.build_story_timeline('saga', 'chapter')
        self.assertIn('Nora', timeline['available_cast_by_branch']['main'])
        self.assertEqual(timeline['episode_profiles'][-1]['goal'], 'Find the letter')
        self.assertNotIn('Nora', [c['name'] for c in convert(self.ep)['characters']])

    def test_duplicate_invalid_and_stale_inputs_do_not_overwrite_registration(self):
        self.add()
        before = (self.ep / 'init/cast_additions.json').read_bytes()
        for name, kwargs in [('nora', {}), ('../Nora', {}), ('Nora\nTwo', {}),
                             ('Mira', {'after_beat_id': 'missing'}), ('Mira', {'linked_beat_id': 'missing'}),
                             ('Mira', {'related_character': 'missing'})]:
            with self.subTest(name=name, kwargs=kwargs), self.assertRaises(ValueError):
                self.add(name, **kwargs)
        self.assertEqual(before, (self.ep / 'init/cast_additions.json').read_bytes())

    def test_empty_episode_can_add_cast_and_show_timeline_before_first_generation(self):
        with patch.object(engine, 'USE_LLM', False):
            new = engine.initialize_episode('local', 'saga', 'Fresh chapter', oc_names=['Alice'])
        result = add_character(self.root, 'saga', new['episode_id'], {'name': 'Nora'}, 'Nora arrives.')
        timeline = engine.build_story_timeline('saga', new['episode_id'])
        self.assertEqual(timeline['available_cast_by_branch']['main'], ['Alice', 'Nora'])
        self.assertEqual(result['character']['story_entry']['after_beat_id'], '')
        self.assertEqual(engine._context_beats_for_new_beat([], {'branch_id': 'main'}, False), [])

    def test_character_planned_after_a_beat_cannot_be_retroactively_inserted_by_old_revise(self):
        self.add()
        with patch.object(engine, '_call_llm_json') as model:
            with self.assertRaises(ValueError):
                engine.rewrite_story('saga', 'chapter', 'b1', 'Revise dialogue', ['Alice', 'Nora'])
            model.assert_not_called()

    def test_new_cast_and_memories_are_isolated_from_sibling_branches(self):
        self.write_beat('alt1', 2, 'alternate', 'b1')
        self.add(branch_id='alternate', after_beat_id='alt1')
        timeline = engine.build_story_timeline('saga', 'chapter')
        self.assertNotIn('Nora', timeline['available_cast_by_branch']['main'])
        self.assertIn('Nora', timeline['available_cast_by_branch']['alternate'])
        episode = engine._load_episode('saga', 'chapter')
        episode['agent_memory']['Nora'] = {'last_state': {'knowledge': 'Future secret'}}
        beats = engine._episode_beats('saga', 'chapter')
        scoped = episode_for_path(episode, beats, 'alternate')
        self.assertNotIn('Future secret', scoped['agent_memory']['Nora']['last_state']['knowledge'])
        main = engine._context_beats_for_new_beat(beats, {'branch_id': 'main'}, False)
        self.assertEqual([b['subepisode_id'] for b in main], ['b1'])

    def test_generation_receives_new_character_links_and_confirmed_place_then_imports_graph(self):
        self.add()
        place = add_location(self.root, 'saga', 'chapter', 'Lantern Inn')
        self.assertEqual(add_location(self.root, 'saga', 'chapter', 'lantern inn')['id'], place['id'])
        captured = []
        def model(system, user, **kwargs):
            payload = json.loads(user); captured.append(payload)
            return {'title': 'Nora arrives', 'story': ' '.join(['Nora steps into the Lantern Inn and hands Alice the missing key from the letter.'] * 12),
                    'summary': 'Nora joins Alice.', 'commitments': [], 'character_state_delta': {'Nora': {'knowledge': 'Has the key'}},
                    'graph_contract': {'location_id': place['id'], 'new_locations': [], 'requires': [], 'effects': [],
                       'references': [{'event_id': stable_id('e_', 'b1'), 'kind': 'recalls', 'fields': ['text'], 'required': True}]}}
        with patch.object(engine, 'USE_LLM', True), patch.object(engine, 'ALLOW_STORY_FALLBACK', False), patch.object(engine, 'call_single_json', side_effect=model):
            beat = engine.initialize_sub_episode('saga', 'chapter', 'Nora joins Alice.', ['Alice', 'Nora'],
                        location_id=place['id'], location_confirmed=True)
        engine.finalize_subepisode_story_only('saga', 'chapter', beat['subepisode_id'])
        self.assertEqual(captured[0]['selected_oc_profiles'][1]['story_entry']['related_character'], 'Alice')
        self.assertEqual(captured[0]['confirmed_scene_location']['id'], place['id'])
        self.assertIn({'id': place['id'], 'name': place['name'], 'description': ''}, captured[0]['graph_context']['locations'])
        story = convert(self.ep)
        new = next(e for e in story['events'] if e['source_beat_id'] == beat['subepisode_id'])
        self.assertIn(stable_id('c_', 'Nora'), new['participants'])
        self.assertEqual(new['location_status'], 'confirmed')
        self.assertEqual(new['location_id'], place['id'])
        self.assertTrue(new['important'])
        self.assertIn('Nora', new['importance_reason'])
        self.assertTrue(any(edge['type'] == 'references' and edge['target'] == new['id'] for edge in build_graph(story)['edges']))

    def test_missing_confirmation_mismatched_location_and_failed_model_save_no_beat(self):
        place = add_location(self.root, 'saga', 'chapter', 'Lantern Inn')
        before = sorted((self.ep / 'subepisodes').iterdir())
        with patch.object(engine, '_generate_beat_payload') as model:
            with self.assertRaisesRegex(ValueError, 'Confirm'):
                engine.initialize_sub_episode('saga', 'chapter', 'Meet', ['Alice'], location_id=place['id'])
            model.assert_not_called()
            model.return_value = {'story': 'not saved', 'graph_contract': {'location_id': 'wrong'}}
            with self.assertRaisesRegex(ValueError, 'honor'):
                engine.initialize_sub_episode('saga', 'chapter', 'Meet', ['Alice'], location_id=place['id'], location_confirmed=True)
            model.side_effect = RuntimeError('Model connection failed')
            with self.assertRaises(RuntimeError):
                engine.initialize_sub_episode('saga', 'chapter', 'Meet', ['Alice'], location_id=place['id'], location_confirmed=True)
        self.assertEqual(before, sorted((self.ep / 'subepisodes').iterdir()))

    def test_unknown_places_are_separate_and_create_no_shared_location_edges(self):
        self.write_beat('b2', 2)
        for path in (self.ep / 'subepisodes').glob('*/init/director.json'):
            meta = json.loads(path.read_text()); meta.pop('scene_location'); meta.pop('graph_contract')
            atomic_json(path, meta)
        story = convert(self.ep)
        self.assertEqual(len({e['location_id'] for e in story['events']}), 2)
        self.assertTrue(all(e['location_status'] == 'unknown' for e in story['events']))
        self.assertFalse(any(e['type'] == 'shared_location' for e in build_graph(story)['edges']))
        for e in story['events']:
            e['location_id'] = self.archive['id']; e['location_status'] = 'proposed'
        self.assertFalse(any(e['type'] == 'shared_location' for e in build_graph(story)['edges']))
        for e in story['events']: e['location_status'] = 'confirmed'
        self.assertEqual(sum(e['type'] == 'shared_location' for e in build_graph(story)['edges']), 1)

    def test_location_revision_requires_reference_repair_and_round_trips_to_original(self):
        ref = {'event_id': stable_id('e_', 'b1'), 'kind': 'recalls', 'fields': ['location_id'], 'required': True}
        self.write_beat('b2', 2, refs=[ref])
        project = self.bridge.import_episode('saga', 'chapter')
        loc = self.service.add_location(project['id'], {'version': project['version'], 'name': 'Lantern Inn'})
        project = self.store.get(project['id'])
        target = stable_id('e_', 'b1'); following = stable_id('e_', 'b2')
        plan = self.service.preview(project['id'], {'version': project['version'], 'target_id': target,
                   'patch': {'location_id': loc['location']['id'], 'location_status': 'confirmed', 'text': 'Alice reads the letter in the Lantern Inn.'}})
        self.assertTrue(next(r for r in plan['impacts'] if r['event_id'] == following)['mandatory'])
        with self.assertRaises(ValueError): self.service.commit(project['id'], {'plan_id': plan['plan_id']})
        committed = self.service.commit(project['id'], {'plan_id': plan['plan_id'],
                          'repairs': {following: {'text': 'Alice remembers reading the letter in the Lantern Inn.'}}})
        self.bridge.publish(project['id'], committed['version'])
        reimported = convert(self.ep)
        e = next(e for e in reimported['events'] if e['id'] == target)
        self.assertEqual(e['location_id'], loc['location']['id'])
        self.assertEqual(e['location_status'], 'confirmed')
        self.assertIn(loc['location']['id'], [p['id'] for p in engine._load_episode('saga', 'chapter')['locations']])

    def test_http_character_and_location_actions_validate_and_preserve_existing_oc_snapshot(self):
        spec = importlib.util.spec_from_file_location('cast_api_test', ROOT / 'backend_new/app.py')
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        with patch.object(module, 'SESS_ROOT', str(self.root)), patch.object(module.save_oc, 'query_all_oc', return_value=[{'name': 'Nora', 'personality': 'Patient'}]) as library:
            client = module.app.test_client()
            response = client.post('/api/v1/episodes/characters', json={'user_id': 'local', 'saga_id': 'saga', 'episode_id': 'chapter',
                      'existing_oc_name': 'Nora', 'entry_note': 'Brings a key', 'after_beat_id': 'b1'})
            self.assertEqual(response.status_code, 200, response.get_json())
            self.assertEqual(response.get_json()['data']['character']['personality'], 'Patient')
            library.assert_called_once_with('local')
            response = client.post('/api/v1/episodes/locations', json={'saga_id': 'saga', 'episode_id': 'chapter', 'name': 'Lantern Inn'})
            self.assertEqual(response.status_code, 200)
            place = response.get_json()['data']
            payload = {'saga_id': 'saga', 'episode_id': 'chapter', 'description': 'Nora arrives.',
                       'characters': ['Alice', 'Nora'], 'location_id': place['id'], 'location_confirmed': True}
            with patch.object(engine, '_generate_beat_payload', return_value={'title': 'Arrival', 'summary': 'Nora arrives.',
                     'story': 'Nora meets Alice at the Lantern Inn. ' * 30,
                     'graph_contract': {'location_id': place['id'], 'new_locations': []}}):
                response = client.post('/subepisode/init', json=payload)
            self.assertEqual(response.status_code, 200, response.get_json())
            self.assertEqual(response.get_json()['data']['scene_location']['status'], 'confirmed')
            response = client.post('/api/v1/episodes/locations', json={'saga_id': '../escape', 'episode_id': 'chapter', 'name': 'Inn'})
            self.assertEqual(response.status_code, 400)

    def test_model_location_changes_need_author_confirmation_and_annotation_preserves_confirmed_places(self):
        story = convert(self.ep)
        story['locations'].append({'id': 'inn', 'name': 'Lantern Inn'})
        target = story['events'][0]['id']
        model = Model()
        with patch.object(model, 'call', return_value={'patch': {'location_id': 'inn', 'location_status': 'confirmed'}}):
            self.assertEqual(model.propose_edit(story, target, 'Move to the inn')['location_status'], 'proposed')
            self.assertEqual(model.repair(story, target, {})['location_status'], 'proposed')
        with patch.object(model, 'call', return_value={'events': [{'id': target, 'location_id': 'inn'}]}):
            with self.assertRaisesRegex(ValueError, 'confirmed location'):
                model.annotate(story)

    def test_graph_location_endpoint_checks_versions_and_does_not_change_event_text(self):
        from flask import Flask
        from storygraph.legacy_server import mount_graph
        app = mount_graph(Flask('location_http'), self.service, self.bridge)
        client = app.test_client()
        token = client.get('/api/config').get_json()['token']
        project = self.bridge.import_episode('saga', 'chapter')
        path = f"/api/projects/{project['id']}/locations"
        headers = {'X-Workspace-Token': token}
        self.assertEqual(client.post(path, json={'version': 1, 'name': 'Inn'}).status_code, 403)
        response = client.post(path, headers=headers, json={'version': 1, 'name': 'Inn'})
        self.assertEqual(response.status_code, 200, response.get_json())
        current = self.store.get(project['id'])
        self.assertEqual(current['story']['events'], project['story']['events'])
        self.assertEqual(client.post(path, headers=headers, json={'version': 1, 'name': 'Elsewhere'}).status_code, 409)

    def test_max_product_priority_matches_exhaustive_simple_paths(self):
        rng = random.Random(41)
        for trial in range(12):
            events = [event(f'e{i}', i, f'Event {i}', ['alice'] if rng.random() < .6 else ['bob'],
                            'archive' if rng.random() < .5 else 'inn', f'Prose {i}') for i in range(5)]
            for i, e in enumerate(events):
                if i and rng.random() < .8:
                    e['references'] = [{'event_id': f'e{rng.randrange(i)}', 'kind': 'mentions', 'fields': ['text'], 'required': False}]
            story = validate_story({'schema_version': 1, 'title': 'Oracle', 'characters': [{'id': 'alice', 'name': 'Alice'}, {'id': 'bob', 'name': 'Bob'}],
                        'locations': [{'id': 'archive', 'name': 'Archive'}, {'id': 'inn', 'name': 'Inn'}], 'events': events})
            result = analyze(story, 'e0', {'text': 'Changed prose'})
            adjacency = {}
            for edge in build_graph(story)['edges']:
                if edge['type'] not in result['weights']: continue
                adjacency.setdefault(edge['source'], []).append((edge['target'], edge['weight']))
                adjacency.setdefault(edge['target'], []).append((edge['source'], edge['weight']))
            expected = {'e0': 1.0}
            def enumerate_paths(node, score, visited):
                for dest, weight in adjacency.get(node, []):
                    if dest in visited: continue
                    candidate = score * weight * result['weights']['decay']
                    expected[dest] = max(candidate, expected.get(dest, 0))
                    enumerate_paths(dest, candidate, visited | {dest})
            enumerate_paths('e0', 1, {'e0'})
            for row in result['impacts']:
                self.assertAlmostEqual(row['score'], expected.get(row['event_id'], 0), places=5, msg=f'trial {trial}')


if __name__ == '__main__':
    unittest.main()
