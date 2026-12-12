"""End-to-end story metadata tests with local substitutes for model and OC storage."""
from copy import deepcopy
from pathlib import Path
import importlib.util
import json
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend_new'))
from story_client import demo_workspace_service as engine
from storygraph.engine import analyze, build_graph
from storygraph.legacy import LegacyBridge, atomic_json, convert, read_json
from storygraph.llm import Model
from storygraph.model import apply_patch
from storygraph.retrieval import search
from storygraph.scenes import beat_view, clean_details, update_beat
from storygraph.store import Store, ConflictError


def details(when='dawn', place='Royal Castle'):
    return {'location': {'name': place, 'evidence': 'Royal Castle'},
            'time': {'label': when, 'evidence': when},
            'props': [{'name': 'Silver key', 'detail': 'Opens the archive', 'evidence': 'silver key'}]}


class SceneTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.ep = self.root/'saga/episodes/ep'
        self.base = self.ep/'subepisodes/beat_001'
        self.meta = self.base/'init/director.json'
        self.story_file = self.base/'final/story.txt'
        self.story_file.parent.mkdir(parents=True)
        self.story_file.write_text('At dawn Alice finds a silver key at the Royal Castle.')
        atomic_json(self.ep/'init/director.json', dict(saga_id='saga', episode_id='ep', episode_title='Keys',
                                                      selected_characters=['Alice', 'Mira']))
        atomic_json(self.ep/'init/world.json', dict(locations=['Royal Castle']))
        atomic_json(self.ep/'init/ocs.json', [dict(name='Alice'), dict(name='Mira')])
        atomic_json(self.meta, dict(subepisode_id='beat_001', title='The Meeting', characters=['Alice'],
                                    beat_index=1, status='accepted', branch_id='main', created_at='2026-01-01'))
        atomic_json(self.base/'candidate/revision.json', dict(story='A secret unaccepted clue.'))
        self.model = Mock(spec=Model)
        self.model.call.return_value = {'scene_details': details()}
        self.patch = patch.object(engine, 'SESS_ROOT', str(self.root))
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.store = Store(self.root/'workspace.db')
        self.bridge = LegacyBridge(self.root, self.store)
        self.data = dict(saga_id='saga', episode_id='ep', beat_id='beat_001', action='extract',
                         revision=beat_view(read_json(self.meta, {}), self.story_file.read_text())['revision'])

    def generate(self):
        text = 'At midnight Mira brings a silver key to the Royal Castle. ' + 'She closes the door behind her. '*29
        def respond(system, user, *args, **kwargs):
            self.assertIn('scene_details', system)
            self.assertIsNone(json.loads(user)['confirmed_scene_location'])
            return dict(llm_used=True, title='The lock', summary='A lock opens', story=text,
                        scene_details=details('midnight', 'royal    castle'),
                        graph_contract=dict(location_id='other', new_locations=[dict(id='other',name='Small room')],
                                            effects=[], requires=[], references=[]))
        with patch.object(engine, '_call_llm_json', side_effect=respond):
            beat = engine.initialize_sub_episode('saga', 'ep', 'Unlock', ['Mira'])
            engine.finalize_subepisode_story_only('saga', 'ep', beat['subepisode_id'])
        return beat

    def test_old_beat_confirmation_and_ai_generation_share_one_place_and_prop(self):
        original = self.story_file.read_bytes()
        a = update_beat(self.root, self.data, self.model)
        self.assertEqual(a['location']['status'], 'proposed')
        self.assertNotIn('unaccepted', json.dumps(self.model.call.call_args.args))
        self.assertEqual(self.story_file.read_bytes(), original)
        self.assertNotIn('graph_contract', read_json(self.meta, {}))
        b = update_beat(self.root, dict(self.data, action='confirm', revision=a['revision']), self.model)
        self.model.call.assert_called_once()
        self.assertEqual(b['location']['status'], 'confirmed')
        new = self.generate()
        self.assertEqual(new['attributes']['time']['label'], 'midnight')
        self.assertEqual(new['scene_location']['id'], b['location']['id'])
        timeline = engine.build_story_timeline('saga', 'ep')
        self.assertEqual(len(timeline['locations']), 1)
        self.assertTrue(all(e['attributes']['props'] for e in timeline['beats']))
        story = convert(self.ep)
        graph = build_graph(story)
        self.assertEqual(sum(n['type']=='prop' for n in graph['nodes']), 1)
        self.assertEqual(sum(e['type']=='appears_in' for e in graph['edges']), 2)
        self.assertEqual(sum(e['type']=='shared_prop' for e in graph['edges']), 1)
        self.assertFalse(any(e['type']=='shared_location' for e in graph['edges']))
        self.assertEqual(len(search(story, query='archive')), 2)
        self.assertEqual(search(story, query='midnight')[0]['event_id'], story['events'][1]['id'])
        view = analyze(story, story['events'][0]['id'], {'text':'Alice leaves with empty hands.'})
        hit = view['impacts'][1]
        self.assertEqual(hit['decision'], 'review')
        self.assertFalse(hit['mandatory'])
        self.assertEqual(hit['path'][0]['names'], ['Silver key'])
        self.assertEqual(view['proposed_story']['events'][0]['attributes']['props'], [])

    def test_stale_and_unknown_details_do_not_create_false_entities(self):
        raw = details()
        raw['time']['evidence'] = 'fabricated'
        raw['props'] += [dict(raw['props'][0], name='  SILVER KEY  '), dict(name='Coin', evidence='absent')]
        clean = clean_details(self.story_file.read_text(), raw)
        self.assertIsNone(clean['time'])
        self.assertEqual(len(clean['props']), 1)
        self.assertEqual(clean_details('Other prose.', clean)['props'], [])
        self.model.call.return_value = dict(scene_details=raw)
        before = self.meta.read_bytes()
        with self.assertRaises(ValueError):
            update_beat(self.root, self.data, self.model)
        self.assertEqual(before, self.meta.read_bytes())
        self.model.call.return_value = dict(scene_details=dict(time=None, props=[], location=None))
        result = update_beat(self.root, self.data, self.model)
        self.assertIsNone(result['time'])
        self.assertIsNone(result['location'])
        self.assertEqual([n['type'] for n in build_graph(convert(self.ep))['nodes'] if n['type'] in ('location','prop')], [])

    def test_stale_confirmation_and_external_edit_are_rejected(self):
        update_beat(self.root, self.data, self.model)
        with self.assertRaises(ConflictError):
            update_beat(self.root, dict(self.data, action='confirm'), self.model)
        self.story_file.write_text('Alice goes home.')
        event = convert(self.ep)['events'][0]
        self.assertIsNone(event['attributes']['time'])
        self.assertFalse(event['attributes']['props'])
        self.assertEqual(event['location_status'], 'unknown')

    def test_graph_round_trip_and_snapshot_reuse(self):
        self.generate()
        p = self.bridge.import_episode('saga','ep')
        self.assertEqual(p['id'],self.bridge.import_episode('saga','ep',reuse_id=p['id'])['id'])
        story = deepcopy(p['story'])
        story['provenance']['annotation_status']='structured'
        self.store.commit(p['id'], 1, story, {})
        self.bridge.publish(p['id'], 2)
        story = convert(self.ep)
        self.assertEqual(story['events'][1]['attributes']['props'][0]['name'], 'Silver key')
        changed = apply_patch(story, story['events'][1]['id'], {'text':'Mira changes her mind.'})
        self.assertEqual(changed['events'][1]['attributes']['props'], [])
        self.assertIsNone(changed['events'][1]['attributes']['time'])

    def test_branch_cannot_update_parent_and_inflight_changes_block_commit(self):
        folder = self.ep/'subepisodes/branch'
        atomic_json(folder/'init/director.json', dict(branch_id='alt', branch_from='beat_001', beat_index=2))
        (folder/'final').mkdir()
        (folder/'final/story.txt').write_text('Another outcome.')
        with self.assertRaises(ValueError):
            update_beat(self.root, dict(self.data, branch_id='alt'),self.model)
        self.model.call.assert_not_called()
        def change(*args):
            self.story_file.write_text('Concurrent edit.')
            return dict(scene_details=details())
        self.model.call.side_effect=change
        with self.assertRaises(ConflictError):
            update_beat(self.root,self.data,self.model)
        self.assertNotIn('scene_details',read_json(self.meta,{}))

    def test_original_create_route_to_persistent_cast_and_old_beat_extraction(self):
        spec=importlib.util.spec_from_file_location('scene_app', ROOT/'backend_new/app.py')
        app=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(app)
        client=app.app.test_client()
        library=[]
        with patch.object(app.save_oc,'oc_name_taken',side_effect=lambda name: any(o['name']==name for o in library)), \
             patch.object(app,'generate_oc',return_value=dict(personality='Observant',ability='Reads maps',appearance='Tall',age=24)) as gen, \
             patch.object(app.save_oc,'save_oc_to_neo4j',side_effect=lambda user,oc:library.append(oc.copy())), \
             patch.object(app.save_oc,'query_all_oc',return_value=library):
            data=dict(user_id='test',name='Nora',gender='female',description='A new guide',create_only=True)
            self.assertEqual(client.post('/oc/full_create',json=data).status_code,200)
            self.assertEqual(client.post('/oc/full_create',json=data).status_code,409)
            gen.assert_called_once()
            res=client.post('/api/v1/episodes/characters',json=dict(user_id='test',saga_id='saga',episode_id='ep',
                            existing_oc_name='Nora',entry_note='Brings the key.',after_beat_id='beat_001'))
            self.assertEqual(res.status_code,200,res.get_json())
            self.assertEqual(res.get_json()['data']['character']['ability'],'Reads maps')
            self.assertNotIn('Nora',read_json(self.meta,{})['characters'])
        with patch.object(Model,'call',return_value={'scene_details':details()}):
            res=client.post('/api/v1/beats/attributes',json=self.data)
            self.assertEqual(res.status_code,200,res.get_json())
            self.assertEqual(res.get_json()['data']['time']['label'],'dawn')
            single=client.get('/api/v1/sagas/saga/episodes/ep/subepisodes/beat_001')
            self.assertEqual(single.get_json()['data']['attributes']['props'][0]['name'],'Silver key')
