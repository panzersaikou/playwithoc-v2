"""Cluemend §§3, 4.2–4.3. One concrete evaluator for both paired backends."""
from collections import defaultdict
from copy import deepcopy

from .clue_schema import digest, require, validate_snapshot
from .clue_worlds import Worlds, WorldLimit


def _slot(item):
    return item['scope'], item['key']


def _holds(state, alt):
    current = state.get(_slot(alt))
    if current is None:
        return False
    value, sources = current
    # In JSON, 1, true and "1" are different values. Null is not absence.
    return (type(value) is type(alt['value']) and value == alt['value']
            and ('source' not in alt or tuple(alt['source']) in sources))


def _timeline(snapshot, reading):
    events = []
    for position, beat in enumerate(snapshot['beats'], 1):
        eid = beat['id']
        time = position
        for choice in snapshot['records'][eid].get('choices', []):
            selected = choice.get('times', {}).get(reading[choice['id']])
            if selected is not None:
                time = selected
        events.append((time, position, eid))
    return sorted(events)


def _supported(groups):
    return all(any(bits) for bits in groups.values())


def _replay(snapshot, reading):
    """Return active claim -> group -> truth bits in the order of alternatives.

    Test an entire beat before updating any state. Source None denotes a fact
    from the setup, which cannot be withdrawn via a named claim selector.
    """
    state = {_slot(f): (f['value'], {None}) for f in snapshot.get('initial', [])}
    evidence = {}
    for _, _, eid in _timeline(snapshot, reading):
        active = evidence[eid] = {}
        apply = []
        for c in snapshot['records'][eid]['claims']:
            if not all(reading[k] == v for k, v in c.get('when', {}).items()):
                continue
            groups = {g: [_holds(state, a) for a in alts]
                      for g, alts in c.get('requires', {}).items()}
            active[c['id']] = groups
            if _supported(groups):
                apply.append(c)
        for c in apply:
            for withdrawal in c.get('withdraw', []):
                slot = _slot(withdrawal)
                if slot in state:
                    sources = state[slot][1]
                    sources.discard(tuple(withdrawal['source']))
                    if not sources:
                        del state[slot]
        for c in apply:
            for effect in c.get('effects', []):
                slot = _slot(effect)
                if not _holds(state, effect):
                    state[slot] = (effect['value'], set())
                state[slot][1].add((eid, c['id']))
    return evidence


def _dependencies(before, after, ids):
    """Union of both snapshots, including potential writers in flashbacks."""
    writes, reads = defaultdict(set), defaultdict(set)
    incoming = {eid: set() for eid in ids}
    for snapshot in (before, after):
        for eid, r in snapshot['records'].items():
            for claim in r['claims']:
                for effect in claim.get('effects', []):
                    writes[_slot(effect)].add(eid)
                for withdrawal in claim.get('withdraw', []):
                    writes[_slot(withdrawal)].add(eid)
                    incoming[eid].add(withdrawal['source'][0])
                for group in claim.get('requires', {}).values():
                    for alt in group:
                        reads[eid].add(_slot(alt))
                        if 'source' in alt:
                            incoming[eid].add(alt['source'][0])
    for eid, slots in reads.items():
        for slot in slots:
            incoming[eid].update(writes[slot])
    closures = {}
    for eid in ids:
        todo, seen = [eid], set()
        while todo:
            item = todo.pop()
            if item not in seen:
                seen.add(item)
                todo.extend(incoming[item] - seen)
        closures[eid] = [k for k in ids if k in seen]
    return closures


def _choice_ids(record):
    used = {choice['id'] for choice in record.get('choices', [])}
    for claim in record['claims']:
        used.update(claim.get('when', {}))
    return used


def _roles(record):
    # The stable ID names a role on a specific clause. Resolved sources
    # and activation conditions may legitimately change under the same role.
    return {c['id']: (c['anchor']['start'], c['anchor']['end'], c['anchor']['quote'],
                      set(c.get('requires', {}))) for c in record['claims']}


