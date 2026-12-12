from copy import deepcopy
import uuid

from .engine import analyze, build_graph, digest, materialize, validate_transition
from .fixtures import base
from .model import EVENT_FIELDS, ValidationError, apply_patch, require, validate_story
from .store import ConflictError


class Service:
    def __init__(self, store, model):
        self.store, self.model = store, model

    def workspace(self, pid):
        p = self.store.get(pid)
        return {**p,"graph":build_graph(p["story"]),"state":materialize(p["story"]),"history":self.store.history(pid)}

    def preview(self, pid, data):
        p = self.store.get(pid)
        if data.get("version") != p["version"]:
            raise ConflictError("Workspace changed; refresh before previewing")
        result = analyze(p["story"],data["target_id"],data["patch"],data.get("weights"),data.get("mode","bidirectional"))
        result["text_verification"] = {"status":"not_run", "note":"Structured analysis only; prose edits are author supplied."}
        return self.store.save_plan(pid,p["version"],result)

    def propose(self, pid, data):
        p = self.store.get(pid)
        if data.get("version") != p["version"]:
            raise ConflictError("Workspace changed")
        require(isinstance(data.get("instruction"),str) and data["instruction"].strip(), "Instruction is required")
        require(any(e["id"] == data.get("target_id") and not e["locked"] for e in p["story"]["events"]),
                "Target event is missing or locked")
        patch = self.model.propose_edit(p["story"],data["target_id"],data["instruction"])
        return self.preview(pid,{**data,"patch":patch})

    def _current_plan(self, pid, plan_id):
        p = self.store.get(pid)
        plan = self.store.get_plan(plan_id,pid)
        if p["version"] != plan["base_version"] or digest(p["story"]) != plan["base_hash"]:
            raise ConflictError("Plan is stale; analyze again")
        return p,plan

    def rewrite(self, pid, data):
        original, plan = self._current_plan(pid,data["plan_id"])
        require(not plan["conflicts"], "Locked or out-of-scope events need an author repair before auto-rewrite")
        selected = set(data.get("selected",[]))
        permitted = {r["event_id"] for r in plan["impacts"] if r["decision"] in ("rewrite","review")}
        require(selected <= permitted, "Selected event is outside the proposed review scope")
        mandatory = {r["event_id"] for r in plan["impacts"] if r["mandatory"]}
        selected |= mandatory
        story = deepcopy(plan["proposed_story"])
        resolutions = {plan["target_id"]}
        changes = []
        for e in story["events"]:
            eid = e["id"]
            if eid not in selected:
                continue
            impact = next(r for r in plan["impacts"] if r["event_id"] == eid)
            patch = self.model.repair(story,eid,impact)
            story = apply_patch(story,eid,patch)
            resolutions.add(eid)
            changes.append({"event_id":eid,"patch":patch})
        issues = validate_transition(original["story"],story,resolutions)
        require(not issues, f"Repair still violates graph contracts: {issues}")
        checks = []
        for eid in sorted(resolutions):
            checks.append({"event_id":eid,**self.model.verify(story,eid)})
        repaired_state = materialize(story)
        payload = {**plan,"prepared_story":story,"resolved_ids":sorted(resolutions),"repair_changes":changes,
                   "after_state":repaired_state["state"],
                   "graph_after":build_graph(story,plan["weights"],repaired_state),
                   "text_verification":{"status":"model_checked","checks":checks},"conflicts":[]}
        payload.pop("plan_id",None)
        payload.pop("base_version",None)
        return self.store.save_plan(pid,original["version"],payload)

    def commit(self, pid, data):
        p,plan = self._current_plan(pid,data["plan_id"])
        story = deepcopy(plan.get("prepared_story",plan["proposed_story"]))
        repairs = data.get("repairs",{})
        require(isinstance(repairs,dict), "repairs must map event IDs to patches")
        resolved = set(plan.get("resolved_ids",[plan["target_id"]]))
        for eid,patch in repairs.items():
            story = apply_patch(story,eid,patch)
            resolved.add(eid)
        # Forward mode forbids editing earlier events, including manually supplied patches.
        if plan["mode"] == "forward":
            target_order = next(e["order"] for e in p["story"]["events"] if e["id"] == plan["target_id"])
            before = {e["id"]:e for e in p["story"]["events"]}
            require(all(e == before[e["id"]] for e in story["events"] if e["order"] < target_order),
                    "Forward mode preserves the past")
        issues = validate_transition(p["story"],story,resolved)
        require(not issues, f"Cannot commit unresolved contracts: {issues}")
        verification = plan["text_verification"] if not repairs else {"status":"author_supplied","note":"Manual repairs are structurally checked, not semantically proven."}
        return self.store.commit(pid,p["version"],story,{"operation":"revision", "target_id":plan["target_id"],
                                  "weights":plan["weights"],"mode":plan["mode"],"resolved_ids":sorted(resolved),
                                  "text_verification":verification},plan_id=plan["plan_id"])

    def generate(self, pid, data):
        p = self.store.get(pid)
        if data.get("version") != p["version"]:
            raise ConflictError("Workspace changed")
        require(isinstance(data.get("instruction"),str) and data["instruction"].strip(), "Instruction is required")
        eid = "e_" + uuid.uuid4().hex[:12]
        order = max((e["order"] for e in p["story"]["events"]),default=0) + 1
        updated = self.model.generate(p["story"],data["instruction"],eid,order)
        return self.store.commit(pid,p["version"],updated,{"operation":"generate","event_id":eid,
                                  "text_verification":{"status":"model_checked", "model":self.model.model}})

    def annotate(self, pid, data):
        p = self.store.get(pid)
        if p['version'] != data.get('version'):
            raise ConflictError('Workspace changed')
        updated = self.model.annotate(p['story'])
        return self.store.commit(pid, p['version'], updated, {'operation': 'annotate_existing_story',
                                 'text_verification': {'status': 'model_checked', 'model': self.model.model}})

    def search(self, pid, data):
        from .retrieval import search
        p = self.store.get(pid)
        if data.get('version') != p['version']:
            raise ConflictError('Workspace changed; refresh before searching')
        return {'version': p['version'], 'method': 'weighted_tfidf_cosine',
                'results': search(p['story'], query=data.get('query', ''), event_id=data.get('event_id'),
                                  limit=data.get('limit', 8))}

    def enrich(self, pid, data):
        from .retrieval import enrich_points
        p = self.store.get(pid)
        if data.get('version') != p['version']:
            raise ConflictError('Workspace changed; refresh before extracting key points')
        require(data.get('confirmed') is True, 'Confirm model extraction first')
        updated, count = enrich_points(p['story'], self.model)
        result = self.store.commit(pid, p['version'], updated, {'operation': 'extract_points', 'count': count})
        return {'version': result['version'], 'count': count}

    def assign_locations(self, pid, data, bridge=None):
        from .locations import assign_batch
        p = self.store.get(pid)
        if data.get('version') != p['version']:
            raise ConflictError('Workspace changed; refresh before assigning locations')
        require(data.get('confirmed') is True, 'Review and confirm the selected beats first')
        ids = data.get('event_ids')
        story, place = assign_batch(p['story'], ids, data.get('name'))
        metadata = {'operation': 'confirm_locations', 'location_id': place['id'], 'event_ids': ids}
        require(type(data.get('sync_source', False)) is bool, 'Invalid source synchronization option')
        if data.get('sync_source'):
            require(bridge is not None, 'Open the integrated workspace to update original beats')
            updated = bridge.sync_locations(pid, p['version'], story, place, metadata)
        else:
            updated = self.store.commit(pid, p['version'], story, metadata)
        return {'version': updated['version'], 'location': place, 'count': len(ids),
                'synced': bool(data.get('sync_source')), 'backup': updated['metadata'].get('backup')}

    def add_location(self, pid, data):
        from .legacy import stable_id
        from .locations import known_name, normalize
        p = self.store.get(pid)
        if p['version'] != data.get('version'):
            raise ConflictError('Workspace changed; refresh before adding a location')
        name = data.get('name', '')
        require(known_name(name) and len(name) <= 120, 'Enter a specific location name, up to 120 characters')
        name = ' '.join(name.split())
        existing = next((loc for loc in p['story']['locations'] if not loc.get('unknown') and normalize(loc['name']) == normalize(name)), None)
        if existing:
            return {'location': existing, 'version': p['version']}
        loc = {'id': stable_id('l_', name), 'name': name}
        story = deepcopy(p['story'])
        story['locations'].append(loc)
        updated = self.store.commit(pid, p['version'], validate_story(story), {'operation': 'add_location'})
        return {'location': loc, 'version': updated['version']}

    def create(self, title):
        s = base()
        s["title"] = title.strip() or "新故事"
        s["characters"],s["locations"],s["initial_facts"] = [],[],[]
        return self.store.create(validate_story(s))
