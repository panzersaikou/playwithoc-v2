# Implementation boundaries

This is an executable research prototype, not a claim of novelty or semantic correctness.

## Data and provenance

Events are processing units. Character/location nodes have stable IDs. Important events remain the same event objects and receive a separate index. References attach a source event ID, relation kind, field mask and required flag to a consuming event. This separates repeated mentions of one event from two similar events.

Fact slots use (perspective, key); scalar values include strings and booleans. Truth and character beliefs are separate. Effects use sequential assignment semantics. Equal-valued assignments retain independent supports; a later different value supersedes earlier assignments. On revision, the chronological replay restores any earlier source still valid after the change. This is a chosen deterministic semantics, not a full theory of belief revision.

## Impact algorithm

1. Validate and copy the current snapshot. Apply an author patch to one unlocked event.
2. Diff event fields. Replay before/after state in chronological order, retaining source IDs and missing AND/OR requirements.
3. Mark formerly valid active events whose necessary support is missing. Block their effects.
4. Follow required event references only when the referenced fields changed. Block unresolved consumers' effects. Repeat to a fixed point.
5. Retain both old and new graph edges. Propagate maximum-product heuristic priority through eligible typed edges; weak shared-entity edges never cause mandatory repair.
6. Report mandatory repairs, review candidates, remaining independent sources, backward support queries, locks and forward-only conflicts.
7. Author or LLM repairs selected events; verify contracts and independently check LLM-produced text. Save a new revision atomically only if valid and based on the current head.

State support is evaluated before each event. Future sources cannot support earlier actions. Backward traversal is an editor query, not reverse causality. Reverse dependency traversal yields review candidates, not invented premises. Required references can trigger earlier revisions in bidirectional mode. Same-branch snapshots are isolated in separate projects; there is no cross-branch memory merge.

## Rewriting

### v2.1 cast and place updates

New episode-local profiles live in an atomically replaced `init/cast_additions.json`. Their entrance plan records the path, its last beat, an optional related character, and an optional prior event. Availability follows the actual ancestor prefix, not all mainline events with a smaller numeric index. Profiles become graph characters when they appear in accepted/draft beat participants. First appearances are important events. Registration does not rewrite past prose or populate past character knowledge.

`init/locations.json` is a reusable place catalog; `scene_location` on each beat records the chosen ID, name and confirmation status. The catalog alone does not establish that any scene occurs there. Imported unknown settings receive separate placeholder IDs. Only two confirmed events at the same known place receive a `shared_location` edge. Model-supplied changes cannot mark themselves author-confirmed.

Soft propagation uses a max-priority heap for maximum-product paths over the union of old/new edges, multiplying edge weight and decay per hop. With weights in [0,1] and decay < 1, cycles cannot improve a path indefinitely. The hard-reference/state-support fixed point is independent of this score. Regression checks compare heap results to exhaustive simple-path enumeration on small graphs; six hand-authored dependency fixtures remain separate from that oracle. These checks validate implementation behavior, not the quality of extracted story semantics.

The model produces an event contract together with text. Rewriting is a separate candidate stage, and model checks are heuristic. Missing API configuration produces an explicit error; fixture prose is never presented as live generated output. Manual repairs are marked author-supplied and structurally validated only. A model failure leaves the accepted revision unchanged.

The prototype does not yet search for a globally minimal repair or automatically insert an earlier evidence event. For locked outcomes, it reports missing prerequisites and possible existing sources. An author can repair earlier unlocked events in bidirectional mode, then commit only if all remaining constraints hold.

## Storage and API

The inherited mode runs `storygraph.legacy_server`, which mounts the original Flask routes and the graph API on port 5001. The original Vue workspace opens `/graph/` with selected saga/episode/branch identifiers. `LegacyBridge` reads accepted final text (or draft when no final exists), carries OC/world snapshots, includes and locks branch ancestors, and records a source fingerprint. A pending candidate is never accepted narrative context. Existing prose annotation cannot change IDs, text or order.

The same server now serves a setup/status homepage and the built Vue workspace at `/playwithoc-live`; its JS/CSS assets and explicit client-side routes are served without a blanket API fallback. Production frontend requests use the page origin unless an API base override is configured. `LLM_PROVIDER` consistently selects AIGC, DeepSeek or a generic compatible provider for story and graph. `scripts/configure_api.py` imports or prompts for local API settings, atomically preserves unrelated `.env` settings, and checks both clients with small real requests when run by the user. No credential-writing HTTP endpoint is exposed.

The inherited story generation prompt requests a graph contract in the same model response, using stable IDs; contracts stay attached to the exact text hash and are imported only when valid for that text. Missing/invalid contracts are marked pending. The original provider module is reused for DeepSeek/AIGC requests. The original Revise path is still the baseline; the separate graph edit path supplies the new propagation behavior.

Applying graph revisions back to existing beats is explicit: reject stale sources, preserve a complete episode backup, update accepted text/contracts and graph-derived state, and restore the backup on ordinary exceptions. Requests in this Flask process share a lock. This is not a cross-process or power-failure-atomic filesystem transaction; do not run another backend writing the same source folder. New graph-only events and independent graph branches cannot overwrite a source branch. Generate new beats in the original workflow and import a fresh snapshot.

SQLite stores complete story snapshots and plan payloads. Commits use BEGIN IMMEDIATE, expected version checks and a server-side plan hash. A plan can be committed only once, against its original project and revision. Restores create new revisions. Branching creates a separate project with a distinct branch ID.

The local HTTP server binds to 127.0.0.1 only. A per-process token and Origin checks protect writes; no remote deployment or multi-user authentication is implemented. API routes are documented by the service methods and README workflow. Secrets are read from environment/.env only and never serialized to the browser.

## Evaluation separation

The original engine is pinned. The automatic baseline comparison is only its participant-overlap candidate gate, validated against the extracted original functions with a controlled no-model response. It is NOT a complete original-vs-v2 LLM evaluation.

Six manually authored examples exercise cross-character effects, alternative supports, event identity/field references, wording-only changes, future evidence, and locked outcomes. Expected mandatory sets are independent fixture labels. Soft review candidate metrics are reported separately because reviewing a still-supported event is not equivalent to forcing a rewrite.

Next empirical step: human-annotate held-out event graphs and edits, evaluate scope first with these graphs and then with model-generated graphs, and run the same generator/model under matched conditions. Measure missed repairs, unnecessary rewrites, unsupported character knowledge, text/graph agreement and author preference. Do not infer natural-language gains from the fixture results.
