"""Regression tests for old revisions, location-only writes and evidence retrieval."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from storygraph.engine import build_graph
from storygraph.fixtures import base, event
from storygraph.legacy import LegacyBridge, atomic_json, convert, generation_context, read_json, text_hash
from storygraph.locations import assign_batch, location_catalog
from storygraph.llm import Model
from storygraph.model import apply_patch, validate_story
from storygraph.retrieval import search
from storygraph.service import Service
from storygraph.store import ConflictError, Store


def clue():
    return {'kind': 'clue', 'point': 'A marked shipment.', 'evidence': 'batch 07',
            'keywords': ['shipment', 'batch 07']}


class RevisionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root / 'workspace.sqlite3')
        self.model = Mock(spec=Model)
        self.model.status.return_value = {'configured': False}
        self.service = Service(self.store, self.model)
        self.bridge = LegacyBridge(self.root, self.store)
        self.episode = self.root / 'saga/episodes/ep'
        atomic_json(self.episode/'init/director.json', {'episode_title': 'A ledger'})
        atomic_json(self.episode/'init/world.json', {'locations': ['Old Castle']})
        for i, (actor, words) in enumerate([('Alice', 'Alice discovers batch 07.'),
                                             ('Mira', 'Mira deciphers batch 07.'),
                                             ('Alice', 'Alice watches a sparrow.')], 1):
            beat = self.episode/f'subepisodes/b{i}'
            atomic_json(beat/'init/director.json', {'title': 'Scene '+str(i), 'characters': [actor],
                                                    'beat_index': i, 'status': 'accepted'})
            (beat/'final').mkdir()
            (beat/'final/story.txt').write_text(words)
        atomic_json(self.episode/'subepisodes/b1/candidate/revision.json', {'story': 'UNACCEPTED'})
        atomic_json(self.episode/'memory/global.json', {'notes': 'Keep this memory'})
        self.project = self.bridge.import_episode('saga', 'ep')
        self.pid = self.project['id']
        self.story = self.project['story']
        self.ids = [e['id'] for e in self.story['events']]
        self.data = dict(version=1, name=' old   CASTLE ', event_ids=self.ids[:2], confirmed=True)

    def test_old_graph_has_attributes_and_similarity_is_read_only(self):
        p = self.service.workspace(self.pid)
        attrs = [n['attributes'] for n in p['graph']['nodes'] if n['type'] == 'event']
        self.assertEqual(attrs[0]['key_points'][0]['evidence'], 'Alice discovers batch 07.')
        self.assertIsNone(attrs[0]['location'])
        self.assertFalse(any(n['type'] == 'location' for n in p['graph']['nodes']))
        self.assertIn('07', attrs[0]['keywords'])
        self.assertEqual(search(self.story, query='待确认'), [])
        hits = self.service.search(self.pid, dict(version=1, query='BATCH ０７'))['results']
        self.assertEqual({h['event_id'] for h in hits}, set(self.ids[:2]))
        nearest = self.service.search(self.pid, dict(version=1, event_id=self.ids[0], limit=1))['results'][0]
        self.assertEqual(nearest['event_id'], self.ids[1])
        self.assertIn('batch', nearest['matches'])
        self.assertIn('07', nearest['evidence'])
        self.assertEqual(self.service.workspace(self.pid), p)
        self.model.call.assert_not_called()

    def test_chinese_clues_after_intro_and_cancelled_exclusion(self):
        s = base()
        text = '她关门。风停了。窗外落雨。她发现纸条写着批次 07。'
        s['events'] = [event('a', 1, '纸条', ['alice'], 'dock', text),
                       event('b', 2, '名单', ['mira'], 'tower', '批次 07 只分配给许棠。'),
                       event('c', 3, '废稿', ['guard'], 'library', '批次 07。')]
        s['events'][-1]['status'] = 'cancelled'
        s = validate_story(s)
        self.assertTrue(any('批次 07' in p['point'] for p in s['events'][0]['attributes']['key_points']))
        self.assertEqual(search(s, event_id='a')[0]['event_id'], 'b')
        hits = search(s, query='批次 07')
        self.assertEqual({h['event_id'] for h in hits}, {'a', 'b'})
        self.assertTrue(all('批次' in h['matches'] and 0 < h['score'] <= 1 for h in hits))
        self.assertEqual(search(s, query='龙虾'), [])
        with self.assertRaises(ValueError):
            search(s, event_id='c')

    def test_matching_model_points_refresh_and_cannot_overwrite_contracts(self):
        self.model.call.return_value = {'events': [
            {'id': eid, 'key_points': [clue() if i < 2 else dict(clue(), evidence='sparrow',
             point='A small bird.', keywords=['bird'])], 'text': 'bad'} for i, eid in enumerate(self.ids)]}
        self.service.enrich(self.pid, {'version': 1, 'confirmed': True})
        s = self.store.get(self.pid)['story']
        self.assertEqual(s['events'][0]['text'], self.story['events'][0]['text'])
        self.assertEqual(len(search(s, query='shipment')), 2)
        self.assertEqual(s['events'][0]['attributes']['source'], 'model')
        self.assertEqual(s['provenance']['annotation_status'], 'pending')
        s = apply_patch(s, self.ids[0], {'text': 'Alice drops the note.'})
        self.assertEqual(s['events'][0]['attributes']['source'], 'local')
        self.assertEqual([h['event_id'] for h in search(s, query='shipment')], [self.ids[1]])
        with self.assertRaises(ConflictError):
            self.service.search(self.pid, {'query': 'batch', 'version': 1})

    def test_invalid_evidence_rolls_back_all_groups(self):
        s = deepcopy(self.story)
        s['events'] = [dict(s['events'][0], id='e'+str(i), order=i) for i in range(7)]
        p = self.store.create(s)
        self.model.call.side_effect = [
            {'events': [{'id': 'e'+str(i), 'key_points': [clue()]} for i in range(6)]},
            {'events': [{'id': 'e6', 'key_points': [dict(clue(), evidence='invented')]}]}]
        with self.assertRaisesRegex(ValueError, '引文'):
            self.service.enrich(p['id'], {'version': 1, 'confirmed': True})
        self.assertEqual(self.store.get(p['id']), p)

    def test_generated_model_points_round_trip_and_text_hash_expiry(self):
        path = self.episode/'subepisodes/b1/init/director.json'
        meta = read_json(path, {})
        meta.update(graph_contract={'key_points': [clue()]}, graph_text_hash=text_hash('Alice discovers batch 07.'))
        atomic_json(path, meta)
        self.assertEqual(convert(self.episode)['events'][0]['attributes']['source'], 'model')
        (self.episode/'subepisodes/b1/final/story.txt').write_text('Someone else discovers batch 07.')
        self.assertEqual(convert(self.episode)['events'][0]['attributes']['source'], 'local')

    def test_generation_and_annotation_accept_only_grounded_model_points(self):
        model = Model()
        raw = event('new', 4, 'Arrival', [], self.story['locations'][0]['id'], 'A seal marks batch 07.')
        raw['key_points'] = [clue()]
        with patch.object(model, 'call', side_effect=[{'event': raw}, {'ok': True, 'issues': []}]):
            story = model.generate(self.story, 'Show the seal', 'new', 4)
        self.assertEqual(story['events'][-1]['attributes']['source'], 'model')
        rows = [{'id': eid, 'key_points': [clue()]} for eid in self.ids]
        with patch.object(model, 'call', side_effect=[{'events': rows}] + [{'ok': True, 'issues': []}]*3):
            checked = model.annotate(self.story)
        self.assertEqual([e['attributes']['source'] for e in checked['events']], ['model', 'model', 'local'])
        self.assertEqual([e['text'] for e in checked['events']], [e['text'] for e in self.story['events']])

    def test_newly_proposed_model_location_id_survives_location_only_sync(self):
        story = deepcopy(self.story)
        story['locations'].append({'id': 'castle_west', 'name': 'West Castle'})
        story['events'][0].update(location_id='castle_west', location_status='proposed')
        self.store.commit(self.pid, 1, story, {'operation': 'annotate'})
        data = dict(self.data, name='West Castle', version=2, sync_source=True)
        self.service.assign_locations(self.pid, data, self.bridge)
        self.assertEqual(convert(self.episode)['events'][0]['location_id'], 'castle_west')

    def test_same_custom_place_reused_across_separate_batches(self):
        request = dict(self.data, name='Harbor', sync_source=True)
        a = self.service.assign_locations(self.pid, request, self.bridge)
        b = self.service.assign_locations(self.pid, dict(request, name='harbor', version=2,
                                           event_ids=self.ids[2:]), self.bridge)
        self.assertEqual(a['location']['id'], b['location']['id'])
        self.assertEqual({e['location_id'] for e in convert(self.episode)['events']}, {a['location']['id']})
        self.assertEqual(len([p for p in location_catalog(self.episode) if p['name']=='Harbor']), 1)

    def test_pre_v22_sqlite_revision_can_preview_commit_and_restore(self):
        raw = deepcopy(self.story)
        for e in raw['events']:
            e.pop('attributes')
        with self.store.connection() as db:
            db.execute('UPDATE revisions SET story=? WHERE project_id=?', (json.dumps(raw), self.pid))
        plan = self.service.preview(self.pid, dict(version=1, target_id=self.ids[0], patch={'text': 'A lantern.'}))
        committed = self.service.commit(self.pid, {'plan_id': plan['plan_id']})
        self.assertIn('lantern', committed['story']['events'][0]['attributes']['keywords'])
        restored = self.store.restore(self.pid, 1, 2)
        self.assertEqual(restored['story'], self.story)

    def test_batch_sync_pending_story_only_edits_selected_metadata(self):
        files = {p: p.read_bytes() for p in self.episode.rglob('*') if p.is_file()}
        result = self.service.assign_locations(self.pid, dict(self.data, sync_source=True), self.bridge)
        self.assertTrue(Path(result['backup']).is_dir())
        self.assertEqual(result['location']['name'], 'Old Castle')
        self.assertEqual([p['name'] for p in location_catalog(self.episode)], ['Old Castle'])
        source = convert(self.episode)
        self.assertEqual(source['provenance']['annotation_status'], 'pending')
        self.assertEqual([e['attributes']['location'] for e in source['events']], ['Old Castle', 'Old Castle', None])
        self.assertEqual(len(search(source, query='castle')), 2)
        self.assertEqual([n['label'] for n in build_graph(source)['nodes'] if n['type']=='location'], ['Old Castle'])
        self.assertEqual(sum(r['type'] == 'shared_location' for r in build_graph(source)['edges']), 1)
        changed = {p for p in files if p.read_bytes() != files[p]}
        self.assertEqual(changed, {self.episode/f'subepisodes/b{i}/init/director.json' for i in (1, 2)})
        self.assertEqual(set(files), {p for p in self.episode.rglob('*') if p.is_file()})
        meta = read_json(self.episode/'subepisodes/b1/init/director.json', {})
        context = generation_context({}, [dict(meta, subepisode_id='b1')])
        self.assertEqual(context['previous_events'][0]['scene_location']['name'], 'Old Castle')
        self.service.assign_locations(self.pid, dict(self.data, event_ids=self.ids[2:], version=2,
                                                     sync_source=True), self.bridge)
        self.assertTrue(all(e['location_status']=='confirmed' for e in convert(self.episode)['events']))

    def test_graph_only_does_not_touch_source_and_checks_versions(self):
        self.service.assign_locations(self.pid, dict(self.data, name='Harbor'))
        self.assertTrue(all(e['location_status']=='unknown' for e in convert(self.episode)['events']))
        with self.assertRaises(ConflictError):
            self.service.assign_locations(self.pid, self.data)
        with self.assertRaisesRegex(ValueError, 'already confirmed'):
            self.service.assign_locations(self.pid, dict(self.data, version=2))

    def test_batch_is_atomic_and_checks_source_fingerprint(self):
        request = dict(self.data, sync_source=True)
        with patch.object(self.store, 'commit', side_effect=ConflictError('concurrent')):
            with self.assertRaises(ConflictError):
                self.service.assign_locations(self.pid, request, self.bridge)
        self.assertEqual(convert(self.episode)['events'], self.story['events'])
        (self.episode/'subepisodes/b2/final/story.txt').write_text('New version')
        with self.assertRaises(ConflictError):
            self.service.assign_locations(self.pid, request, self.bridge)
        self.assertEqual(self.store.get(self.pid), self.project)

    def test_batch_rejects_locks_unconfirmed_requests_branches_and_conflicting_references(self):
        for bad in [dict(name='地点未标注'), dict(confirmed=False), dict(event_ids=self.ids+['missing']),
                    dict(event_ids=[]), dict(event_ids=self.ids*2)]:
            with self.assertRaises(ValueError):
                self.service.assign_locations(self.pid, {**self.data, **bad})
        fork = self.store.branch(self.pid)
        with self.assertRaises(ValueError):
            self.service.assign_locations(fork['id'], dict(self.data, sync_source=True), self.bridge)
        for change in [dict(locked=True), dict(status='cancelled')]:
            story = deepcopy(self.story)
            story['events'][0].update(change)
            with self.assertRaises(ValueError):
                assign_batch(story, self.ids, 'Castle')
        self.story['events'][1]['references'] = [
            dict(event_id=self.ids[0], required=True, fields=['location_id'], kind='recalls')]
        with self.assertRaisesRegex(ValueError, '引用'):
            assign_batch(self.story, self.ids, 'Castle')

    def test_http_routes_and_token(self):
        from flask import Flask
        from storygraph.legacy_server import mount_graph
        client = mount_graph(Flask(__name__), self.service, self.bridge).test_client()
        url = '/api/projects/' + self.pid + '/'
        headers = {'X-Workspace-Token': client.get('/api/config').get_json()['token']}
        self.assertEqual(client.post(url+'confirm-locations', json=self.data).status_code, 403)
        resp = client.post(url+'confirm-locations', headers=headers, json=self.data)
        self.assertEqual(resp.status_code, 200, resp.get_json())
        resp = client.post(url+'search', headers=headers, json=dict(version=2, query='castle'))
        self.assertEqual(len(resp.get_json()['results']), 2)
        resp = client.post(url+'extract-points', headers=headers, json={'version': 2})
        self.assertEqual(resp.status_code, 400)
        self.model.call.assert_not_called()