def _pair(before, after, target):
    validate_snapshot(before)
    validate_snapshot(after)
    require(before['story_id'] == after['story_id'], 'Cannot compare different stories')
    old = {b['id']: b['text'] for b in before['beats']}
    new = {b['id']: b['text'] for b in after['beats']}
    require(list(old) == list(new), 'Expected identical beat IDs and order')
    require(target is None or target in old, 'Unknown target')
    require(all(old[i] == new[i] for i in old if i != target), 'Non-target text changed')
    require(digest(sorted(before.get('initial', []), key=_slot)) ==
            digest(sorted(after.get('initial', []), key=_slot)), 'Initial facts changed')
    return list(old)


def _alternatives(claim, active):
    # Reordering alternatives does not constitute a changed rule.
    return {(group, digest(alt)): bit for group, alts in claim.get('requires', {}).items()
            for alt, bit in zip(alts, active[group], strict=True)}


def _compare(left, right, old_claims, new_claims):
    """A lost group counts even if another group was already unsupported."""
    losses, changed = {}, set()
    for cid in sorted(left.keys() & right.keys()):
        old, new = left[cid], right[cid]
        lost = sorted(g for g in old if any(old[g]) and not any(new[g]))
        if lost or (_supported(old) and not _supported(new)):
            losses[cid] = lost
        a = _alternatives(old_claims[cid], old)
        b = _alternatives(new_claims[cid], new)
        if a.keys() == b.keys() and a != b:
            changed.add(cid)
    return losses, changed


def _cache_prefix(snapshot, worlds):
    """Fingerprint the semantic inputs, including remotely declared options."""
    domains = {x['id']: (x['options'], x.get('bindings', []))
               for r in snapshot['records'].values() for x in r.get('choices', [])}
    versions = {}
    for position, beat in enumerate(snapshot['beats'], 1):
        eid = beat['id']
        r = snapshot['records'][eid]
        used = {k: domains[k] for k in _choice_ids(r)}
        versions[eid] = digest([position, beat, r['claims'], r.get('choices', []), used])
    return (digest(['clue-support-v1', snapshot['story_id'], snapshot.get('initial', [])]),
            versions, worlds.after)


def _cache_key(prefix, closure, eid, choices):
    base, versions, mapping = prefix
    stamp = digest([base, eid, [(k, versions[k]) for k in closure]])
    keys = [(k, mapping[k]) for k in sorted(choices)]
    return lambda witness: digest([stamp, [(k, witness[var]) for k, var in keys]])


def _incomplete(report, eid, reason):
    report['labels'][eid] = 'REVIEW'
    report['incomplete'].append(eid)
    report['details'][eid] = {'complete': False, 'reason': reason}


def _summarize(eid, rows, retrieve, before, after, changed_rules, outcomes):
    claims = [{c['id']: c for c in s['records'][eid]['claims']} for s in (before, after)]
    losses = unsupported = total = 0
    all_problems_preexisting = True
    examples = {}
    for row in rows:
        left, right = retrieve(row['witness'])
        lost, changed = _compare(left, right, *claims)
        changed_rules.update((eid, c) for c in changed)
        old = {k: _supported(g) for k, g in left.items()}
        new = {k: _supported(g) for k, g in right.items()}
        ok = all(new.values())
        all_problems_preexisting &= all(ok_now or old.get(k) is False for k, ok_now in new.items())
        total += row['count']
        losses += bool(lost) * row['count']
        unsupported += (not ok) * row['count']
        if outcomes is not None:
            outcomes.append(dict(row=row['row'], guard=row['guard'], loss=bool(lost),
                                 supported=ok, before=old, after=new))
        # Keep a witness per distinct explanation, not a list of all worlds.
        case = 'loss' if lost else ('supported' if ok else 'unsupported')
        if case not in examples:
            examples[case] = dict(witness=row['witness'], lost_groups=lost,
                                  before=deepcopy(left), after=deepcopy(right))
    if losses == total:
        label = 'REPAIR'
    elif not unsupported and not losses:
        label = 'PRESERVE'
    else:
        label = 'REVIEW'
    return label, dict(complete=True, rows=len(rows), loss_pairs=losses,
                       unsupported_pairs=unsupported, necessary=losses == total,
                       possible=bool(losses),
                       old_only=not losses and bool(unsupported) and all_problems_preexisting,
                       examples=examples)


