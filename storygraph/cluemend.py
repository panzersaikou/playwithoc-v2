"""Revision-scope workspace. Every edit evaluates one proposed replacement
against the last accepted manuscript. v2.3 authoring remains independent.
"""
from copy import deepcopy
from threading import RLock

from .clue_checks import check_rules, verify_options
from .clue_refresh import refresh
from .clue_schema import digest, require, validate_snapshot
from .clue_scope import scope


def build(story_id, beats, extractor, *, model, initial=(), constraints=(), policy='v1'):
    """First pass uses the same evidence interface as subsequent edits."""
    initial, constraints = list(initial), list(constraints)
    parent = dict(story_id=story_id, beats=beats, records={}, initial=initial,
                  constraints=constraints, version=digest([story_id, beats, initial, constraints]))
    return refresh(parent, None, extractor, model=model, policy=policy)


def from_v23(story, extractor, *, model, story_id, policy='v1'):
    """Only public manuscript inputs enter v3. No gold contracts or v2 review scores."""
    from .model import validate_story
    story = validate_story(story)
    beats = [dict(id=e['id'], text=e['text']) for e in story['events'] if e['status'] == 'active']
    return build(story_id, beats, extractor, model=model, policy=policy, initial=story['initial_facts'])


class Workspace:
    """Use one workspace per author branch. Snapshot is serializable, caches are disposable.

    Proposals are private to this instance. Accept by ID, never by trusting a
    client-supplied snapshot. An unresolved inference cannot become the parent.
    """
    def __init__(self, snapshot):
        validate_snapshot(snapshot)
        self._head = deepcopy(snapshot)
        self._lock = RLock()
        self._drafts = {}
        self._support_cache = {}

    @property
    def snapshot(self):
        with self._lock:
            return deepcopy(self._head)

    def propose(self, edit, extractor, *, model, policy='v1', strategy='auto',
                max_worlds=128, max_nodes=200000, force=False, parent_version=None,
                handoff=False, read_rule=None, count_tokens=None, rule_budget=0,
                read_options=None, option_budget=0):
        """No network unless a caller explicitly supplies a live adapter.

        On the first edit under B set handoff=True. Only rule/option budgets
        authorize optional checker calls. Token counting includes the full request.
        """
        for value in (rule_budget, option_budget):
            require(type(value) is int and value >= 0, 'Invalid check budget')
        if rule_budget:
            require(handoff and callable(read_rule) and callable(count_tokens),
                    'Rule checks need handoff, a reader and tokenizer')
        if option_budget:
            require(callable(read_options), 'Option checks require a reader')
        with self._lock:
            parent = deepcopy(self._head)
            require(parent_version is None or parent_version == parent['version'], 'Stale parent')
            cache = {} if handoff or force else deepcopy(self._support_cache)
        edit = deepcopy(edit)
        ids = [b['id'] for b in parent['beats']]
        require(isinstance(edit, dict) and edit.get('id') in ids, 'Unknown target')
        target = edit['id']
        args = dict(model=model, policy=policy)
        audit = {'base': parent['version'], 'target': target, 'model': model,
                 'rules': [], 'options': [], 'excluded': {}}
        before = parent
        if handoff or parent.get('policy') != policy:
            before, audit['import'] = refresh(parent, None, extractor, **args)

        def infer(excluded=None):
            return scope(before, after, target, strategy=strategy, max_worlds=max_worlds,
                         max_nodes=max_nodes, support_cache=cache, sensitivity=bool(option_budget),
                         excluded=excluded)

        after, audit['update'] = refresh(before, edit, extractor, force=force, **args)
        report = infer()
        if rule_budget and report['complete']:
            inherited = set(audit['import']['reused']) & set(audit['update']['reused'])
            changes, audit['rules'] = check_rules(before, report, inherited,
                                                   read_rule, count_tokens, rule_budget)
            if changes:
                # Attribute model corrections to the parent, not to the author's edit.
                before, audit['correct_parent'] = refresh(before, None, extractor,
                                                           corrections=changes, **args)
                after, audit['repeat_edit'] = refresh(before, edit, extractor, **args)
                cache.clear()
                report = infer()
        if option_budget:
            report, audit['options'], audit['excluded'] = verify_options(
                before, after, report, read_options, option_budget, infer)
        result = dict(audit=audit, scope=report, proposal=None, proposed_version=after['version'])
        if report['complete']:
            proposal = digest([audit, after['version'], report['labels']])
            with self._lock:
                require(parent['version'] == self._head['version'], 'Stale parent')
                self._drafts[proposal] = (parent['version'], after, cache)
            result['proposal'] = proposal
        return result

    def accept(self, proposal):
        with self._lock:
            require(proposal in self._drafts, 'Unknown or stale proposal')
            parent, new_head, cache = self._drafts[proposal]
            require(parent == self._head['version'], 'Stale parent')
            self._head, self._support_cache = new_head, cache
            self._drafts.clear()
            return self.snapshot

    def reject(self, proposal):
        with self._lock:
            require(proposal in self._drafts, 'Unknown or stale proposal')
            del self._drafts[proposal]
