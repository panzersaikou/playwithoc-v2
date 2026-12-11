# Validation record — 2026-12-11

The inherited application and graph bridge were validated on 2026-12-11. This update restores the original frontend/backend and adds current-story import, graph annotation, provider reuse, and reviewed write-back with backups.

Completed:

- All 6 baseline source snapshots match the Git blob checksums from commit `52c0cd14a286e89b44a4a6673fbf5421794c2130`.
- 42 Python unittest checks passed: the original 27 graph/workflow tests plus 15 integration tests covering accepted-text import, profiles/world retention, branch ancestry, immutable prose annotation, cross-character propagation, stale-source rejection, rollback/backups, cancelled events, inherited provider delegation, inherited generation/finalization graph contracts, no fabricated fallback, path validation, and the real Flask route adapter with controlled model responses.
- 8 inherited story workflow tests and 5 inherited API compatibility tests passed separately. The older story tests deliberately enable offline fallback in their own test process; normal generation keeps it disabled.
- All 6 hand-authored fixture mandatory-repair sets match their stated expectations. Exact values and candidate/mandatory distinctions are in `fixture_results.json`.
- `node --check web/app.js` passed.
- Vue production build passed. The original package manifest/lock mismatch was repaired and a missing `directorScenePanel` API export restored. This execution host denies Node's network-interface enumeration; the build used a temporary preload that returns an empty interface list only when that read fails. The shim is not part of the application. Remaining build warnings concern bundle size and old browser target data; this is not proof of browser interaction correctness.
- Real HTTP configuration, workspace and preview routes were exercised through the test server.
- Credential-pattern scan found no matching API-key or GitHub-token strings in deliverable text sources. Runtime data and .env are excluded.

Not completed:

- Live LLM requests and real Neo4j: no production credentials or database were used. Controlled provider responses and mocked OC database operations validate plumbing only.
- Browser UI automation: the runtime's Chromium launcher has no browser executable; the separate cloud browser could not reach this localhost server. `scripts/ui_smoke.py` is supplied but has not completed here. No screenshot is presented as evidence of a successful UI test.

Repository target: `panzersaikou/playwithoc-v2`. The owner chose to keep it public. Source and example files are synchronized; runtime stories, `.env`, database files, uploads, dependencies and build output are excluded. The six original baseline files remain unchanged; actively inherited application files are separate copies with v2 changes.

These results do not establish improved natural-language rewriting, extraction accuracy, incremental runtime scaling, trained edge weights, or publication readiness. The initial goal is a working event-graph prototype and inspectable impact decisions.