def scope(before, after, target, *, strategy='auto', max_worlds=128, max_nodes=200000,
          excluded=None, support_cache=None, sensitivity=False):
    """Compare one accepted/proposed manuscript pair without modifying either.

    A caller can pass a trusted, initially empty dict as support_cache. Values
    are revised-side replay evidence (active claims and alternative truth bits)
    keyed by a digest of story, setup, closure and local choice assignment.
    Fork this dict before proposals and discard the fork on rejection. Never
    reuse a decision label or feasible space. 'incomplete' identifies abstentions
    represented as REVIEW for display only. Only completed rows feed handoff.
    """
    ids = _pair(before, after, target)
    queries = [k for k in ids if k != target]
    closures = _dependencies(before, after, ids)
    stats = dict(strategy=strategy, backend=None, candidates=None, feasible=None,
                 replays=0, nodes=0, max_projection=0, cache_hits=0)
    report = dict(complete=False, labels={}, incomplete=[], details={}, stats=stats, closures=closures,
                  affected=[], changed_rules=[], variables={})
    if sensitivity:
        report.update(outcomes={}, ranking=[], sensitivity_complete=False)
    try:
        w = Worlds(before, after, backend=strategy, max_worlds=max_worlds,
                   max_nodes=max_nodes, excluded=excluded)
    except WorldLimit as exc:
        stats.update(exc.stats)
        for eid in queries:
            _incomplete(report, eid, str(exc))
        stats['error'] = str(exc)
        return report
    stats.update(backend=w.backend, candidates=w.candidates, feasible=w.feasible, nodes=w.nodes)
    report['variables'] = dict(before=w.before, after=w.after)
    if not w.feasible:
        stats['error'] = 'No feasible paired reading'
        for eid in queries:
            _incomplete(report, eid, stats['error'])
        return report

    delta, unaligned, keys, local = set(), set(), {}, {}
    for eid in ids:
        a, b = before['records'][eid], after['records'][eid]
        old_ids, local[eid] = _choice_ids(a), _choice_ids(b)
        keys[eid] = {w.before[k] for k in old_ids} | {w.after[k] for k in local[eid]}
        if eid == target or digest(a) != digest(b) or any(
                w.before.get(k) != w.after.get(k) for k in old_ids | local[eid]):
            delta.add(eid)
        if eid != target and _roles(a) != _roles(b):
            unaligned.add(eid)
    report['affected'] = [k for k in queries if delta.intersection(closures[k])]
    prefix = _cache_prefix(after, w) if support_cache is not None else None
    staged, replay, changed_rules = {}, {}, set()

    for eid in queries:
        closure = closures[eid]
        if unaligned.intersection(closure):
            _incomplete(report, eid, 'Unaligned claim or group in support closure')
            continue
        relevant = set().union(*(keys[k] for k in closure))
        try:
            rows = w.project(relevant)
        except WorldLimit as exc:
            _incomplete(report, eid, str(exc))
            report['details'][eid]['limits'] = exc.stats
            continue
        stats['max_projection'] = max(stats['max_projection'], len(rows))
        if prefix is not None:
            used = set().union(*(local[k] for k in closure))
            cache_key = _cache_key(prefix, closure, eid, used)

        def retrieve(witness):
            if prefix is not None:
                key = cache_key(witness)
                if eid not in report['affected'] and key in support_cache:
                    stats['cache_hits'] += 1
                    return support_cache[key], support_cache[key]
            assignment = tuple(sorted(witness.items()))
            if assignment not in replay:
                left, right = w.split(witness)
                replay[assignment] = (_replay(before, left), _replay(after, right))
            a, b = replay[assignment]
            if prefix is not None:
                staged[key] = b[eid]
            return a[eid], b[eid]

        outcomes = report['outcomes'].setdefault(eid, []) if sensitivity else None
        label, info = _summarize(eid, rows, retrieve, before, after, changed_rules, outcomes)
        info['relevant'] = sorted(relevant)
        report['labels'][eid], report['details'][eid] = label, info
    if support_cache is not None:
        support_cache.update(staged)
    report['changed_rules'] = [list(pair) for pair in sorted(changed_rules)]
    if sensitivity and not report['incomplete']:
        try:
            report['ranking'] = w.rank(report['outcomes'])
            report['sensitivity_complete'] = True
        except WorldLimit as exc:
            stats['sensitivity_error'] = str(exc)
    report['complete'] = not report['incomplete']
    stats.update(nodes=w.nodes, replays=len(replay), projections=w.stats['projections'])
    return report
