"""Cluemend Algorithm 1. Refresh evidence on a private copy in manuscript order.

The extractor receives only its own {id, text} and a synchronous lookup function.
    {"kind":"text", "id":"e8"}  -> {"id":"e8", "text":"..."}
    {"kind":"text"}              -> all {id, text} passages
    {"kind":"record", "entity":"Mira", "relation":"found", "fields":["object"]}
    -> [{"beat":"e8", "id":"find", "fields":{"object":"note"}}]

Record queries read earlier claims only (or specify table="choices"). Optional
beat and id filters select a passage and a local item, respectively. Dotted
field paths are projected literally; "object" also reads "fields.object".
Missing fields are absent from the projection, distinct from an explicit null.
No match returns []. Audit metadata is never part of a record query.
"""
from copy import deepcopy

from .clue_schema import digest, validate_record, validate_snapshot

SCHEMA = 'v3.1'


class RefreshError(ValueError):
    """No usable proposal was produced. The accepted snapshot is unchanged."""


def _name(value):
    return isinstance(value, str) and bool(value.strip())


def _project(item, fields):
    result = {}
    for path in fields:
        value = item
        parts = path.split('.')
        if parts[0] not in item:
            value = item.get('fields', {})
        for part in parts:
            if not isinstance(value, dict) or part not in value:
                break
            value = value[part]
        else:
            result[path] = value
    return result


def _answer(query, texts, prefix):
    if not isinstance(query, dict):
        raise RefreshError('Expected a context query object')
    if query.get('kind') == 'text':
        if set(query) == {'kind'}:
            return list(texts.values())
        if set(query) != {'kind', 'id'} or not _name(query['id']) or query['id'] not in texts:
            raise RefreshError('Unresolved text lookup')
        return texts[query['id']]

    if query.get('kind') != 'record' or set(query) - {
        'kind', 'table', 'entity', 'relation', 'beat', 'id', 'fields'
    }:
        raise RefreshError('Unknown record query')
    table = query.get('table', 'claims')
    fields = query.get('fields')
    if (table not in ('claims', 'choices') or not isinstance(fields, list) or not fields
            or any(not _name(f) or not all(f.split('.')) for f in fields)
            or len(set(fields)) != len(fields)):
        raise RefreshError('Expected a record table and unique field paths')
    if any(not _name(query[k]) for k in ('beat', 'id', 'entity', 'relation') if k in query):
        raise RefreshError('Expected non-empty record filters')
    if table == 'choices' and ('entity' in query or 'relation' in query):
        raise RefreshError('Entity and relation filters only apply to claims')
    if 'beat' in query and query['beat'] not in prefix:
        raise RefreshError('Only earlier records are available for lookup')

    matches = []
    for bid, record in prefix.items():
        if 'beat' in query and query['beat'] != bid:
            continue
        for item in sorted(record.get(table, []), key=lambda row: row['id']):
            if all(query[k] == item.get(k) for k in ('id', 'entity', 'relation') if k in query):
                matches.append({'beat': bid, 'id': item['id'], 'fields': _project(item, fields)})
    return matches


def _signature(story_id, bid, record):
    # A content fingerprint bound to its owner, not an authentication mechanism.
    return digest([story_id, bid, {k: v for k, v in record.items() if k != 'signature'}])


def _invalidated(story_id, beat, record, texts, prefix, policy):
    if record is None:
        return 'missing'
    try:
        if record['schema'] != SCHEMA or record['policy'] != policy:
            return 'interface'
        if record['text_hash'] != digest(beat['text']):
            return 'text'
        if (not _name(record['model']) or not _name(record['extraction_version'])
                or not isinstance(record['lookups'], list)
                or record['signature'] != _signature(story_id, beat['id'], record)):
            return 'invalid'
        validate_record(beat, record)
        for entry in record['lookups']:
            # Python equality would conflate true and 1, unlike typed facts.
            if digest(_answer(entry['query'], texts, prefix)) != digest(entry['answer']):
                return 'context'
    except (KeyError, TypeError, ValueError):
        return 'invalid'
    return None


