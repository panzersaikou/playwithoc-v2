"""Read accepted v1 workspaces and apply reviewed graph revisions back to them."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import threading
import uuid

from .engine import digest, materialize
from .fixtures import event
from .model import ValidationError, require, validate_story
from .store import ConflictError
from .retrieval import model_attributes

CONTRACT_FIELDS = ('requires', 'effects', 'references', 'important', 'importance_reason')
WORKSPACE_LOCK = threading.RLock()


def stable_id(prefix, name):
    return prefix + hashlib.sha256(str(name).encode()).hexdigest()[:12]


def text_hash(text):
    return hashlib.sha256(text.encode()).hexdigest()


def read_json(path, default):
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else deepcopy(default)


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.tmp-' + uuid.uuid4().hex)
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.replace(temp, path)


def safe_episode(root, saga, episode):
    require(all(isinstance(x, str) and x and x not in ('.', '..') and
                '/' not in x and '\\' not in x for x in (saga, episode)), 'Invalid workspace identifiers')
    path = (Path(root) / saga / 'episodes' / episode).resolve()
    require(path.is_relative_to(Path(root).resolve()), 'Workspace escapes configured root')
    require((path / 'init/director.json').is_file(), 'Existing episode was not found')
    return path


def _rows(episode):
    rows = []
    for folder in sorted((episode / 'subepisodes').glob('*')):
        if not folder.is_dir():
            continue
        require(folder.resolve().is_relative_to(episode.resolve()), 'Linked beat escapes workspace')
        meta = read_json(folder / 'init/director.json', {})
        # Pending candidates and unfinalized turns are never accepted story text.
        choices = [folder / 'final/story.txt', folder / 'draft/story.txt']
        text = next((p.read_text(encoding='utf-8') for p in choices if p.is_file()), '')
        if text or meta.get('status') == 'cancelled':
            rows.append({'meta': meta, 'id': folder.name, 'text': text})
    return sorted(rows, key=lambda r: (int(r['meta'].get('beat_index') or 0),
                                      r['meta'].get('created_at', ''), r['id']))


def _lineage(rows, branch, seen=None):
    seen = set() if seen is None else set(seen)
    require(branch not in seen, 'Cyclic branch ancestry')
    seen.add(branch)
    own = [r for r in rows if (r['meta'].get('branch_id') or 'main') == branch]
    require(own, 'No story beats found for this branch')
    if branch == 'main':
        return own
    first = own[0]['meta']
    parent_id = first.get('branch_from') or first.get('parent_beat_id')
    parent = next((r for r in rows if r['id'] == parent_id), None)
    require(parent is not None, 'Branch ancestor is missing; refusing an incomplete history')
    previous = _lineage(rows, parent['meta'].get('branch_id') or 'main', seen)
    return previous[:next(i for i, r in enumerate(previous) if r['id'] == parent_id) + 1] + own


def convert(episode_dir, branch_id='main'):
    from .cast import additions_at, available_additions
    from .locations import known_name, location_catalog
    from .scenes import clean_details, current_place
    episode = Path(episode_dir).resolve()
    setup = read_json(episode / 'init/director.json', {})
    world = read_json(episode / 'init/world.json', {})
    profiles = read_json(episode / 'init/ocs.json', [])
    rows = _lineage(_rows(episode), branch_id)
    profiles = profiles if isinstance(profiles, list) else []
    profiles += available_additions(additions_at(episode), [dict(r['meta'], subepisode_id=r['id']) for r in rows],
                                    branch_id, appeared_only=True)
    names = sorted({n for r in rows for n in r['meta'].get('characters', [])} |
                   {p['name'] for p in profiles if isinstance(p, dict) and p.get('name')})
    by_name = {p['name']: p for p in profiles if isinstance(p, dict) and p.get('name')}
    characters = [{'id': stable_id('c_', n), 'name': n, 'profile': by_name.get(n, {})} for n in names]
    default_place = setup.get('chapter_place') or '地点未标注'
    places = [default_place] + [p for p in world.get('locations', []) if isinstance(p, str) and p.strip()]
    locations = {stable_id('l_', n): {'id': stable_id('l_', n), 'name': n} for n in places}
    locations.update({p['id']: p for p in location_catalog(episode)})
    story = {'schema_version': 1, 'title': setup.get('episode_title') or episode.name,
             'branch_id': branch_id, 'characters': characters, 'locations': [],
             'initial_facts': [], 'events': [],
             'context': {'world': world, 'episode': setup},
             'provenance': {'source': 'playwithoc-demo', 'episode': episode.name,
                            'source_branch': branch_id, 'annotation_status': 'pending'}}
    pending = []
    for order, r in enumerate(rows, 1):
        meta, old_id, text = r['meta'], r['id'], r['text']
        e = event(stable_id('e_', old_id), order, meta.get('title') or old_id,
                  [stable_id('c_', n) for n in meta.get('characters', [])],
                  stable_id('l_', default_place), text)
        e['summary'] = meta.get('summary') or text[:180]
        e['source_beat_id'] = old_id
        scene = current_place(meta, text)
        e['scene_details'] = clean_details(text, meta.get('scene_details'))
        if scene.get('status') in ('confirmed', 'proposed') and known_name(scene.get('name')):
            locations[scene['id']] = {'id': scene['id'], 'name': scene['name']}
            e['location_id'] = scene['id']
            e['location_status'] = scene['status']
        elif known_name(default_place):
            e['location_status'] = 'proposed'
        else:
            unknown_id = stable_id('l_unknown_', old_id)
            locations[unknown_id] = {'id': unknown_id, 'name': '待确认 · ' + e['title'], 'unknown': True}
            e['location_id'] = unknown_id
            e['location_status'] = 'unknown'
        e['locked'] = (meta.get('branch_id') or 'main') != branch_id
        if meta.get('status') == 'cancelled':
            e['status'] = 'cancelled'
        contract = meta.get('graph_contract')
        if isinstance(contract, dict) and meta.get('graph_text_hash') == text_hash(text):
            for loc in contract.get('new_locations', []):
                if (isinstance(loc, dict) and loc.get('id') and loc['id'] == contract.get('location_id')
                        and known_name(loc.get('name')) and not loc.get('unknown')):
                    locations[loc['id']] = loc
            e['attributes'] = model_attributes(text, contract.get('key_points'))
            for field in CONTRACT_FIELDS:
                if field in contract:
                    e[field] = deepcopy(contract[field])
            if (scene.get('status') != 'confirmed' and contract.get('location_id') in locations and
                    known_name(locations[contract['location_id']]['name']) and not locations[contract['location_id']].get('unknown')):
                e['location_id'] = contract['location_id']
                e['location_status'] = 'proposed' if known_name(locations[e['location_id']]['name']) else 'unknown'
        else:
            pending.append(e['id'])
        if (meta.get('scene_details') or {}).get('text_hash') == text_hash(text):
            e['attributes'] = model_attributes(text, meta.get('scene_points')) or e.get('attributes')
        if meta.get('introduced_characters'):
            e['important'] = True
            e['importance_reason'] = 'Main-character introduction: ' + ', '.join(meta['introduced_characters'])
        story['events'].append(e)
    used_locations = {e['location_id'] for e in story['events']}
    story['locations'] = [p for p in locations.values() if p['id'] in used_locations or known_name(p['name'])]
    saved = read_json(episode / 'graph' / (stable_id('branch_', branch_id) + '.json'), {})
    current_texts = {r['id']: text_hash(r['text']) for r in rows}
    if saved.get('source_texts') and all(current_texts.get(k) == v for k, v in saved['source_texts'].items()):
        story['initial_facts'] = saved.get('initial_facts', [])
    story['provenance']['source_fingerprint'] = digest({'setup': setup, 'world': world,
                                                      'profiles': profiles, 'rows': rows})
    story['provenance']['pending_event_ids'] = pending
    try:
        story = validate_story(story)
    except ValidationError:
        # Malformed or now-inapplicable generated contracts must not block reading old prose.
        for e in story['events']:
            e.update(requires=[], effects=[], references=[], important=False, importance_reason='')
            if e['location_id'] not in {p['id'] for p in story['locations']}:
                e['location_id'] = stable_id('l_', default_place)
                e['location_status'] = 'unknown'
                story['locations'].append({'id': e['location_id'], 'name': default_place})
        story['initial_facts'] = []
        story['provenance']['pending_event_ids'] = [e['id'] for e in story['events']]
        story = validate_story(story)
    state = materialize(story)
    if not story['provenance']['pending_event_ids'] and all(state['events'][e['id']]['valid'] for e in story['events'] if e['status'] == 'active'):
        story['provenance']['annotation_status'] = 'structured'
    return story


def generation_context(episode, previous_beats, lineage=None, root=None):
    """Names and IDs shared by the old prose API and new graph contracts."""
    names = [p['name'] for p in episode.get('ocs', []) if isinstance(p, dict) and p.get('name')]
    place = episode.get('director', {}).get('chapter_place') or '地点未标注'
    initial, accepted_state = [], []
    d = episode.get('director', {})
    if root and d.get('saga_id') and d.get('episode_id'):
        branch = (lineage or {}).get('branch_id') or 'main'
        saved = read_json(Path(root) / d['saga_id'] / 'episodes' / d['episode_id'] / 'graph' /
                          (stable_id('branch_', branch) + '.json'), {})
        texts = {b['subepisode_id']: text_hash(b.get('final_story') or b.get('draft_story') or '') for b in previous_beats}
        if saved.get('source_texts') and all(texts.get(k) == v for k, v in saved['source_texts'].items()):
            initial = saved.get('initial_facts', [])
            accepted_state = saved.get('state', [])
    return {'initial_facts': initial, 'accepted_graph_state': accepted_state,
            'characters': [{'id': stable_id('c_', n), 'name': n} for n in names],
            'locations': episode.get('locations', []),
            'default_location': {'id': stable_id('l_', place), 'name': place},
            'previous_events': [{'id': stable_id('e_', b['subepisode_id']),
                                 'story': b.get('final_story') or b.get('draft_story') or '',
                                 'scene_location': b.get('scene_location') or {},
                                 'scene_details': b.get('scene_details') or {},
                                 'contract': b.get('graph_contract') or {}}
                                for b in previous_beats if b.get('status') != 'cancelled']}


class LegacyBridge:
    def __init__(self, root, store):
        self.root, self.store = Path(root).resolve(), store

    def episodes(self):
        result = []
        for p in sorted(self.root.glob('*/episodes/*/init/director.json')):
            ep = p.parent.parent
            if not ep.resolve().is_relative_to(self.root):
                continue
            setup = read_json(p, {})
            branches = sorted({r['meta'].get('branch_id') or 'main' for r in _rows(ep)})
            result.append({'saga_id': ep.parent.parent.name, 'episode_id': ep.name,
                           'title': setup.get('episode_title') or ep.name, 'branches': branches})
        return result

    def import_episode(self, saga_id, episode_id, branch_id='main', reuse_id=None):
        path = safe_episode(self.root, saga_id, episode_id)
        story = convert(path, branch_id)
        story['provenance']['saga_id'] = saga_id
        if isinstance(reuse_id, str) and reuse_id:
            try:
                existing = self.store.get(reuse_id)
            except KeyError:
                pass
            else:
                if existing['story'] == story:
                    return existing
        return self.store.create(story)

    def sync_locations(self, pid, version, story, place, metadata):
        """Write only selected location metadata, even before semantic annotation."""
        from .locations import assign_batch, normalize
        with WORKSPACE_LOCK:
            prov = story.get('provenance', {})
            require(prov.get('source') == 'playwithoc-demo' and story['branch_id'] == prov.get('source_branch'),
                    'Only the original imported branch can update its source')
            episode = safe_episode(self.root, prov['saga_id'], prov['episode'])
            current = convert(episode, story['branch_id'])
            if current['provenance']['source_fingerprint'] != prov['source_fingerprint']:
                raise ConflictError('原故事已更新，请重新导入当前故事快照再补地点。')
            ids = metadata['event_ids']
            # Enforce the source branch’s own locks and hard references as well.
            # A model annotation may have proposed a new, non-hashed ID in the
            # graph after import. Preserve that ID if the source has no collision.
            if not any(p['id'] == place['id'] or normalize(p['name']) == normalize(place['name'])
                       for p in current['locations']):
                current['locations'].append({'id': place['id'], 'name': place['name']})
            _, original_place = assign_batch(current, ids, place['name'])
            require(original_place['id'] == place['id'] and
                    normalize(original_place['name']) == normalize(place['name']),
                    'The place catalog changed. Re-import the story first.')
            originals = {e['id']: e for e in current['events']}
            edited = {e['id']: e for e in story['events']}
            updates = {}
            for eid in ids:
                old = originals[eid]
                require(edited[eid].get('source_beat_id') == old['source_beat_id'] and
                        edited[eid]['text'] == old['text'], 'Review unsynced story text before applying locations')
                path = episode / 'subepisodes' / old['source_beat_id'] / 'init/director.json'
                require(path.resolve().is_relative_to(episode) and path.is_file(), 'Missing original beat metadata')
                meta = read_json(path, {})
                meta['scene_location'] = {'id': place['id'], 'name': place['name'], 'status': 'confirmed'}
                contract = meta.get('graph_contract')
                if isinstance(contract, dict) and contract:
                    contract.update(location_id=place['id'], new_locations=[original_place])
                updates[path] = meta
            backup = self.root / '.graph-backups' / uuid.uuid4().hex
            for path in updates:
                copy = backup / path.relative_to(episode)
                copy.parent.mkdir(exist_ok=True, parents=True)
                shutil.copy2(path, copy)
            written = []
            try:
                for path, meta in updates.items():
                    atomic_json(path, meta)
                    written.append(path)
                refreshed = convert(episode, story['branch_id'])
                prov['source_fingerprint'] = refreshed['provenance']['source_fingerprint']
                return self.store.commit(pid, version, story, {**metadata, 'backup': str(backup)})
            except Exception:
                for path in written:
                    shutil.copy2(backup / path.relative_to(episode), path)
                raise

    def publish(self, pid, version):
        with WORKSPACE_LOCK:
            p = self.store.get(pid)
            if p['version'] != version:
                raise ConflictError('Graph version changed; refresh before applying')
            story = p['story']
            provenance = story.get('provenance', {})
            require(provenance.get('source') == 'playwithoc-demo', 'This is not an imported story')
            require(story['branch_id'] == provenance.get('source_branch'),
                    'An independent graph branch cannot overwrite the original branch')
            require(provenance.get('annotation_status') != 'pending', 'Build and check the semantic graph first')
            state = materialize(story)
            require(all(state['events'][e['id']]['valid'] for e in story['events'] if e['status'] == 'active'), 'Story has unsupported prerequisites')
            episode = safe_episode(self.root, provenance['saga_id'], provenance['episode'])
            current = convert(episode, provenance['source_branch'])
            if current['provenance']['source_fingerprint'] != provenance['source_fingerprint']:
                raise ConflictError('Original story changed; re-import before applying graph revisions')
            originals = {e['id']: e for e in current['events']}
            require(set(originals) == {e['id'] for e in story['events']},
                    'Apply supports existing beats only; continue generating in the original workspace')
            for e in story['events']:
                require(e.get('source_beat_id') == originals[e['id']]['source_beat_id'], 'Source beat identity changed')
                if originals[e['id']]['locked']:
                    require(e['text'] == originals[e['id']]['text'] and e['status'] == originals[e['id']]['status'],
                            'Cannot overwrite inherited branch ancestors')
            backup = self.root / '.graph-backups' / uuid.uuid4().hex
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(episode, backup)
            names = {c['id']: c['name'] for c in story['characters']}
            def character_states(facts):
                result = {}
                for cid, name in names.items():
                    values = {f['key']: f['value'] for f in facts if f['scope'] == cid}
                    # Graph-backed knowledge replaces stale narrative summaries after a repair.
                    result[name] = {'knowledge': json.dumps(values, ensure_ascii=False), 'graph_facts': values}
                    result[name].update({k: v for k, v in values.items()
                                         if k in ('goal', 'emotion', 'location', 'relationship', 'attitude', 'intent')})
                return result
            try:
                for e in story['events']:
                    if originals[e['id']]['locked']:
                        continue
                    folder = episode / 'subepisodes' / e['source_beat_id']
                    meta = read_json(folder / 'init/director.json', {})
                    place = next(p for p in story['locations'] if p['id'] == e['location_id'])
                    meta['scene_location'] = {'id': place['id'], 'name': place['name'],
                                              'status': e['location_status']}
                    meta.pop('scene_points', None)
                    meta.update(title=e['title'], summary=e['summary'], scene_details=e.get('scene_details', {}),
                                characters=[names[c] for c in e['participants']],
                                status='cancelled' if e['status'] == 'cancelled' else 'accepted',
                                graph_contract={**{k: deepcopy(e[k]) for k in CONTRACT_FIELDS},
                                                'location_id': e['location_id'],
                                                'new_locations': [place] if e['location_status'] != 'unknown' else [],
                                                'key_points': e['attributes']['key_points']
                                                if e['attributes']['source'] == 'model' else []},
                                graph_text_hash=text_hash(e['text']), graph_revision={'project_id': pid, 'version': version})
                    meta['character_state_snapshot'] = character_states(state['events'][e['id']]['after'])
                    meta['character_state_delta'] = {}
                    meta['graph_applied_turn_count'] = sum(p.is_dir() for p in (folder / 'turns').glob('*'))
                    atomic_json(folder / 'init/director.json', meta)
                    (folder / 'final').mkdir(exist_ok=True)
                    (folder / 'final/story.txt').write_text(e['text'], encoding='utf-8')
                    if (folder / 'candidate/revision.json').is_file():
                        atomic_json(folder / 'candidate/rejected.json', {'rejected': True, 'reason': 'superseded_by_graph'})
                atomic_json(episode / 'graph' / (stable_id('branch_', story['branch_id']) + '.json'),
                            {'initial_facts': story['initial_facts'],
                             'state': state['state'],
                             'source_texts': {e['source_beat_id']: text_hash(e['text']) for e in story['events']}})
                if story['branch_id'] == 'main':
                    memory = read_json(episode / 'memory/global.json', {})
                    memory['workspace_version'] = int(memory.get('workspace_version') or 0) + 1
                    memory['graph_state'] = state['state']
                    memory['story_summary'] = '\n'.join(e['summary'] for e in story['events'] if e['status'] == 'active')
                    atomic_json(episode / 'memory/global.json', memory)
                    for name, value in character_states(state['state']).items():
                        # Only update already-existing agent memory files within this episode.
                        path = (episode / 'memory/agents' / (name + '.memory.json')).resolve()
                        if path.is_relative_to(episode.resolve()) and path.is_file():
                            memory = read_json(path, {})
                            memory.setdefault('last_state', {}).update(value)
                            atomic_json(path, memory)
                refreshed = convert(episode, story['branch_id'])
                updated = deepcopy(story)
                updated['provenance']['source_fingerprint'] = refreshed['provenance']['source_fingerprint']
                result = self.store.commit(pid, version, updated, {'operation': 'apply_to_original', 'backup': str(backup)})
            except Exception:
                # Restore the complete pre-write episode on ordinary failures. Backup survives crashes too.
                shutil.rmtree(episode)
                shutil.copytree(backup, episode)
                raise
            return {**result, 'backup': str(backup), 'applied': True}
