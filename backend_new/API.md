# OC Story Platform API v1

Base URL: `http://127.0.0.1:5001`

All successful API responses use:

```json
{"status": "success", "data": {}}
```

Errors use:

```json
{"status": "fail", "error": "message"}
```

## Startup Data

`GET /api/v1/bootstrap?user_id=user123`

Returns the current user's `ocs` and `worlds`. A new frontend can call this once
when opening the editor.

## OC And World

`GET /api/v1/ocs?user_id=user123`

`POST /api/v1/ocs`

```json
{"user_id": "user123", "description": "A reserved mechanic with a hidden gift."}
```

`GET /api/v1/worlds?user_id=user123`

`POST /api/v1/worlds`

```json
{"user_id": "user123", "name": "Optional override", "description": "A floating industrial city."}
```

## Story Workflow

`GET /api/v1/sagas`

`GET /api/v1/sagas/{saga_id}/episodes`

`GET /api/v1/sagas/{saga_id}/episodes/{episode_id}/subepisodes`

`GET /api/v1/sagas/{saga_id}/episodes/{episode_id}/subepisodes/{subepisode_id}`

These read endpoints let a frontend restore the editor state and render turn
history after a refresh.

`POST /api/v1/episodes`

```json
{
  "user_id": "user123",
  "saga_id": "floating_city",
  "episode_title": "The First Signal",
  "world_name": "Floating City",
  "oc_names": ["Mira", "Leon"],
  "outline": "A signal exposes a conflict between the two characters."
}
```

`POST /api/v1/subepisodes`

```json
{
  "saga_id": "floating_city",
  "episode_id": "20260602-a1b2c3",
  "description": "Mira confronts Leon in the workshop.",
  "characters": ["Mira", "Leon"]
}
```

`POST /api/v1/subepisodes/turns`

```json
{
  "saga_id": "floating_city",
  "episode_id": "20260602-a1b2c3",
  "subepisode_id": "d4e5f6a7",
  "instruction": "Leon admits he intercepted the signal.",
  "actors": ["Mira", "Leon"]
}
```

The response includes `merged_text`, structured `messages`, and `expansions`.

`POST /api/v1/subepisodes/suggestions`

`POST /api/v1/subepisodes/finalize`

`POST /api/v1/subepisodes/memory`

The three endpoints accept `saga_id`, `episode_id`, and `subepisode_id`.
Finalize additionally accepts `target_words` and `style`.

## Director Demo Panel

These endpoints are intentionally lightweight. They are for a demo control panel,
not a full production workflow.

`GET /api/v1/director/options`

Returns the three UI actions:

- `scene_image`: choose an existing story/scene and generate an image.
- `rewrite_story`: rewrite the current finalized story or turn text.
- `new_branch`: create the next subepisode branch.

`GET /api/v1/director/context?saga_id=...&episode_id=...&subepisode_id=...`

Loads the current episode director data, subepisode brief, turns, and final story
from local saga files.

`GET /api/v1/director/timeline?saga_id=...`

Returns a lightweight timeline for drawing a story line panel. It scans local
saga files and returns:

```json
{
  "saga_id": "floating_city",
  "episode_id": "",
  "nodes": [
    {
      "id": "episode:20260602-a1b2c3",
      "type": "episode",
      "title": "The broad episode direction",
      "summary": "Short episode summary",
      "status": "episode",
      "position": {"episode_index": 1, "subepisode_index": 0, "x": 1, "y": 0},
      "ref": {"saga_id": "floating_city", "episode_id": "20260602-a1b2c3", "subepisode_id": ""}
    },
    {
      "id": "subepisode:20260602-a1b2c3:d4e5f6a7",
      "type": "subepisode",
      "title": "Mira confronts Leon",
      "summary": "Short story or scene summary",
      "status": "initialized | in_progress | finalized",
      "turn_count": 3,
      "has_final_story": true,
      "position": {"episode_index": 1, "subepisode_index": 1, "x": 1, "y": 1},
      "ref": {"saga_id": "floating_city", "episode_id": "20260602-a1b2c3", "subepisode_id": "d4e5f6a7"}
    }
  ],
  "edges": [
    {"from": "episode:20260602-a1b2c3", "to": "subepisode:20260602-a1b2c3:d4e5f6a7", "type": "next_subepisode"}
  ]
}
```

Pass `episode_id` if the panel should only show one episode:

`GET /api/v1/director/timeline?saga_id=...&episode_id=...`

`POST /api/v1/director/chat`

```json
{
  "saga_id": "floating_city",
  "episode_id": "20260602-a1b2c3",
  "subepisode_id": "d4e5f6a7",
  "mode": "general",
  "message": "帮我看看现在应该出图、重写还是开新分支"
}
```

`POST /api/v1/director/scene_image`

```json
{
  "saga_id": "floating_city",
  "episode_id": "20260602-a1b2c3",
  "subepisode_id": "d4e5f6a7",
  "scene_text": "optional scene override",
  "extra_instruction": "make it cinematic",
  "generate": true
}
```

When `generate` is `false`, the endpoint only returns and records the ComfyUI
prompt. When `true`, it also calls the existing ComfyUI wrapper.

`POST /api/v1/director/scene_panel`

One-call payload for the display page where the left side is story text and the
right side is the AI image result.

```json
{
  "saga_id": "floating_city",
  "episode_id": "20260602-a1b2c3",
  "subepisode_id": "d4e5f6a7",
  "scene_text": "optional override; otherwise use final story, turns, or brief",
  "extra_instruction": "night lighting, cinematic composition",
  "generate": true
}
```

Response shape:

```json
{
  "layout": "story_left_image_right",
  "left": {
    "title": "Mira questions Leon",
    "summary": "Short preview text",
    "story": "Full text for the left panel",
    "source": "final_story | turns | subepisode_brief | manual_scene_text"
  },
  "right": {
    "prompt": {"image_prompt": "...", "negative_prompt": "...", "scene_summary": "..."},
    "image": {"success": true, "image_path": "..."},
    "record": {"record_relpath": "..."}
  }
}
```

Use `"generate": false` if the frontend only needs to preview the image prompt.

`POST /api/v1/director/rewrite_story`

```json
{
  "saga_id": "floating_city",
  "episode_id": "20260602-a1b2c3",
  "subepisode_id": "d4e5f6a7",
  "instruction": "重写得更紧张一些，保留主要事件",
  "target_words": 800,
  "style": "dialogue_forward"
}
```

`POST /api/v1/director/branch`

Alias for creating the next subepisode:

```json
{
  "saga_id": "floating_city",
  "episode_id": "20260602-a1b2c3",
  "description": "下一段他们进入钟楼寻找信号源",
  "characters": ["Mira", "Leon"]
}
```

## Compatibility

The older Vue prototype routes remain available, including `/oc/query_all`,
`/world/query`, `/episode/init`, `/subepisode/init`,
`/subepisode/turn_constrained`, `/subepisode/suggest_next`,
`/subepisode/finalize_story`, and `/subepisode/update_memory`.
