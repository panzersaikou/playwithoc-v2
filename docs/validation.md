# Validation record — 2026-12-11

The 27-test suite, six fixture checks, six baseline checksums and JavaScript syntax check were rerun on 2026-12-11 and passed. The prototype source is unchanged from the initial delivery; this sync adds current progress and quick-start documentation.

Completed:

- All 6 baseline source snapshots match the Git blob checksums from commit `52c0cd14a286e89b44a4a6673fbf5421794c2130`.
- 27 Python unittest checks passed: typed graph/state behavior, AND/OR preconditions, alternate evidence, future-information boundary, field-specific references, weight sensitivity, locks, no source mutation, plan ownership, stale versions, single-use commit, branch isolation, restoration, missing model credentials, controlled model-response workflow, failed verification rollback, HTTP token enforcement and preview.
- All 6 hand-authored fixture mandatory-repair sets match their stated expectations. Exact values and candidate/mandatory distinctions are in `fixture_results.json`.
- `node --check web/app.js` passed.
- Real HTTP configuration, workspace and preview routes were exercised through the test server.
- Credential-pattern scan found no matching API-key or GitHub-token strings in deliverable text sources. Runtime data and .env are excluded.

Not completed:

- Live LLM requests: no model credentials configured. Controlled provider responses in tests validate plumbing only.
- Browser UI automation: the runtime's Chromium launcher has no browser executable; the separate cloud browser could not reach this localhost server. `scripts/ui_smoke.py` is supplied but has not completed here. No screenshot is presented as evidence of a successful UI test.

Repository target: `panzersaikou/playwithoc-v2`. The owner created the remote and explicitly chose to keep it public and synchronize the complete prototype, including the pinned baseline snapshots. Remote upload verification is reported separately after the branch update.

These results do not establish improved natural-language rewriting, extraction accuracy, incremental runtime scaling, trained edge weights, or publication readiness. The initial goal is a working event-graph prototype and inspectable impact decisions.
