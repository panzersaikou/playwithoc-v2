"""Reusable place identities and explicit author confirmation per beat."""
UNKNOWN_NAMES = {'地点未标注', '未标注', '待确认', 'unknown', 'unspecified', 'unassigned'}


def known_name(name):
    return isinstance(name, str) and bool(name.strip()) and name.strip().casefold() not in UNKNOWN_NAMES


def location_catalog(episode_dir):
    from .legacy import read_json, stable_id
    setup = read_json(episode_dir / 'init/director.json', {})
    world = read_json(episode_dir / 'init/world.json', {})
    entries = read_json(episode_dir / 'init/locations.json', [])
    names = [setup.get('chapter_place')] + world.get('locations', [])
    entries = [*entries, *({'id': stable_id('l_', n), 'name': n} for n in names if known_name(n))]
    for path in sorted((episode_dir / 'subepisodes').glob('*/init/director.json')):
        meta = read_json(path, {})
        loc = meta.get('scene_location', {})
        if loc.get('status') == 'confirmed':
            entries.append(loc)
        entries.extend(meta.get('graph_contract', {}).get('new_locations', []))
    found = {}
    for loc in entries:
        if isinstance(loc, dict) and loc.get('id') and known_name(loc.get('name')):
            found.setdefault(loc['id'], {'id': loc['id'], 'name': loc['name'],
                                         'description': loc.get('description', '')})
    return list(found.values())


def add_location(root, saga_id, episode_id, name, description=''):
    from .legacy import WORKSPACE_LOCK, atomic_json, read_json, safe_episode, stable_id
    if not known_name(name) or len(name) > 120 or any(ord(c) < 32 for c in name):
        raise ValueError('Give this place a specific name (up to 120 characters).')
    if not isinstance(description, str) or len(description) > 3000:
        raise ValueError('Location description must be text, up to 3000 characters.')
    with WORKSPACE_LOCK:
        base = safe_episode(root, saga_id, episode_id)
        name = ' '.join(name.split())
        existing = next((p for p in location_catalog(base) if p['name'].casefold() == name.casefold()), None)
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