def _extract(beat, extractor, texts, prefix, model, policy):
    log = []
    active = True

    def lookup(query):
        if not active:
            raise RefreshError('This extraction has finished')
        answer = _answer(query, texts, prefix)
        log.append(deepcopy({'query': query, 'answer': answer}))
        return deepcopy(answer)

    try:
        raw = extractor(deepcopy(beat), lookup)
    except Exception as exc:
        raise RefreshError(f"Extraction failed at {beat['id']}") from exc
    finally:
        active = False
    if not isinstance(raw, dict) or 'claims' not in raw:
        raise RefreshError(f"Expected a record with claims at {beat['id']}")
    for field in ('id', 'beat_id'):
        if field in raw and raw[field] != beat['id']:
            raise RefreshError('Extractor returned evidence for a different beat')
    # The host owns lookup history and provenance, even when the adapter
    # returns a previously saved record or reuses its response object.
    record = {k: deepcopy(raw[k]) for k in ('claims', 'choices', 'constraints') if k in raw}
    record.setdefault('choices', [])
    record.update(lookups=log, model=model, policy=policy, schema=SCHEMA,
                  text_hash=digest(beat['text']))
    validate_record(beat, record)
    try:
        digest(record)
    except (TypeError, ValueError) as exc:
        raise RefreshError(f"Invalid JSON evidence at {beat['id']}") from exc
    return record


def refresh(parent, edit, extractor, *, model, policy='v1', force=False, corrections=None):
    """Return (proposed snapshot, stats) or fail without modifying the parent.

    During handoff pass corrections={beat_id: {claim_id: new_requires}} on
    the accepted text. Corrections are staged against the old inputs. A record
    needing re-extraction discards its staged changes. Reapply the edit in a
    subsequent refresh. A model switch alone does not invalidate evidence.
    """
    if not _name(model) or not _name(policy):
        raise RefreshError('A model and context policy are required')
    if not isinstance(parent, dict) or not _name(parent.get('story_id')) or not _name(parent.get('version')):
        raise RefreshError('A story and parent version are required')
    if not isinstance(parent.get('beats'), list) or not isinstance(parent.get('records'), dict):
        raise RefreshError('Expected ordered beats and a record table')
    proposal = deepcopy(parent)
    texts = {}
    for beat in proposal['beats']:
        if (not isinstance(beat, dict) or not _name(beat.get('id')) or beat['id'] in texts
                or not _name(beat.get('text'))):
            raise RefreshError('Invalid beat or duplicate beat ID')
        texts[beat['id']] = {'id': beat['id'], 'text': beat['text']}
    if edit is not None:
        if (not isinstance(edit, dict) or set(edit) != {'id', 'text'} or not _name(edit['id'])
                or edit['id'] not in texts or not _name(edit['text'])):
            raise RefreshError('An edit must replace the text of one existing beat')
        texts[edit['id']]['text'] = edit['text']
        for beat in proposal['beats']:
            if beat['id'] == edit['id']:
                beat['text'] = edit['text']

    saved = proposal['records']
    if set(saved) - texts.keys():
        raise RefreshError('Record outside manuscript')
    if corrections is None:
        corrections = {}
    if (not isinstance(corrections, dict) or set(corrections) - saved.keys()
            or any(not isinstance(c, dict) or not c for c in corrections.values())):
        raise RefreshError('Expected corrections keyed by existing beat and claim IDs')
    if edit is not None and corrections:
        raise RefreshError('Correct the parent first, then reapply the edit')

    stats = dict(extracted=[], reused=[], corrected=[], discarded_corrections=[], reasons={})
    prefix = {}
    interface_change = (parent.get('schema', SCHEMA) != SCHEMA or
                        parent.get('policy', policy) != policy)
    for bid, beat in texts.items():
        old = saved.get(bid)
        if force:
            reason = 'forced'
        elif interface_change:
            reason = 'interface'
        else:
            reason = _invalidated(parent['story_id'], beat, old, texts, prefix, policy)
        if reason:
            if bid in corrections:
                stats['discarded_corrections'].append(bid)
            prefix[bid] = _extract(beat, extractor, texts, prefix, model, policy)
            stats['extracted'].append(bid)
        elif bid in corrections:
            claims = {c['id']: c for c in old['claims']}
            for cid, requires in corrections[bid].items():
                if cid not in claims or not isinstance(requires, dict):
                    raise RefreshError('Correction targets an unknown claim or malformed group')
                claims[cid]['requires'] = deepcopy(requires)
            validate_record(beat, old)
            old['correction_model'] = model
            prefix[bid] = old
            stats['corrected'].append(bid)
            reason = 'corrected'
        else:
            prefix[bid] = old
            stats['reused'].append(bid)
        stats['reasons'][bid] = reason or 'unchanged'

    proposal.update(records=prefix, schema=SCHEMA, policy=policy)
    if stats['extracted'] or stats['corrected'] or interface_change:
        # Hash the result before stamping new records to avoid a circular key.
        proposal['parent_version'] = parent['version']
        version = proposal['version'] = digest(proposal)
        for key, stamp in (('extracted', 'extraction_version'), ('corrected', 'correction_version')):
            for bid in stats[key]:
                record = prefix[bid]
                record[stamp] = version
                record['signature'] = _signature(parent['story_id'], bid, record)
    validate_snapshot(proposal)
    return proposal, stats
