# PlayWithOC

PlayWithOC is a revision-aware human-AI narrative authoring system. It treats a
story as a persistent workspace shared by the author and the language model:
characters, world information, story beats, revisions, dependencies, and
branches remain available across the writing session.

This repository contains the source code used for the paper prototype and its
recording demo.

## Repository layout

```text
backend_new/                    Flask API and narrative workspace services
  app.py                        API entry point
  story_client/                 episode, beat, turn, revision, and branch logic
  gpt_client/                   LLM client and OC/world generation
  neo4j_client/                 OC and world persistence
  tests/                        backend unit tests
frontend/interact/              Vue 3 authoring interface
  src/pages/                    story, character, world, and director views
  src/api/                      backend API clients
playwithoc_ui_video_demo.html   static storyboard used for the demo recording
3358...jpg, 3359...jpg, ...     paper/demo storyboard screenshots
```

Runtime data is deliberately excluded from version control. The backend writes
local saga workspaces under `backend_new/sagas/`; credentials belong in local
`.env` files and must never be committed.

## Requirements

- Python 3.10 or newer
- Node.js 18 or newer and npm
- Neo4j 5.x running on `bolt://127.0.0.1:7687`
- An OpenAI-compatible LLM endpoint (DeepSeek is the default configuration)

Neo4j is needed for OC/world persistence. The frontend and health endpoint can
be started without an LLM key, but generation requests require one.

## Backend setup

```bash
cd backend_new
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

Set at least `NEO4J_PASSWORD` and `DEEPSEEK_API_KEY` in `backend_new/.env`.
The defaults expose Flask on `http://127.0.0.1:5001`.

```bash
cd backend_new
.venv/bin/python app.py
```

Check that the service is reachable:

```bash
curl http://127.0.0.1:5001/api/v1/health
```

The backend API and the demo-only endpoints are documented in
[`backend_new/API.md`](backend_new/API.md) and
[`backend_new/DEMO_BACKEND.md`](backend_new/DEMO_BACKEND.md).

## Frontend setup

In a second terminal:

```bash
cd frontend/interact
npm install
cp .env.example .env.local
npm run serve
```

The Vue development server prints its local URL (normally
`http://localhost:8080`). Set `VUE_APP_API_BASE_URL` in `.env.local` when the
backend is not running on the default address.

For a production bundle:

```bash
npm run build
```

## Tests

Run the backend tests from the backend directory:

```bash
cd backend_new
.venv/bin/python -m unittest discover -s tests -v
```

Run the frontend lint check from `frontend/interact`:

```bash
npm run lint
```

## Typical demo flow

1. Start Neo4j and the Flask backend.
2. Start the Vue frontend and open the authoring workspace.
3. Create or select a world and characters.
4. Initialize an episode, generate beats, and continue the narrative.
5. Select a prior beat to propose a revision. The director classifies later
   beats as direct targets, dependent beats, or preserved material.
6. Accept the proposal or create an alternative branch, then continue from the
   resulting workspace state.

For a backend-only story demo, see [`backend_new/DEMO_BACKEND.md`](backend_new/DEMO_BACKEND.md).

## Configuration and security

`.env`, `.env.local`, generated saga workspaces, uploads, Python caches, and
Node dependencies are ignored by Git. Commit only `.env.example` files with
placeholder values. Rotate any credential immediately if it was ever committed
to a public remote.

## License

No license is currently declared. Add the license required by the paper or
institution before distributing the repository publicly.
