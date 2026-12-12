"""Deterministic graph contracts + heuristic review priority; weights are not probabilities."""
from copy import deepcopy
from itertools import combinations
import hashlib
import heapq
import json

from .model import EVENT_FIELDS, apply_patch, validate_story, validate_weights


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def _slot(fact):
    return (fact["scope"], fact["key"])


def _equal(a, b):
    return type(a) is type(b) and a == b


def materialize(story, blocked=()):
    """Chronological state replay. Same-valued independent sources are retained.

    Differing assignment supersedes the previous value from this point forward.
    Replay after removal recomputes historical support; future evidence never
    justifies an earlier state. Branches are separate immutable story snapshots.
    """
    blocked = set(blocked)
    state, events, edges = {}, {}, []
    for fact in story["initial_facts"]:
        state[_slot(fact)] = {"value": fact["value"], "sources": ["initial"]}
    for e in story["events"]:
        missing, supports = [], []
        for group_index, group in enumerate(e["requires"]):
            matching = []
            for fact in group:
                actual = state.get(_slot(fact))
                if actual is not None and _equal(actual["value"], fact["value"]):
                    matching.append({"fact": fact, "sources": list(actual["sources"])})
                    for src in actual["sources"]:
                        if src != "initial":
                            edges.append({"source": src, "target": e["id"], "type": "depends_on",
                                          "fact": fact, "group": group_index})
            if matching:
                supports.append({"group": group_index, "alternatives": matching})
            else:
                missing.append({"group": group_index, "alternatives": deepcopy(group)})
        valid = not missing and e["status"] == "active" and e["id"] not in blocked
        events[e["id"]] = {"valid": valid, "missing": missing, "supports": supports,
                           "before": _state_list(state)}
        if valid:
            for fact in e["effects"]:
                slot = _slot(fact)
                old = state.get(slot)
                if old is not None and _equal(old["value"], fact["value"]):
                    old["sources"].append(e["id"])
                else:
                    state[slot] = {"value": fact["value"], "sources": [e["id"]]}
        events[e["id"]]["after"] = _state_list(state)
    return {"events": events, "state": _state_list(state), "dependencies": edges}


def _state_list(state):
    return [{"scope": k[0], "key": k[1], "value": deepcopy(v["value"]),
             "sources": list(v["sources"])} for k, v in sorted(state.items())]


def build_graph(story, weights=None, state=None):
    w = validate_weights(weights)
    from .locations import known_name
    known_places = {p['id'] for p in story['locations'] if known_name(p['name']) and not p.get('unknown')}
    # Keep placeholder IDs in the editable snapshot for old data compatibility.
    # Suggested primary places are visible, but only confirmed ones propagate.
    confirmed = {e['id'] for e in story['events'] if e['location_id'] in known_places
                 and e.get('location_status', 'confirmed') == 'confirmed'}
    visible = confirmed | {e['id'] for e in story['events'] if e['location_id'] in known_places
                           and e.get('location_status') == 'proposed'}
    settings = {e['location_id'] for e in story['events'] if e['id'] in visible}
    prop_nodes, appearances = {}, {}
    state = state or materialize(story)
    nodes, edges = [], []
    for kind in ("characters", "locations"):
        for entity in story[kind]:
            if kind == 'locations' and entity['id'] not in settings:
                continue
            nodes.append({"id": entity["id"], "label": entity["name"],
                          "type": "character" if kind == "characters" else "location"})
    for e in story["events"]:
        nodes.append({"id": e["id"], "label": e["title"], "type": "event", "order": e["order"],
                      "attributes": e.get("attributes", {}),
                      "location_status": e.get("location_status", "confirmed" if e['id'] in confirmed else "unknown"),
                      "important": e["important"], "locked": e["locked"], "status": e["status"]})
        for p in e["participants"]:
            edges.append({"source": p, "target": e["id"], "type": "participates", "weight": 0})
        appearances[e['id']] = set()
        for prop in e.get('attributes', {}).get('props', []) if e['status'] == 'active' else []:
            pid = prop['id']
            prop_nodes.setdefault(pid, {'id': pid, 'label': prop['name'], 'type': 'prop'})
            appearances[e['id']].add(pid)
            edges.append({'source': pid, 'target': e['id'], 'type': 'appears_in',
                          'weight': 0, 'detail': prop['detail'], 'evidence': prop['evidence']})
        if e["id"] in visible:
            edges.append({"source": e["location_id"], "target": e["id"], "type": "located_at", "weight": 0,
                          "confirmation": "confirmed" if e["id"] in confirmed else "proposed"})
        for ref in e["references"]:
            edges.append({"source": ref["event_id"], "target": e["id"], "type": "references",
                          "weight": w["references"], "kind": ref["kind"], "fields": ref["fields"],
                          "required": ref["required"]})
    nodes.extend(prop_nodes.values())
    for dep in state["dependencies"]:
        edges.append({**dep, "weight": w["depends_on"]})
    for a, b in combinations(story["events"], 2):
        shared = sorted(set(a["participants"]) & set(b["participants"]))
        if shared:
            edges.append({"source": a["id"], "target": b["id"], "type": "shared_character",
                          "weight": w["shared_character"], "entities": shared})
        items = sorted(appearances[a['id']] & appearances[b['id']])
        if items:
            edges.append({'source': a['id'], 'target': b['id'], 'type': 'shared_prop',
                          'weight': w['shared_prop'], 'entities': items,
                          'names': [prop_nodes[i]['label'] for i in items]})
        if a["location_id"] == b["location_id"] and a['id'] in confirmed and b['id'] in confirmed:
            edges.append({"source": a["id"], "target": b["id"], "type": "shared_location",
                          "weight": w["shared_location"], "entities": [a["location_id"]]})
    for i, edge in enumerate(edges):
        edge["id"] = f"edge_{i}"
    return {"nodes": nodes, "edges": edges,
            "key_events": [{"id": e["id"], "title": e["title"], "reason": e["importance_reason"],
                            "reference_count": sum(r["event_id"] == e["id"] for v in story["events"] for r in v["references"])}
                           for e in story["events"] if e["important"]]}


