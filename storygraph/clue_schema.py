"""JSON boundary for Cluemend. No model, graph workspace, or storage dependencies."""
import hashlib
import json


def digest(value):
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(data.encode('utf8')).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def name(s):
    return isinstance(s, str) and bool(s.strip())


def objects(items, label):
    require(isinstance(items, list) and all(isinstance(x, dict) for x in items),
            f'{label} must be a list of objects')
    return items


def unique(items, label):
    result = {}
    for x in objects(items, label):
        key = x.get('id')
        require(name(key) and key not in result, f'Duplicate or missing {label} ID')
        result[key] = x
    return result


def validate_anchor(text, a):
    require(isinstance(a, dict), 'Missing evidence anchor')
    start, end = a.get('start'), a.get('end')
    require(type(start) is int and type(end) is int and 0 <= start < end <= len(text)
            and name(a.get('quote')) and text[start:end] == a['quote'], 'Invalid evidence span')


def _fact(f, kind='fact'):
    require(isinstance(f, dict) and name(f.get('scope')) and name(f.get('key')), 'Invalid fact slot')
    if kind != 'withdraw':
        require('value' in f and type(f['value']) in (str, int, bool, type(None)), 'Invalid fact value')
    if kind == 'withdraw' or 'source' in f:
        ref = f.get('source')
        require(kind in ('alternative', 'withdraw') and isinstance(ref, list)
                and len(ref) == 2 and all(map(name, ref)), 'Invalid source selector')
    allowed = {'fact': {'value'}, 'alternative': {'value', 'source'}, 'withdraw': {'source'}}
    require(not set(f) - {'scope', 'key'} - allowed[kind], 'Unexpected fact fields')
    return f['scope'], f['key']


def _unique_writes(items):
    seen = set()
    for f in objects(items, 'facts'):
        slot = _fact(f)
        require(slot not in seen, f'Duplicate assignment for {slot}')
        seen.add(slot)


def _condition(row):
    require(isinstance(row, dict) and all(name(k) and name(v) for k, v in row.items()),
            'Invalid choice assignment')


def validate_record(beat, record):
    """Local shape and text only. Forward references are checked at snapshot completion."""
    require(isinstance(beat, dict) and name(beat.get('id')) and name(beat.get('text')), 'Invalid beat')
    require(isinstance(record, dict), 'Expected evidence record')
    claims = unique(record.get('claims'), 'claim')
    for c in claims.values():
        validate_anchor(beat['text'], c.get('anchor'))
        _condition(c.get('when', {}))
        for k in ('entity', 'relation'):
            require(isinstance(c.get(k, ''), str), 'Invalid entity or relation')
        require(isinstance(c.get('fields', {}), dict), 'Invalid lookup fields')
        groups = c.get('requires', {})
        require(isinstance(groups, dict), 'Expected named AND groups')
        for key, group in groups.items():
            require(name(key) and objects(group, 'alternatives'), 'Missing group ID or empty OR')
            for alt in group:
                _fact(alt, 'alternative')
        _unique_writes(c.get('effects', []))
        for item in objects(c.get('withdraw', []), 'withdrawals'):
            _fact(item, 'withdraw')
    clocks = 0
    for choice in unique(record.get('choices', []), 'choice').values():
        validate_anchor(beat['text'], choice.get('anchor'))
        options = choice.get('options')
        _condition(options)
        require(bool(options), 'Empty choice domain')
        bindings = choice.get('bindings', [])
        require(isinstance(bindings, list) and all(map(name, bindings)), 'Invalid source bindings')
        times = choice.get('times', {})
        require(isinstance(times, dict) and times.keys() <= options.keys()
                and all(t is None or type(t) is int for t in times.values()), 'Invalid story time')
        clocks += bool(times)
    require(clocks <= 1, 'Multiple independent story clocks on one beat')
    for row in objects(record.get('constraints', []), 'forbidden rows'):
        _condition(row)


def validate_snapshot(snapshot):
    require(isinstance(snapshot, dict) and name(snapshot.get('story_id'))
            and name(snapshot.get('version')), 'Missing snapshot identity')
    beats = unique(snapshot.get('beats'), 'beat')
    records = snapshot.get('records')
    require(beats and isinstance(records, dict) and records.keys() == beats.keys(),
            'Snapshot needs exactly one record per beat')
    _unique_writes(snapshot.get('initial', []))
    domains, claims = {}, set()
    conditions = list(objects(snapshot.get('constraints', []), 'forbidden rows'))
    sources = []
    for eid, record in records.items():
        validate_record(beats[eid], record)
        for x in record.get('choices', []):
            domain = x['options'], x.get('bindings', [])
            require(domains.setdefault(x['id'], domain) == domain, 'Inconsistent shared choice')
        conditions.extend(record.get('constraints', []))
        for c in record['claims']:
            claims.add((eid, c['id']))
            conditions.append(c.get('when', {}))
            sources.extend(tuple(a['source']) for g in c.get('requires', {}).values()
                           for a in g if 'source' in a)
            sources.extend(tuple(w['source']) for w in c.get('withdraw', []))
    for row in conditions:
        _condition(row)
        require(all(k in domains and v in domains[k][0] for k, v in row.items()),
                'Unknown choice or option')
    require(all(ref in claims for ref in sources), 'Unresolved claim source')
