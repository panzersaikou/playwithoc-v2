# Validation record — 2026-12-12

v2.1 character/location update: **68 v2 tests and all 16 inherited backend tests passed**. The inherited suite was run with `STORY_DEMO_USE_LLM=0 STORY_ALLOW_FALLBACK=1` set before imports, because its offline fixture flags otherwise depend on discovery/import order. Normal application generation remains configured for the real model with fallback disabled. Six impact fixtures still match their expected mandatory sets; all six pinned baseline files remain unchanged.

The 13 new regressions cover episode-local character registration, duplicate/stale/path input rejection, empty episodes, branch availability and memory isolation, prevention of retroactive character introduction, full generation context with profile/event links and confirmed place, location mismatch/model failure before saving, unknown/suggested co-location exclusion, location-reference repair and write-back/re-import, real Flask character/place/generation endpoints, model confirmation restrictions, version-checked graph location endpoints, and maximum-product score comparison against exhaustive paths in 12 small graphs.

The Vue production build and JavaScript syntax check passed. Flask served the actual built writing page, home, graph page, setup status, and all three referenced JS/CSS assets successfully. A host-only network-interface shim was needed for the build as previously documented. Browser interaction testing remains incomplete: the available Chromium launcher points to a missing binary, and Playwright's browser download failed with network access errors. No user's DeepSeek key, production Neo4j database, or actual story files were used in these tests. See [v2.1 usage and local acceptance sequence](V2_1.md).

TLS follow-up: all 55 v2 checks passed. Six new transport/diagnostic regressions cover bounded retry without JSON-mode fallback for SSL EOF/timeouts, recovery after an interrupted response, no retries for certificate verification failure, safe graph error propagation, unauthenticated HTTP 401 probes, and proxy-path comparison without exposing credentials or changing the environment. The diagnostic script must run on the user's Mac to test that machine; mocked transport checks here do not establish a fix for its network or validate a real DeepSeek key. The user reported HTTP 401 from an unauthenticated curl probe; the Python path and authenticated generation remain to be checked there.

DeepSeek Pro follow-up: 49 v2 checks passed, including two new regressions verifying that the Pro preset preserves the local key/story path while selecting the official endpoint/model, and that both story and graph requests send explicit `thinking: {type: disabled}` with JSON output. Enabled thinking with an effort value remains supported. Official model/API/thinking documentation was reviewed on 2026-12-12; live DeepSeek access still requires the user's local key.

The local setup update adds a real API configuration/check command and serves the built original Vue workspace from the same Flask port. All 47 v2 checks passed (the 42 below plus 5 provider/setup/routing checks); the inherited 8 story and 5 API checks also passed again. New checks cover explicit provider selection, compatible-provider text/JSON/conversation calls, preserving existing story/database settings during API import, keeping keys out of output, both connection-check requests with controlled HTTP responses, homepage/favicon, missing-build handling, static asset traversal rejection, and unknown API 404s.

The updated Vue build passed with the same host-only network-interface shim described below. Flask HTTP requests returned 200 for `/`, `/favicon.ico`, `/playwithoc-live`, `/graph/`, `/api/setup/status` and every JS/CSS file referenced by the actual built index. This is routing/build verification, not browser interaction or live model verification. No user's real API credentials were available here; the local `scripts/configure_api.py` command performs the actual checks on their machine.

The inherited application and graph bridge were validated on 2026-12-11. This update restores the original frontend/backend and adds current-story import, graph annotation, provider reuse, and reviewed write-back with backups.

Completed:

- All 6 baseline source snapshots match the Git blob checksums from commit `52c0cd14a286e89b44a4a6673fbf5421794c2130`.
- The original 42 Python unittest checks remain passing: 27 graph/workflow tests plus 15 integration tests covering accepted-text import, profiles/world retention, branch ancestry, immutable prose annotation, cross-character propagation, stale-source rejection, rollback/backups, cancelled events, inherited provider delegation, inherited generation/finalization graph contracts, no fabricated fallback, path validation, and the real Flask route adapter with controlled model responses.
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
