# Story-Only Demo Backend

This backend path is designed for the PlayWithOC recording demo.

It intentionally disables image generation. ComfyUI is not required.

Character images are still supported as static OC card assets. They are only used for
avatars and character cards, not for story generation.

## Logic Model

- Neo4j stores persistent OC profiles and worlds.
- The file workspace stores one narrative run: episode init, beats, turns, candidates,
  accepted revisions, and branch subepisodes.
- Beat generation asks the LLM for one short English beat focused on character
  interaction and relationship state.
- Revision asks the LLM for:
  - a rewritten candidate beat,
  - direct target,
  - downstream beats to reconsider,
  - downstream beats to preserve.
- In normal demo mode, story generation requires the LLM. If the API or key fails, the
  backend returns an error instead of saving fake story text.

For local offline tests only, fallback text can be enabled explicitly:

```bash
export STORY_DEMO_USE_LLM=0
export STORY_ALLOW_FALLBACK=1
```

Useful LLM settings:

```bash
export LLM_PROVIDER=deepseek
export DEEPSEEK_API_KEY=your_deepseek_key
export DEEPSEEK_API_URL=https://api.deepseek.com/chat/completions
export DEEPSEEK_MODEL=deepseek-v4-flash
export DEEPSEEK_THINKING=disabled
export DEEPSEEK_REASONING_EFFORT=
export DEEPSEEK_RESPONSE_FORMAT=0
export DEEPSEEK_TEMPERATURE=0.65
export DEEPSEEK_TIMEOUT=60
```

`DEEPSEEK_RESPONSE_FORMAT=0` still asks the model for strict JSON, but does not send
DeepSeek's `response_format` parameter. In testing, the official JSON mode sometimes
returned empty content for story requests.

`DEEPSEEK_THINKING=disabled` is the recommended demo setting. The high-reasoning mode
made branch generation much slower and occasionally returned empty content.

## Runtime

Start Neo4j on the default Bolt port:

```bash
bolt://127.0.0.1:7687
```

Then start Flask:

```bash
cd backend_new
export NEO4J_URI=bolt://127.0.0.1:7687
export NEO4J_USER=neo4j
export NEO4J_PASSWORD=your_password
export NEO4J_DATABASE=neo4j
python app.py
```

The backend listens on `http://127.0.0.1:5001` by default.

## Demo Flow

1. `POST /api/v1/demo/seed`
   Seeds one world and three OCs into Neo4j for the selected user.

2. `POST /oc/query_all` and `POST /world/query`
   Loads the OC library and world list from Neo4j.

3. `POST /episode/init`
   Creates the current narrative workspace from selected OCs, world, and episode outline.

4. `POST /subepisode/init`
   Creates a new beat under the current episode.

5. `POST /subepisode/turn_constrained`
   Advances the selected beat with selected focal characters.

6. `POST /subepisode/finalize_story`
   Saves the beat story text.

7. `POST /api/v1/director/rewrite_story`
   Creates a candidate revision for the selected beat.

8. `POST /api/v1/director/accept_revision`
   Commits the candidate revision as the accepted beat story.

9. `POST /api/v1/director/branch`
   Creates an alternative future beat.

   Payload fields for branching:

```json
{
  "saga_id": "demo_saga",
  "episode_id": "episode_id",
  "parent_beat_id": "beat_02_xxxx",
  "description": "Create an alternative where Alice confronts Viktor.",
  "characters": ["Alice", "Viktor"]
}
```

   The created beat stores `branch_from`, `branch_id`, `branch_label`, and
   `display_label`, for example `Beat 2-1`.

10. `GET /api/v1/director/timeline`
    Returns accepted beats, candidate stories, participants, and dependency edges.

11. `GET /api/v1/director/storage`
    Returns the absolute folders and files used by the current saga/episode/subepisode.

## File Layout

```text
backend_new/sagas/<saga_id>/
  episodes/<episode_id>/
    init/
      director.json          # episode-level workspace setup
      world.json             # world snapshot used for this run
      ocs.json               # selected OC profile snapshot
    memory/
      global.json            # commitments and current workspace memory
      agents/<name>.memory.json
    subepisodes/<beat_id>/
      init/director.json     # beat metadata, characters, commitments
                             # also stores parent_beat_id, branch_from,
                             # branch_id, branch_label, display_label
      draft/story.txt        # initial beat draft
      turns/001/
        input.json
        display_messages.json
        merged_text.txt
      final/story.txt        # accepted beat realization
      candidate/
        revision.json        # LLM revision + dependency classification
        story.txt            # candidate story text
        accepted.json        # marker after Accept Changes
```

## OC Images

Upload or bind a local character image with:

```text
POST /oc/upload_image
multipart/form-data:
  user_id=user123
  oc_name=Alice
  image=<file>
```

The backend stores files under:

```text
backend_new/static/oc_images/<user_id>/
```

Neo4j stores only the relative `image_path`, for example:

```text
oc_images/user123/Alice-xxxx.png
```

The frontend displays it through:

```text
http://127.0.0.1:5001/assets/oc_images/user123/Alice-xxxx.png
```
