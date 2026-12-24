"""Budgeted, optional checks. Verifiers are explicit callbacks, never implicit API calls."""
from copy import deepcopy
from fractions import Fraction

from .clue_schema import digest, name, require, validate_anchor


def _rule_request(parent, eid, claim):
    # Deliberately withhold the inherited grouping, outcomes and the edited text.
    by_id = {b['id']: b['text'] for b in parent['beats']}
    facts = {digest(a): a for g in claim['requires'].values() for a in g}
    anchors = []
    for fact in facts.values():
        if 'source' in fact:
            src, cid = fact['source']
            source = next(c for c in parent['records'][src]['claims'] if c['id'] == cid)
            anchors.append({'beat': src, 'anchor': source['anchor']})
    return dict(beat=eid, text=by_id[eid], claim=claim['id'], anchor=claim['anchor'],
                facts=[facts[k] for k in sorted(facts)], evidence=anchors)


def _group_signature(groups):
    return frozenset(frozenset(map(digest, group)) for group in groups.values())


def _groups(request, response):
    require(isinstance(response, dict) and response.get('claim') == request['claim'], 'Wrong claim')
    validate_anchor(request['text'], response.get('anchor'))
    groups = response.get('groups')
    require(isinstance(groups, list) and groups, 'Expected AND groups')
    out = {}
    for i, ids in enumerate(groups, 1):
        require(isinstance(ids, list) and ids and
                all(type(j) is int and 0 <= j < len(request['facts']) for j in ids), 'Unknown fact')
        out[f'checked_{i}'] = [request['facts'][j] for j in ids]
    return out


def check_rules(parent, provisional, inherited, read_rule, count_tokens, budget):
    """Algorithm 3, lines 6–17. Eligibility and token counts freeze before selection."""
    remaining = set(provisional['affected'])
    candidates, changes, attempts = {}, {}, []
    for eid, cid in provisional['changed_rules']:
        if eid not in inherited:
            continue
        claim = next(c for c in parent['records'][eid]['claims'] if c['id'] == cid)
        request = _rule_request(parent, eid, claim)
        cost = count_tokens(deepcopy(request))
        if type(cost) is not int or cost <= 0:
            continue
        reach = {key for key in remaining if eid in provisional['closures'][key]}
        candidates[eid, cid] = (reach, cost, request, claim['requires'])
    while len(attempts) < budget and candidates:
        def priority(key):
            reach, cost, *_ = candidates[key]
            return -Fraction(len(remaining & reach), cost), key

        eid, cid = min(candidates, key=priority)
        reach, cost, request, original = candidates.pop((eid, cid))
        if not remaining & reach:
            break
        log = dict(beat=eid, claim=cid, tokens=cost, reach=sorted(remaining & reach))
        attempts.append(log)
        try:
            response = read_rule(deepcopy(request))
            groups = _groups(request, response)
        except (ValueError, TypeError, KeyError, OSError, RuntimeError) as exc:
            log.update(status='unchecked', error=type(exc).__name__)
            continue
        remaining -= reach
        log.update(status='confirmed', anchor=response['anchor'])
        if _group_signature(original) != _group_signature(groups):
            changes.setdefault(eid, {})[cid] = groups
            log.update(status='correction_proposed')
    return changes, attempts


def _option_request(key, before, after):
    side, cid = key.split(':', 1)
    evidence = []
    for version, snapshot in [('before', before), ('after', after)]:
        if side not in (version, 'shared'):
            continue
        for beat in snapshot['beats']:
            for choice in snapshot['records'][beat['id']].get('choices', []):
                if choice['id'] == cid:
                    evidence.append(dict(version=version, beat=beat['id'], text=beat['text'],
                                         anchor=choice['anchor']))
                    options = choice['options']
    return dict(key=key, options=options, evidence=evidence)


def verify_options(before, after, report, read_options, budget, infer):
    """Algorithm 4. No exclusions survive the proposal. Never replace a complete result
    with an infeasible or incomplete one. A valid quotation does not certify its reading.
    """
    tried, excluded, audit = set(), {}, []
    while len(tried) < budget and report['complete'] and report.get('sensitivity_complete'):
        choice = next((x for x in report['ranking'] if x['key'] not in tried), None)
        if not choice or choice['score'] == 0:
            break
        key = choice['key']
        tried.add(key)
        log = dict(key=key, status='unchanged')
        audit.append(log)
        request = _option_request(key, before, after)
        try:
            reply = read_options(deepcopy(request))
            evidence = reply['refuted']
            require(isinstance(evidence, list), 'Expected refuted list')
            removed = set()
            for item in evidence:
                index = item['evidence']
                require(type(index) is int and 0 <= index < len(request['evidence']), 'Bad evidence ID')
                validate_anchor(request['evidence'][index]['text'], item['anchor'])
                require(item['option'] in request['options'] and name(item['reason']), 'Invalid exclusion')
                removed.add(item['option'])
            if not removed:
                continue
            trial = {**excluded, key: sorted(removed)}
            updated = infer(trial)
            if not updated['complete'] or updated['stats']['feasible'] == report['stats']['feasible']:
                continue
            # Check Lemma 2 for previously definitive labels before accepting a restriction.
            if any(updated['labels'][e] != label for e, label in report['labels'].items()
                   if label != 'REVIEW'):
                raise ValueError('Inconsistent restriction')
            report, excluded = updated, trial
            log.update(status='restricted', evidence=evidence)
        except (ValueError, TypeError, KeyError, OSError, RuntimeError) as exc:
            log.update(status='unchecked', error=type(exc).__name__)
    return report, audit, excluded