def baseline_scope(story, target_id):
    """Exact v1 character-overlap gate, NOT the v1 LLM's final classification."""
    target = next(e for e in story["events"] if e["id"] == target_id)
    return [{"event_id": e["id"], "decision": "target" if e["id"] == target_id else
             ("candidate" if e["order"] > target["order"] and
              set(e["participants"]) & set(target["participants"]) else "preserve")}
            for e in story["events"]]


def analyze(story, target_id, patch, weights=None, mode="bidirectional"):
    old = validate_story(story)
    new = apply_patch(old, target_id, patch)
    w = validate_weights(weights)
    if mode not in ("forward", "bidirectional"):
        raise ValueError("Mode must be forward or bidirectional")
    before = materialize(old)
    by_id = {e["id"]: e for e in old["events"]}
    new_by_id = {e["id"]: e for e in new["events"]}
    fields = {k for k in EVENT_FIELDS if old_value(by_id[target_id], k) != old_value(new_by_id[target_id], k)}
    changes = {target_id: fields}
    reasons = {target_id: [{"type": "direct_edit", "changed_fields": sorted(fields)}]}
    hard, blocked = set(), set()
    # Worklist fixed point for required event-reference edges and invalid state outputs.
    # A source is not blocked merely because it has been edited: its replacement is authoritative.
    for _ in range(len(old["events"]) + 1):
        grew = False
        after = materialize(new, blocked)
        for e in new["events"]:
            eid = e["id"]
            if eid == target_id or e["status"] != "active":
                continue
            if before["events"][eid]["valid"] and not after["events"][eid]["valid"] and eid not in hard:
                hard.add(eid)
                blocked.add(eid)
                changes[eid] = {"effects", "status"}
                reasons.setdefault(eid, []).append({"type": "lost_support", "missing": after["events"][eid]["missing"]})
                grew = True
            for ref in e["references"]:
                src = ref["event_id"]
                relevant = src in changes and ("*" in ref["fields"] or set(ref["fields"]) & changes[src])
                if relevant and ref["required"] and eid not in hard:
                    hard.add(eid)
                    blocked.add(eid)
                    changes[eid] = {"effects", "status", "text", "summary"}
                    reasons.setdefault(eid, []).append({"type": "changed_reference", "source": src,
                                                        "fields": ref["fields"], "kind": ref["kind"]})
                    grew = True
        if not grew:
            break
    after = materialize(new, blocked)
    graph_before = build_graph(old, w, before)
    graph_after = build_graph(new, w, after)
    # Union retains removed edges for impact discovery. Only actual delta slots traverse
    # a direct state edge. Co-location never becomes a hard dependency.
    merged = {}
    for edge in graph_before["edges"] + graph_after["edges"]:
        if edge["type"] in w:
            merged[digest({k:v for k,v in edge.items() if k != "id"})] = edge
    adjacency = {}
    order = {e["id"]: e["order"] for e in old["events"]}
    target_order = order[target_id]
    changed_slots = {_slot(f) for f in by_id[target_id]["effects"] + new_by_id[target_id]["effects"]
                     if any(k in fields for k in ("effects", "status", "requires"))}
    for edge in merged.values():
        src, dst = edge["source"], edge["target"]
        if src == target_id and edge["type"] == "depends_on" and _slot(edge["fact"]) not in changed_slots:
            continue
        if src == target_id and edge["type"] == "references" and not(
                "*" in edge["fields"] or fields.intersection(edge["fields"])):
            continue
        adjacency.setdefault(src, []).append((dst, edge))
        if edge["type"].startswith("shared_") or mode == "bidirectional":
            adjacency.setdefault(dst, []).append((src, {**edge, "reverse": True}))
    scores = {target_id: 1.0} if fields else {}
    paths = {target_id: []}
    pending = [(-1.0, target_id)] if fields else []
    while pending:
        negative_score, src = heapq.heappop(pending)
        if -negative_score < scores.get(src, 0) - 1e-9:
            continue
        for dst, edge in adjacency.get(src, []):
            if mode == "forward" and order[dst] < target_order:
                continue
            score = scores[src] * edge["weight"] * w["decay"]
            if score > scores.get(dst, 0) + 1e-9:
                scores[dst] = score
                paths[dst] = paths[src] + [{"from": src, "to": dst, "type": edge["type"],
                                           **({"names":edge["names"]} if "names" in edge else {}),
                                           "weight": edge["weight"], "reverse": edge.get("reverse", False)}]
                heapq.heappush(pending, (-score, dst))
    impacts = []
    conflicts = []
    baseline = {r["event_id"]: r["decision"] for r in baseline_scope(old, target_id)}
    for e in old["events"]:
        eid = e["id"]
        is_target = eid == target_id
        mandatory = eid in hard
        priority = scores.get(eid, 0.0)
        decision = "target" if is_target else ("rewrite" if mandatory else
                   "review" if priority >= w["review_threshold"] and priority > 0 else "preserve")
        if mandatory and (e["locked"] or (mode == "forward" and e["order"] < target_order)):
            conflicts.append({"event_id": eid, "reason": "locked" if e["locked"] else "outside_forward_scope"})
        # Explicitly retain alternative proof diagnostics even when a dependency path changed.
        remaining = after["events"][eid]["supports"]
        impacts.append({"event_id": eid, "title": e["title"], "decision": decision,
                        "score": round(priority, 6), "mandatory": mandatory,
                        "direction": "target" if is_target else "earlier" if e["order"] < target_order else "later",
                        "reasons": reasons.get(eid, []), "path": paths.get(eid, []),
                        "remaining_support": remaining, "baseline": baseline[eid]})
    upstream = []
    for eid in hard:
        for missing in after["events"][eid]["missing"]:
            options = []
            for alternative in missing["alternatives"]:
                sources = [e["id"] for e in old["events"] if e["order"] < order[eid] and
                           any(f == alternative for f in e["effects"])]
                options.append({"fact": alternative, "existing_source_events": sources,
                                "latest_insertion_order_exclusive": order[eid]})
            upstream.append({"event_id": eid, "group": missing["group"], "options": options,
                             "note": "Repair candidates only; no past event is invented or changed automatically."})
    existing_issues = [e["id"] for e in old["events"] if e["status"] == "active" and
                       not before["events"][e["id"]]["valid"]]
    target_issue = after["events"][target_id]["missing"] if new_by_id[target_id]["status"] == "active" else []
    return {"target_id": target_id, "changed_fields": sorted(fields), "weights": w, "mode": mode,
            "location_warnings": [{'event_id': e['id'], 'status': e['location_status']}
                                  for e in old['events'] if e['status'] == 'active' and e['location_status'] != 'confirmed'],
            "impacts": impacts, "conflicts": conflicts, "upstream_repairs": upstream,
            "existing_issues": existing_issues, "target_missing": target_issue,
            "before_state": before["state"], "after_state": after["state"],
            "graph_before": graph_before, "graph_after": graph_after,
            "proposed_story": new, "base_hash": digest(old),
            "method": "v2 structured dependency analysis; scores are heuristic priorities"}


def old_value(event, key):
    return event.get(key)


def validate_transition(before, after, resolved_ids=()):
    """Reject unresolved contracts/references after a proposed multi-event rewrite."""
    before, after = validate_story(before), validate_story(after)
    old = {e["id"]:e for e in before["events"]}
    new = {e["id"]:e for e in after["events"]}
    issues = []
    resolved = set(resolved_ids)
    state = materialize(after)
    for e in after["events"]:
        if e["status"] == "active" and state["events"][e["id"]]["missing"]:
            issues.append({"event_id": e["id"], "reason": "missing_preconditions"})
        if e["id"] in old and old[e["id"]]["locked"] and e != old[e["id"]]:
            issues.append({"event_id": e["id"], "reason": "locked_event_modified"})
        for ref in e["references"]:
            src = ref["event_id"]
            if e["status"] != "active" or not ref["required"] or src not in old or e["id"] in resolved:
                continue
            fields = EVENT_FIELDS if "*" in ref["fields"] else ref["fields"]
            if any(old[src].get(f) != new[src].get(f) for f in fields):
                issues.append({"event_id": e["id"], "reason": "unresolved_changed_reference", "source": src})
    return issues
