"""Explicit event contracts. A missing belief is unknown, never automatically false."""
from copy import deepcopy
import math
import re


DEFAULT_WEIGHTS = {
    "depends_on": 0.95,
    "references": 0.85,
    "shared_character": 0.20,
    "shared_location": 0.10,
    "shared_prop": 0.45,
    "review_threshold": 0.35,
    "decay": 0.85,
}
EVENT_FIELDS = {"title", "text", "summary", "participants", "location_id", "location_status", "important",
                "importance_reason", "status", "requires", "effects", "references"}
REFERENCE_FIELDS = {"title", "text", "summary", "participants", "location_id", "location_status", "status",
                    "requires", "effects", "important", "importance_reason", "*"}
ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


class ValidationError(ValueError):
    pass


def require(test, message):
    if not test:
        raise ValidationError(message)


def _id(value, label):
    require(isinstance(value, str) and ID.fullmatch(value), f"Invalid {label}: {value!r}")


def _fact(fact, characters):
    require(isinstance(fact, dict), "Fact must be an object")
    require(set(fact) == {"scope", "key", "value"}, "Fact requires exactly scope, key, value")
    require(fact["scope"] == "world" or fact["scope"] in characters, "Unknown fact perspective")
    require(isinstance(fact["key"], str) and 0 < len(fact["key"]) <= 200, "Invalid fact key")
    v = fact["value"]
    require(v is None or type(v) in (str, bool, int, float), "Fact value must be a JSON scalar")
    require(not isinstance(v, float) or math.isfinite(v), "Fact value must be finite")


def validate_story(raw):
    require(isinstance(raw, dict), "Story must be an object")
    s = deepcopy(raw)
    require(s.get("schema_version") == 1, "schema_version must be 1")
    require(isinstance(s.get("title"), str) and s["title"].strip(), "Story needs a title")
    s.setdefault("branch_id", "main")
    _id(s["branch_id"], "branch ID")
    for group in ("characters", "locations"):
        require(isinstance(s.get(group), list), f"Missing {group}")
        ids = set()
        for entity in s[group]:
            require(isinstance(entity, dict), f"Invalid {group} entity")
            _id(entity.get("id"), "entity ID")
            require(entity["id"] not in ids, f"Duplicate {group} ID")
            require(isinstance(entity.get("name"), str) and entity["name"].strip(), "Entity needs name")
            entity.setdefault("description", "")
            ids.add(entity["id"])
    chars = {e["id"] for e in s["characters"]}
    locs = {e["id"] for e in s["locations"]}
    require(not chars.intersection(locs), "Character and location IDs must be distinct")
    s.setdefault("initial_facts", [])
    require(isinstance(s["initial_facts"], list), "initial_facts must be a list")
    seen_initial = set()
    for fact in s["initial_facts"]:
        _fact(fact, chars)
        key = (fact["scope"], fact["key"])
        require(key not in seen_initial, "Duplicate initial fact slot")
        seen_initial.add(key)
    require(isinstance(s.get("events"), list), "events must be a list")
    require(len(s["events"]) <= 400, "Prototype limit: 400 events per story")
    ids, orders = set(), set()
    for e in s["events"]:
        require(isinstance(e, dict), "Event must be an object")
        _id(e.get("id"), "event ID")
        require(e["id"] not in ids and e["id"] not in chars | locs, "Duplicate node ID")
        ids.add(e["id"])
        require(type(e.get("order")) is int and e["order"] >= 0 and e["order"] not in orders,
                "Event order must be a unique nonnegative integer")
        orders.add(e["order"])
        for key in ("title", "text", "summary"):
            require(isinstance(e.get(key), str), f"Event requires string {key}")
        require(isinstance(e.get("participants"), list) and all(x in chars for x in e["participants"]),
                "Event has unknown participants")
        require(len(e["participants"]) == len(set(e["participants"])), "Duplicate participant")
        require(e.get("location_id") in locs, "Event has unknown location")
        from .locations import known_name
        place = next(p for p in s['locations'] if p['id'] == e['location_id'])
        unknown_place = place.get('unknown') or not known_name(place['name'])
        e.setdefault('location_status', 'unknown' if unknown_place else 'confirmed')
        require(e['location_status'] in ('unknown', 'proposed', 'confirmed'), 'Invalid location confirmation status')
        require(not unknown_place or e['location_status'] != 'confirmed', 'Give an unknown location a specific name before confirming it')
        e.setdefault("important", False)
        require(type(e["important"]) is bool, "important must be boolean")
        e.setdefault("importance_reason", "")
        e.setdefault("status", "active")
        require(e["status"] in ("active", "cancelled"), "Invalid event status")
        e.setdefault("locked", False)
        require(type(e["locked"]) is bool, "locked must be boolean")
        e.setdefault("requires", [])
        e.setdefault("effects", [])
        e.setdefault("references", [])
        require(all(isinstance(e[k], list) for k in ("requires", "effects", "references")),
                "requires/effects/references must be lists")
        # AND between groups, OR inside a group. [] means no precondition.
        for alternatives in e["requires"]:
            require(isinstance(alternatives, list) and alternatives, "Each prerequisite OR group must be nonempty")
            for fact in alternatives:
                _fact(fact, chars)
        effect_slots = set()
        for fact in e["effects"]:
            _fact(fact, chars)
            slot = (fact["scope"], fact["key"])
            require(slot not in effect_slots, "Event cannot assign the same slot twice")
            effect_slots.add(slot)
    for e in s["events"]:
        for ref in e["references"]:
            require(isinstance(ref, dict), "Reference must be an object")
            require(ref.get("event_id") in ids and ref["event_id"] != e["id"], "Invalid referenced event")
            require(ref.get("kind") in ("recalls", "caused_by", "foreshadows", "mentions"), "Unknown reference kind")
            require(isinstance(ref.get("fields"), list) and ref["fields"] and
                    all(f in REFERENCE_FIELDS for f in ref["fields"]), "Reference needs explicit fields")
            require(type(ref.get("required")) is bool, "Reference required must be boolean")
    s["events"].sort(key=lambda e: e["order"])
    from .retrieval import derive_attributes
    derive_attributes(s)
    return s


def validate_weights(raw=None):
    w = dict(DEFAULT_WEIGHTS)
    if raw is not None:
        require(isinstance(raw, dict) and not (set(raw) - set(w)), "Unknown weight setting")
        w.update(raw)
    require(all(type(v) in (int, float) and math.isfinite(v) and 0 <= v <= 1 for v in w.values()),
            "Weights must be finite numbers in [0,1]")
    require(w["decay"] < 1, "decay must be below 1")
    return w


def apply_patch(story, event_id, patch):
    require(isinstance(patch, dict) and patch and not(set(patch) - EVENT_FIELDS), "Unsupported event patch")
    s = deepcopy(story)
    target = next((e for e in s["events"] if e["id"] == event_id), None)
    require(target is not None, "Unknown target event")
    require(not target["locked"], "Target event is locked")
    target.update(deepcopy(patch))
    return validate_story(s)
