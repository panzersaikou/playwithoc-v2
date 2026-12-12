"""Reusable place identities and explicit author confirmation per beat."""
UNKNOWN_NAMES = {'地点未标注', '未标注', '待确认', 'unknown', 'unspecified', 'unassigned'}


def normalize(name):
    return ' '.join(name.split()).casefold()


def known_name(name):
    return isinstance(name, str) and bool(name.strip()) and name.strip().casefold() not in UNKNOWN_NAMES and not name.strip().startswith('待确认 ·')


def location_catalog(episode_dir):
    from .legacy import read_json, stable_id
    setup = read_json(episode_dir / 'init/director.json', {})
    world = read_json(episode_dir / 'init/world.json', {})
    entries = read_json(episode_dir / 'init/locations.json', [])
    names = [setup.get('chapter_place')] + world.get('locations', [])
    entries = [*entries, *({'id': stable_id('l_', n), 'name': n} for n in names if known_name(n))]
    for path in sorted((episode_dir / 'subepisodes').glob('*/init/director.json')):
        meta = read_json(path, {})
        loc = meta.get('scene_location') or {}
        if loc.get('status') in ('confirmed', 'proposed'):
            entries.append(loc)
        contract = meta.get('graph_contract') or {}
        # Earlier exports copied the entire graph catalog into every beat.
        entries.extend(p for p in contract.get('new_locations', []) if isinstance(p, dict)
                       and p.get('id') == contract.get('location_id'))
    found = {}
    for loc in entries:
        if isinstance(loc, dict) and loc.get('id') and not loc.get('unknown') and known_name(loc.get('name')):
            found.setdefault(loc['id'], {'id': loc['id'], 'name': loc['name'],
                                         'description': loc.get('description', '')})
    unique = {}
    for place in found.values():
        unique.setdefault(normalize(place['name']), place)
    return list(unique.values())


def add_location(root, saga_id, episode_id, name, description=''):
    from .legacy import WORKSPACE_LOCK, atomic_json, read_json, safe_episode, stable_id
    if not known_name(name) or len(name) > 120 or any(ord(c) < 32 for c in name):
        raise ValueError('Give this place a specific name (up to 120 characters).')
    if not isinstance(description, str) or len(description) > 3000:
        raise ValueError('Location description must be text, up to 3000 characters.')
    with WORKSPACE_LOCK:
        base = safe_episode(root, saga_id, episode_id)
        name = ' '.join(name.split())
        existing = next((p for p in location_catalog(base) if normalize(p['name']) == normalize(name)), None)
        if existing:
            return existing
        loc = {'id': stable_id('l_', name), 'name': name, 'description': description.strip()}
        atomic_json(base / 'init/locations.json', read_json(base / 'init/locations.json', []) + [loc])
        return loc


def select_location(catalog, location_id, confirmed):
    if not location_id:
        return None
    if confirmed is not True:
        raise ValueError('Confirm the setting for this beat before generating.')
    loc = next((p for p in catalog if p['id'] == location_id), None)
    if loc is None:
        raise ValueError('Location was not found. Add or select a place from this episode.')
    return {**loc, 'status': 'confirmed'}


def generated_location(generated, episode, beat_id):
    from .legacy import stable_id
    contract = generated.get('graph_contract') or {}
    if not isinstance(contract, dict):
        raise ValueError('Model returned an invalid graph contract.')
    confirmed = episode.get('confirmed_scene_location')
    if confirmed:
        if contract.get('location_id') != confirmed['id']:
            raise ValueError('Model did not honor the confirmed location. No beat was saved; retry with a clear setting.')
        return dict(confirmed)
    entries = episode.get('locations', []) + contract.get('new_locations', [])
    proposed = next((p for p in entries if isinstance(p, dict) and p.get('id') == contract.get('location_id') and known_name(p.get('name'))), None)
    if proposed:
        return {'id': proposed['id'], 'name': proposed['name'], 'status': 'proposed'}
    return {'id': stable_id('l_unknown_', beat_id), 'name': '待确认', 'status': 'unknown'}


def assign_batch(story, ids, name):
    """Confirm one reusable place for a selection, without revising any prose."""
    from copy import deepcopy
    from .engine import validate_transition
    from .legacy import stable_id
    from .model import require, validate_story
    require(isinstance(ids, list) and ids and all(isinstance(i, str) for i in ids)
            and len(set(ids)) == len(ids), 'Select one or more distinct beats')
    require(known_name(name) and len(name) <= 120 and not any(ord(c) < 32 for c in name),
            'Enter a specific location name, up to 120 characters')
    result = deepcopy(story)
    events = {e['id']: e for e in result['events']}
    require(set(ids) <= events.keys(), 'Unknown beat')
    name = ' '.join(name.split())
    place = next((p for p in result['locations'] if not p.get('unknown')
                  and normalize(p['name']) == normalize(name)), None)
    if not place:
        place = {'id': stable_id('l_', name), 'name': name}
        result['locations'].append(place)
    for eid in ids:
        e = events[eid]
        require(not e['locked'] and e['status'] == 'active', 'Cannot change a locked or cancelled beat')
        require(e['location_status'] != 'confirmed', 'Use impact analysis to change an already confirmed location')
        e.update(location_id=place['id'], location_status='confirmed')
    used = {e['location_id'] for e in result['events']}
    result['locations'] = [p for p in result['locations'] if p['id'] in used or
                           (known_name(p['name']) and not p.get('unknown'))]
    result = validate_story(result)
    # Location-only changes cannot cause new missing fact prerequisites.
    blockers = [i['event_id'] for i in validate_transition(story, result)
                if i['reason'] != 'missing_preconditions']
    require(not blockers, '地点变化涉及必须核对的引用，请用单条修订分析影响范围。' + ', '.join(blockers))
    return result, place
