"""Cluemend paired-reading space (sections 4.3, A.3, A.5).

The MDD is private to one snapshot pair. Its node handles, including projected
row guards, must not be interpreted in a different manager. Guards denote all
completions of a row, not just the particular witness used for replay.
"""
from collections import defaultdict
from itertools import combinations, product
from math import prod


class WorldLimit(ValueError):
    """A resource bound was exceeded, rather than a proof of infeasibility."""

    def __init__(self, message, **stats):
        super().__init__(message)
        self.stats = stats


BudgetExceeded = WorldLimit


class MDD:
    """Reduced ordered multi-valued decision diagrams. 0 and 1 are terminals."""

    def __init__(self, domains, max_nodes=200_000):
        self.domains = {key: tuple(options) for key, options in domains.items()}
        self.order = tuple(domains)
        self.level = {key: i for i, key in enumerate(self.order)}
        self.arities = tuple(map(len, self.domains.values()))
        self.max_nodes = max_nodes
        self._suffix = [1] * (len(self.order) + 1)
        for i in reversed(range(len(self.order))):
            if not self.arities[i]:
                raise ValueError("An option domain is empty")
            self._suffix[i] = self.arities[i] * self._suffix[i + 1]
        terminal = (len(self.order), ())
        self._nodes = [terminal, terminal]
        self._unique = {}
        self._apply_cache = {}
        self._cofactor_cache = {}
        self._counts = {0: 0, 1: 1}

    @property
    def nodes(self):
        return len(self._unique)

    def _node(self, level, children):
        """Share identical nodes and remove irrelevant levels."""
        if all(c == children[0] for c in children):
            return children[0]
        key = (level, children)
        if key not in self._unique:
            if self.nodes >= self.max_nodes:
                raise WorldLimit("MDD node budget exhausted", nodes=self.nodes)
            self._unique[key] = len(self._nodes)
            self._nodes.append(key)
        return self._unique[key]

    def cube(self, assignment, *, negate=False):
        """Match a partial assignment, or prohibit exactly that conjunction."""
        node = int(not negate)
        mismatch = int(negate)
        for key in sorted(assignment, key=self.level.__getitem__, reverse=True):
            value = assignment[key]
            options = self.domains[key]
            if value not in options:
                raise ValueError(f"Unknown option {value} for {key}")
            node = self._node(self.level[key], tuple(node if o == value else mismatch for o in options))
        return node

    def _apply(self, left, right, absorbing):
        # Conjunction has absorbing value 0, disjunction 1.
        if left == right or left == absorbing:
            return left
        if right == absorbing:
            return right
        if left < 2:
            return right
        if right < 2:
            return left
        key = (absorbing, min(left, right), max(left, right))
        if key not in self._apply_cache:
            a, x = self._nodes[left]
            b, y = self._nodes[right]
            level = min(a, b)
            children = tuple(self._apply(x[i] if a == level else left,
                                         y[i] if b == level else right, absorbing)
                             for i in range(self.arities[level]))
            self._apply_cache[key] = self._node(level, children)
        return self._apply_cache[key]

    def and_(self, left, right):
        return self._apply(left, right, 0)

    def or_(self, left, right):
        return self._apply(left, right, 1)

    def condition(self, node, key, option):
        """Substitute a single option, eliminating the corresponding level."""
        level = self.level[key]
        index = self.domains[key].index(option)

        def visit(n):
            current, children = self._nodes[n]
            if current > level:
                return n
            if current == level:
                return children[index]
            memo = (n, level, index)
            if memo not in self._cofactor_cache:
                self._cofactor_cache[memo] = self._node(current, tuple(map(visit, children)))
            return self._cofactor_cache[memo]

        return visit(node)

    def project(self, root, kept):
        """Existentially quantify omitted variables by disjoining their arcs."""
        keep = {self.level[k] for k in kept}
        memo = {0: 0, 1: 1}

        def visit(n):
            if n not in memo:
                level, children = self._nodes[n]
                if level in keep:
                    memo[n] = self._node(level, tuple(map(visit, children)))
                else:
                    node = 0
                    for child in children:
                        node = self.or_(node, visit(child))
                        if node == 1:
                            break
                    memo[n] = node
            return memo[n]

        return visit(root)

    def count(self, root, *, ignore=None):
        """Count complete assignments. 'ignore' removes a substituted variable."""
        def subcount(node, start):
            level, children = self._nodes[node]
            if node not in self._counts:
                self._counts[node] = sum(subcount(child, level + 1) for child in children)
            # Contracted levels contribute all of their options.
            return self._counts[node] * (self._suffix[start] // self._suffix[level])

        total = subcount(root, 0)
        if ignore is not None:
            # Used only on cofactors independent of this variable.
            total //= len(self.domains[ignore])
        return total

    def first(self, node):
        """First feasible full assignment, or None for the false terminal."""
        if node == 0:
            return None
        result = {}
        for index, key in enumerate(self.order):
            level, children = self._nodes[node]
            branch = 0
            if index == level:
                branch = next(i for i, child in enumerate(children) if child)
                node = children[branch]
            result[key] = self.domains[key][branch]
        return result

    def assignments(self, projection, keys):
        """Traverse a projected diagram in fixed variable and option order."""
        stack = [(projection, 0, {})] if projection else []
        while stack:
            node, depth, row = stack.pop()
            if depth == len(keys):
                yield row
                continue
            key = keys[depth]
            current, children = self._nodes[node]
            level = self.level[key]
            for i in reversed(range(self.arities[level])):
                child = children[i] if current == level else node
                if child:
                    stack.append((child, depth + 1, {**row, key: self.domains[key][i]}))


def _catalog(snapshot):
    """Consequence and time differences do not by themselves split a question."""
    catalog = {}
    for record in snapshot["records"].values():
        for choice in record.get("choices", []):
            key = choice["id"]
            signature = (choice["options"], tuple(choice.get("bindings", [])))
            if catalog.setdefault(key, signature) != signature:
                raise ValueError(f"Inconsistent occurrences of choice {key}")
    return catalog


def _forbidden(snapshot):
    """Schema constraints plus incompatible simultaneous conditional writes."""
    yield from snapshot.get("constraints", [])
    for record in snapshot["records"].values():
        yield from record.get("constraints", [])
        writers = defaultdict(list)
        for claim in record.get("claims", []):
            when = claim.get("when", {})
            for fact in claim.get("effects", []):
                slot = (fact["scope"], fact["key"])
                # Python's True == 1 must not merge distinct state values.
                value = (type(fact["value"]), fact["value"])
                for old_value, old_when in writers[slot]:
                    if old_value == value:
                        continue
                    if all(when[k] == old_when[k] for k in when.keys() & old_when.keys()):
                        yield {**when, **old_when}
                writers[slot].append((value, when))


class Worlds:
    """Compile paired constraints and lazily construct disjoint row guards."""

    def __init__(self, before, after, *, backend="auto", max_worlds=128,
                 max_nodes=200_000, excluded=None, strategy=None):
        if strategy is not None:
            backend = strategy
        if backend not in ("auto", "enumerate", "symbolic"):
            raise ValueError("Unknown inference backend")
        if type(max_worlds) is not int or max_worlds < 1 or type(max_nodes) is not int or max_nodes < 0:
            raise ValueError("Invalid world or node budget")
        self.max_worlds = max_worlds
        self.strategy = backend
        old, new = _catalog(before), _catalog(after)
        shared = {k for k in old.keys() & new.keys() if old[k] == new[k]}
        self.before = {k: ("shared:" if k in shared else "before:") + k for k in old}
        self.after = {k: ("shared:" if k in shared else "after:") + k for k in new}
        self.keys = self.before, self.after
        domains = {mapping[k]: tuple(sorted(signature[0]))
                   for mapping, catalog in zip(self.keys, (old, new)) for k, signature in catalog.items()}
        self.order = tuple(sorted(domains))
        self.domains = {k: domains[k] for k in self.order}
        self.candidates = prod(map(len, domains.values()))
        self.backend = backend
        if backend == "auto":
            self.backend = "enumerate" if self.candidates <= max_worlds else "symbolic"
        if self.backend == "enumerate" and self.candidates > max_worlds:
            raise WorldLimit("Cartesian product exceeds exhaustive budget", candidates=self.candidates,
                             strategy=backend, backend=self.backend)
        self.mdd = MDD(self.domains, max_nodes)
        self._projections = {}
        self._forbids = []
        self.root = 1
        for snapshot, mapping in zip((before, after), self.keys):
            for condition in _forbidden(snapshot):
                clause = {mapping[k]: v for k, v in condition.items()}
                self._forbid(clause)
        for key, options in (excluded or {}).items():
            for option in options:
                self._forbid({key: option})

    def _forbid(self, clause):
        not_clause = self.mdd.cube(clause, negate=True)
        self.root = self.mdd.and_(self.root, not_clause)
        self._forbids.append(clause)

    @property
    def feasible(self):
        return self.mdd.count(self.root)

    @property
    def nodes(self):
        return self.mdd.nodes

    @property
    def stats(self):
        return dict(strategy=self.strategy, backend=self.backend, candidates=self.candidates,
                    feasible=self.feasible, nodes=self.nodes, projections=len(self._projections))

    def exclude(self, key, options):
        """Commit a restriction only when it is strict and still feasible."""
        root = self.root
        clauses = [{key: value} for value in sorted(set(options))]
        for clause in clauses:
            root = self.mdd.and_(root, self.mdd.cube(clause, negate=True))
        if root == 0 or root == self.root:
            return False
        self.root = root
        self._forbids.extend(clauses)
        # Cached projections and guards are keyed by the old F.
        self._projections.clear()
        return True

    def split(self, witness):
        return tuple({k: witness[paired] for k, paired in mapping.items()} for mapping in self.keys)

    def guard(self, row):
        return self.mdd.and_(self.root, self.mdd.cube(row))

    def _enumerate(self):
        for values in product(*self.domains.values()):
            witness = dict(zip(self.order, values))
            if not any(all(witness[k] == v for k, v in clause.items()) for clause in self._forbids):
                yield witness

    def project(self, keys):
        """All feasible local rows. Never return a partially explored query."""
        keys = tuple(sorted(set(keys), key=self.mdd.level.__getitem__))
        if self.backend == "enumerate":
            keys = self.order
        cache_key = (self.root, keys)
        if cache_key not in self._projections:
            if self.backend == "enumerate":
                rows = self._enumerate()
            else:
                projection = self.mdd.project(self.root, keys)
                full = self.mdd.count(projection)
                omitted = prod(len(self.domains[k]) for k in set(self.order).difference(keys))
                size = full // omitted
                if size > self.max_worlds:
                    raise WorldLimit("Feasible projection exceeds query budget", rows=size, **self.stats)
                rows = self.mdd.assignments(projection, keys)
            output = []
            for row in rows:
                guard = self.guard(row)
                output.append(dict(row=row, witness=self.mdd.first(guard), guard=guard,
                                   count=self.mdd.count(guard)))
            self._projections[cache_key] = output
        return [{**r, "row": dict(r["row"]), "witness": dict(r["witness"])}
                for r in self._projections[cache_key]]

    def rows(self, keys):
        for row in self.project(keys):
            yield row["row"], row["witness"], row["count"]

    def rank(self, outcomes):
        """A.5: count sensitive decisions and the union of pivotal pairs.

        Each beat's row contains its guard, loss, supported, and before/after
        maps of active claim IDs to booleans. A missing claim differs from a
        present but unsupported claim. Score distinct decisions only once.
        """
        decisions = []
        for rows in outcomes.values():
            claim_ids = {c for r in rows for side in ("before", "after") for c in r[side]}
            by_decision = defaultdict(lambda: defaultdict(int))
            for row in rows:
                values = {None: (row["loss"], row["supported"])}
                values.update({c: (row["before"].get(c), row["after"].get(c)) for c in sorted(claim_ids)})
                for name, value in values.items():
                    group = by_decision[name]
                    group[value] = self.mdd.or_(group[value], row["guard"])
            decisions.extend(group for group in by_decision.values() if len(group) > 1)
        priorities = [self._priority(key, decisions) for key in self.order]
        return sorted(priorities, key=lambda entry: (-entry["score"], -entry["pairs"], entry["key"]))

    def _priority(self, key, decisions):
        sensitive = set()
        joint = set()
        pairs = 0
        witness = None
        for a, b in combinations(self.domains[key], 2):
            pivots = 0
            for index, outcomes in enumerate(decisions):
                left = {v: self.mdd.condition(node, key, a) for v, node in outcomes.items()}
                right = {v: self.mdd.condition(node, key, b) for v, node in outcomes.items()}
                left = {v: node for v, node in left.items() if node}
                right = {v: node for v, node in right.items() if node}
                if left and right and left.keys().isdisjoint(right):
                    joint.add(index)
                for lv, x in left.items():
                    for rv, y in right.items():
                        if lv == rv:
                            continue
                        changed = self.mdd.and_(x, y)
                        if changed:
                            sensitive.add(index)
                            pivots = self.mdd.or_(pivots, changed)
            if pivots:
                pairs += self.mdd.count(pivots, ignore=key)
                if witness is None:
                    rest = self.mdd.first(pivots)
                    witness = [{**rest, key: option} for option in (a, b)]
        return dict(key=key, score=len(sensitive), pairs=pairs, witness=witness,
                    joint=len(joint - sensitive))
