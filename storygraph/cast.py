"""Episode-local characters introduced after writing has already started."""
from copy import deepcopy
from datetime import datetime, timezone


def additions_at(episode_dir):
    from .legacy import read_json
    return read_json(episode_dir / 'init/cast_additions.json', [])


def available_additions(additions, beats, branch_id='main', appeared_only=False):
    ids = {b.get('subepisode_id') for b in beats}
    branches = {b.get('branch_id') or 'main' for b in beats} | {branch_id}
    appeared = {name for b in beats for name in b.get('characters', [])}
    result = []
    for profile in additions:
        entry = profile['story_entry']
        eligible = (entry['branch_id'] in branches and
                    (not entry['after_beat_id'] or entry['after_beat_id'] in ids))
        if profile['name'] in appeared or (eligible and not appeared_only):
            result.append(profile)
    return result


def episode_for_path(episode, beats, branch_id='main'):
    """Entry plans are local to their path; memory comes only from that path."""
    result = deepcopy(episode)
    additions = episode.get('cast_additions', [])
    allowed = available_additions(additions, beats, branch_id)
    result['ocs'] = deepcopy(episode.get('base_ocs', episode.get('ocs', []))) + deepcopy(allowed)
    result['cast_additions'] = deepcopy(allowed)
    result['director']['selected_characters'] = [p['name'] for p in result['ocs']]
    for profile in additions:
        result['agent_memory'].pop(profile['name'], None)
    for profile in allowed:
        name = profile['name']
        state = {'goal': profile.get('goal', ''), 'knowledge': 'Only personal background; no automatic knowledge of earlier scenes.'}
        for beat in beats:
            snapshot = beat.get('character_state_snapshot') or beat.get('character_state_delta') or {}
            if name in beat.get('characters', []) and isinstance(snapshot.get(name), dict):
                state.update(snapshot[name])
        result['agent_memory'][name] = {'name': name, 'profile': profile, 'last_state': state,
                                        'short_term_memory': []}
    return result


def validate_focal_characters(episode, names):
    available = {p['name'] for p in episode.get('ocs', [])}
    if not isinstance(names, list) or any(not isinstance(n, str) or n not in available for n in names):
        raise ValueError('Choose characters available on this story path. Add a new main character before generating their entrance.')


def add_character(root, saga_id, episode_id, profile, entry_note, branch_id='main',
                  after_beat_id='', related_character='', relationship='', linked_beat_id=''):
    from .legacy import WORKSPACE_LOCK, _lineage, _rows, atomic_json, read_json, safe_episode, stable_id

    def text(value, label, limit=3000, required=False):
        if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
            raise ValueError(f'{label} must be text' + (' and cannot be empty.' if required else '.'))
        return value.strip()

    if not isinstance(profile, dict):
        raise ValueError('Character profile must be an object.')
    name = text(profile.get('name'), 'Character name', 80, True)
    if name in ('.', '..') or any(c in name for c in '/\\\x00') or any(ord(c) < 32 for c in name):
        raise ValueError('Character name cannot contain path separators or control characters.')
    note = text(entry_note, 'Entrance description', required=True)
    related = text(related_character, 'Related character', 80)
    relation = text(relationship, 'Relationship', required=bool(related))
    branch_id = text(branch_id, 'Story path', 200, True)
    after_beat_id = text(after_beat_id, 'Entrance anchor', 200)
    linked_beat_id = text(linked_beat_id, 'Linked beat', 200)
    clean = {'name': name, 'role': 'Main character'}
    for key in ('personality', 'goal', 'ability', 'appearance', 'background'):
        clean[key] = text(profile.get(key) or '', key)
    for key in ('gender', 'age', 'description', 'backstory', 'image_path'):
        if profile.get(key) is not None:
            clean[key] = text(str(profile[key]) if isinstance(profile[key], (int, float)) else profile[key], key)
    with WORKSPACE_LOCK:
        base = safe_episode(root, saga_id, episode_id)
        additions = additions_at(base)
        initial = read_json(base / 'init/ocs.json', [])
        rows = _rows(base)
        if branch_id != 'main' and not any(r['meta'].get('branch_id') == branch_id for r in rows):
            raise ValueError('Story path was not found. Open an existing path first.')
        path = _lineage(rows, branch_id) if rows else []
        beats = [dict(r['meta'], subepisode_id=r['id']) for r in path]
        if after_beat_id != (path[-1]['id'] if path else ''):
            raise ValueError('The story has advanced. Refresh the timeline and add the character again.')
        names = {p['name'].casefold() for p in initial + additions}
        names.update(n.casefold() for r in rows for n in r['meta'].get('characters', []))
        if name.casefold() in names:
            raise ValueError('This character name already exists in the episode. Select that character instead.')
        available = initial + available_additions(additions, beats, branch_id)
        if related and related not in {p['name'] for p in available}:
            raise ValueError('Related character is not available on this story path.')
        if linked_beat_id and linked_beat_id not in {r['id'] for r in path}:
            raise ValueError('The linked beat must belong to the current story path.')
        clean['relationship'] = relation
        clean['story_entry'] = {
            'branch_id': branch_id, 'after_beat_id': after_beat_id, 'entry_note': note,
            'related_character': related,
            'related_character_id': stable_id('c_', related) if related else '',
            'linked_beat_id': linked_beat_id,
            'linked_event_id': stable_id('e_', linked_beat_id) if linked_beat_id else '',
            'created_at': datetime.now(timezone.utc).isoformat(),
        }
        # One atomic registry update; earlier profiles, prose and memories are untouched.
        atomic_json(base / 'init/cast_additions.json', additions + [clean])
        return {'character': clean, 'character_id': stable_id('c_', name), 'saga_id': saga_id,
                'episode_id': episode_id, 'branch_id': branch_id}
