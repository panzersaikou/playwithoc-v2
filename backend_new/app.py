import json
import os
import uuid
from pathlib import Path

from flask import Flask, jsonify, request, send_file, send_from_directory
from flask_cors import CORS
from dotenv import load_dotenv
from werkzeug.utils import secure_filename

load_dotenv()

from gpt_client.create_oc import generate_oc, generate_world
from gpt_client.llm_client import describe_llm_config
from neo4j_client import save_oc
from story_client.demo_workspace_service import (
    SESS_ROOT,
    accept_revision,
    build_storage_manifest,
    build_story_timeline,
    director_chat,
    finalize_subepisode_story_only,
    initialize_episode,
    initialize_sub_episode,
    load_director_context,
    create_branch_from_revision,
    reject_revision,
    rewrite_story,
    run_sub_constrained_turn,
    suggest_next_instruction,
    update_memory_from_turns,
)


app = Flask(__name__)
CORS(app)
app.config["JSON_AS_ASCII"] = False

SAGA_ROOT = Path(SESS_ROOT).resolve()
STATIC_ROOT = Path(os.getenv("STATIC_ASSET_ROOT") or Path(__file__).resolve().parent / "static").resolve()
OC_IMAGE_ROOT = STATIC_ROOT / "oc_images"
ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif"}
IMAGE_ROOTS = [
    Path(root).resolve()
    for root in os.getenv("IMAGE_OUTPUT_ROOTS", "").split(os.pathsep)
    if root.strip()
]

DEMO_WORLD = {
    "name": "Revision Warehouse",
    "theme": "urban mystery",
    "era": "near future",
    "locations": ["abandoned industrial district", "warehouse archive", "old shipping office"],
    "world_rules": ["Trust is uncertain until evidence is verified.", "Accepted beats constrain later story changes."],
    "visual_style": "rainy industrial noir",
}

DEMO_OCS = [
    {
        "name": "Alice",
        "gender": "female",
        "age": "27",
        "appearance": "dark coat, notebook, careful investigative posture",
        "ability": "Investigate unresolved disappearances",
        "personality": "determined, observant, cautious with trust",
        "image_path": "",
    },
    {
        "name": "Marcus",
        "gender": "male",
        "age": "31",
        "appearance": "practical jacket, tired detective expression",
        "ability": "Assess investigative risk and protect Alice",
        "personality": "protective, skeptical, experienced",
        "image_path": "",
    },
    {
        "name": "Viktor",
        "gender": "male",
        "age": "unknown",
        "appearance": "formal coat, controlled expression, ambiguous presence",
        "ability": "Withhold or reveal information about missing files",
        "personality": "reserved, watchful, difficult to read",
        "image_path": "",
    },
]


def _payload():
    return request.get_json(silent=True) or {}


def _ok(data=None, **extra):
    body = {"status": "success"}
    if data is not None:
        body["data"] = data
    body.update(extra)
    return jsonify(body)


def _fail(message, status=400):
    return jsonify({"status": "fail", "error": message}), status


def _require(data, *fields):
    missing = [field for field in fields if data.get(field) in (None, "", [])]
    if missing:
        raise ValueError(f"Missing required fields: {', '.join(missing)}")


def _require_safe_parts(*parts):
    invalid = [
        part for part in parts
        if not isinstance(part, str)
        or not part.strip()
        or part in {".", ".."}
        or "/" in part
        or "\\" in part
    ]
    if invalid:
        raise ValueError("Identifiers cannot contain path separators.")


def _safe_child(root, *parts):
    candidate = (Path(root).resolve().joinpath(*parts)).resolve()
    if os.path.commonpath([root, candidate]) != str(root):
        raise ValueError("Forbidden path")
    return candidate


def _image_ext(filename):
    if "." not in filename:
        return ""
    return filename.rsplit(".", 1)[1].lower()


def _asset_url(relpath):
    clean = str(relpath or "").replace("\\", "/").lstrip("/")
    return f"/assets/{clean}"


def _list_dirs(path):
    if not path.is_dir():
        return []
    return sorted(item.name for item in path.iterdir() if item.is_dir())


def _read_json(path, default=None):
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _find_world(user_id, world_name):
    worlds = save_oc.query_world(user_id)
    for world in worlds:
        if world.get("name") == world_name:
            return world
    return {"name": world_name}


def _find_ocs(user_id, names):
    ocs = save_oc.query_all_oc(user_id)
    by_name = {oc.get("name"): oc for oc in ocs}
    return [by_name.get(name, {"name": name}) for name in names]


def _handle(action):
    try:
        return action()
    except ValueError as exc:
        return _fail(str(exc), 400)
    except Exception as exc:
        app.logger.exception("Request failed")
        return _fail(str(exc), 500)


@app.get("/health")
@app.get("/api/v1/health")
def health():
    return _ok({"service": "oc-story-platform", "api_version": "v1"})


@app.get("/api/v1/debug/llm")
def debug_llm():
    return _ok(describe_llm_config())


@app.get("/files/<path:subpath>")
def serve_saga_file(subpath):
    def action():
        path = _safe_child(SAGA_ROOT, subpath)
        if not path.is_file():
            return _fail("File not found", 404)
        return send_from_directory(path.parent, path.name, as_attachment=False)

    return _handle(action)


@app.get("/output/<path:subpath>")
def serve_image(subpath):
    def action():
        if not IMAGE_ROOTS:
            return _fail("Image serving is not configured", 404)
        for root in IMAGE_ROOTS:
            try:
                path = _safe_child(root, subpath)
            except ValueError:
                continue
            if path.is_file():
                return send_file(path)
        return _fail("Image not found", 404)

    return _handle(action)


@app.get("/assets/<path:subpath>")
def serve_asset(subpath):
    def action():
        path = _safe_child(STATIC_ROOT, subpath)
        if not path.is_file():
            return _fail("Asset not found", 404)
        return send_from_directory(path.parent, path.name, as_attachment=False)

    return _handle(action)


@app.get("/api/v1/bootstrap")
def bootstrap():
    def action():
        user_id = request.args.get("user_id", "user123")
        return _ok({
            "user_id": user_id,
            "ocs": save_oc.query_all_oc(user_id),
            "worlds": save_oc.query_world(user_id),
        })

    return _handle(action)


@app.post("/api/v1/demo/seed")
@app.post("/demo/seed")
def seed_demo_data():
    def action():
        data = _payload()
        user_id = data.get("user_id", "user123")
        save_oc.save_world_to_neo4j(user_id, DEMO_WORLD)
        for oc in DEMO_OCS:
            save_oc.save_oc_to_neo4j(user_id, oc)
        return _ok({
            "user_id": user_id,
            "world": DEMO_WORLD,
            "ocs": DEMO_OCS,
            "message": "Demo OC/world data seeded into Neo4j.",
        })

    return _handle(action)


@app.post("/oc/create")
@app.post("/api/v1/ocs")
def create_oc():
    def action():
        data = _payload()
        _require(data, "user_id", "description")
        oc = generate_oc(data["description"])
        if oc.get("error"):
            raise RuntimeError(oc["error"])
        save_oc.save_oc_to_neo4j(data["user_id"], oc)
        return _ok(oc, oc=oc)

    return _handle(action)


@app.post("/oc/full_create")
def full_create_oc():
    def action():
        data = _payload()
        _require(data, "name", "gender", "description")
        user_id = data.get("user_id", "user123")
        if data.get('create_only') is True:
            _require_safe_parts(user_id, data['name'])
            if len(data['name'].strip()) > 80 or any(ord(c) < 32 for c in data['name']):
                raise ValueError('Please use a character name of up to 80 characters.')
            if save_oc.oc_name_taken(data['name'].strip()):
                return _fail('This OC name is already in use. Choose from your library or enter a new name.', 409)
        description = (
            f"Name: {data['name']}, Gender: {data['gender']}, "
            f"Description: {data['description']}"
        )
        oc = generate_oc(description)
        if oc.get("error"):
            raise RuntimeError(oc["error"])
        oc["name"] = data["name"].strip()
        oc["gender"] = data["gender"]
        oc["image_path"] = ""
        save_oc.save_oc_to_neo4j(user_id, oc)
        return _ok(oc, oc=oc, image_skipped=True)

    return _handle(action)


@app.post("/api/v1/ocs/<oc_name>/image")
@app.post("/oc/upload_image")
def upload_oc_image(oc_name=None):
    def action():
        user_id = request.form.get("user_id", "user123")
        target_name = oc_name or request.form.get("oc_name", "")
        _require({"user_id": user_id, "oc_name": target_name}, "user_id", "oc_name")
        _require_safe_parts(user_id, target_name)

        image = request.files.get("image")
        if not image or not image.filename:
            raise ValueError("Missing image file.")

        ext = _image_ext(image.filename)
        if ext not in ALLOWED_IMAGE_EXTENSIONS:
            raise ValueError("Unsupported image type. Use png, jpg, jpeg, webp, or gif.")

        safe_name = secure_filename(target_name) or "oc"
        filename = f"{safe_name}-{uuid.uuid4().hex[:10]}.{ext}"
        relpath = Path("oc_images") / user_id / filename
        target = STATIC_ROOT / relpath
        target.parent.mkdir(parents=True, exist_ok=True)
        image.save(target)

        saved = save_oc.update_oc_image(user_id, target_name, str(relpath).replace("\\", "/"))
        return _ok({
            "oc": saved,
            "image_path": saved["image_path"],
            "image_url": _asset_url(saved["image_path"]),
        })

    return _handle(action)


@app.post("/oc/query_all")
def query_ocs_legacy():
    return _query_ocs(_payload().get("user_id", "user123"))


@app.get("/api/v1/ocs")
def query_ocs():
    return _query_ocs(request.args.get("user_id", "user123"))


@app.post("/oc/delete")
def delete_oc_legacy():
    def action():
        data = _payload()
        _require(data, "user_id", "oc_name")
        _require_safe_parts(data["user_id"], data["oc_name"])
        return _ok(save_oc.delete_oc(data["user_id"], data["oc_name"]))

    return _handle(action)


@app.delete("/api/v1/ocs/<oc_name>")
def delete_oc_rest(oc_name):
    def action():
        user_id = request.args.get("user_id", "user123")
        _require({"user_id": user_id, "oc_name": oc_name}, "user_id", "oc_name")
        _require_safe_parts(user_id, oc_name)
        return _ok(save_oc.delete_oc(user_id, oc_name))

    return _handle(action)


def _query_ocs(user_id):
    def action():
        ocs = save_oc.query_all_oc(user_id)
        return _ok(ocs, oc_list=ocs)

    return _handle(action)


@app.post("/world/create")
@app.post("/api/v1/worlds")
def create_world():
    def action():
        data = _payload()
        _require(data, "user_id", "description")
        world = generate_world(data["description"])
        if world.get("error"):
            raise RuntimeError(world["error"])
        if data.get("name"):
            world["name"] = data["name"].strip()
        save_oc.save_world_to_neo4j(data["user_id"], world)
        return _ok(world, world=world)

    return _handle(action)


@app.post("/world/query")
def query_worlds_legacy():
    return _query_worlds(_payload().get("user_id", "user123"))


@app.get("/api/v1/worlds")
def query_worlds():
    return _query_worlds(request.args.get("user_id", "user123"))


def _query_worlds(user_id):
    def action():
        worlds = save_oc.query_world(user_id)
        return _ok(worlds, world_list=worlds)

    return _handle(action)


@app.post("/episode/init")
@app.post("/api/v1/episodes")
def episode_init():
    def action():
        data = _payload()
        _require(data, "user_id", "saga_id", "episode_title", "oc_names", "outline")
        _require_safe_parts(data["saga_id"], *data["oc_names"])
        result = initialize_episode(
            user_id=data["user_id"],
            saga_id=data["saga_id"],
            episode_title=data["episode_title"],
            world_name=data.get("world_name", ""),
            oc_names=data["oc_names"],
            outline=data["outline"],
            chapter_time=data.get("chapter_time", ""),
            chapter_place=data.get("chapter_place", ""),
            opening_situation=data.get("opening_situation", ""),
            world_profile=_find_world(data["user_id"], data.get("world_name", "")),
            oc_profiles=_find_ocs(data["user_id"], data["oc_names"]),
        )
        return _ok(result)

    return _handle(action)


@app.get("/episodes")
def list_episodes_legacy():
    return _episodes_response(request.args.get("saga_id", ""))


@app.post('/api/v1/episodes/characters')
def episode_add_character():
    def action():
        from storygraph.cast import add_character
        data = _payload()
        _require(data, 'saga_id', 'episode_id', 'entry_note')
        profile = data.get('profile')
        if data.get('existing_oc_name'):
            _require(data, 'user_id')
            profile = next((p for p in save_oc.query_all_oc(data['user_id'])
                            if p.get('name') == data['existing_oc_name']), None)
            if profile is None:
                raise ValueError('OC was not found in your library.')
        return _ok(add_character(SESS_ROOT, data['saga_id'], data['episode_id'], profile,
                                data['entry_note'], data.get('branch_id', 'main'),
                                data.get('after_beat_id', ''), data.get('related_character', ''),
                                data.get('relationship', ''), data.get('linked_beat_id', '')))
    return _handle(action)


@app.post('/api/v1/beats/attributes')
def beat_attributes():
    from storygraph.llm import Model, ModelUnavailable
    from storygraph.scenes import update_beat
    from storygraph.store import ConflictError
    def action():
        data = _payload()
        _require(data, 'saga_id', 'episode_id', 'beat_id', 'action', 'revision')
        try:
            return _ok(update_beat(SESS_ROOT, data, Model()))
        except ConflictError as exc:
            return _fail(str(exc), 409)
        except ModelUnavailable as exc:
            return _fail(str(exc), 503)
    return _handle(action)


@app.post('/api/v1/episodes/locations')
def episode_add_location():
    def action():
        from storygraph.locations import add_location
        data = _payload()
        _require(data, 'saga_id', 'episode_id', 'name')
        return _ok(add_location(SESS_ROOT, data['saga_id'], data['episode_id'], data['name'], data.get('description', '')))
    return _handle(action)


@app.get("/api/v1/sagas/<saga_id>/episodes")
def list_episodes(saga_id):
    return _episodes_response(saga_id)


@app.get("/api/v1/sagas")
def list_sagas():
    sagas = []
    for saga_id in _list_dirs(SAGA_ROOT):
        episodes_base = _safe_child(SAGA_ROOT, saga_id, "episodes")
        episode_ids = [
            episode_id for episode_id in _list_dirs(episodes_base)
            if (episodes_base / episode_id / "init" / "director.json").exists()
        ]
        if episode_ids:
            sagas.append({"saga_id": saga_id, "episode_count": len(episode_ids)})
    return _ok(sagas)


def _episodes_response(saga_id):
    def action():
        _require({"saga_id": saga_id}, "saga_id")
        _require_safe_parts(saga_id)
        base = _safe_child(SAGA_ROOT, saga_id, "episodes")
        episodes = []
        for episode_id in _list_dirs(base):
            director_path = base / episode_id / "init" / "director.json"
            director = _read_json(director_path, {})
            episodes.append({
                "episode_id": episode_id,
                "title": director.get("episode_title", "") or episode_id,
                "outline": director.get("episode_intent", ""),
            })
        return _ok(episodes, episodes=episodes)

    return _handle(action)


@app.get("/api/v1/sagas/<saga_id>/episodes/<episode_id>/subepisodes")
def list_subepisodes(saga_id, episode_id):
    def action():
        _require_safe_parts(saga_id, episode_id)
        base = _safe_child(SAGA_ROOT, saga_id, "episodes", episode_id, "subepisodes")
        subepisodes = []
        for subepisode_id in _list_dirs(base):
            brief = _read_json(base / subepisode_id / "init" / "director.json", {})
            subepisodes.append({
                "subepisode_id": subepisode_id,
                "scene": brief.get("scene", ""),
                "goal": brief.get("goal", ""),
                "tension": brief.get("tension", []),
            })
        return _ok(subepisodes, subepisodes=subepisodes)

    return _handle(action)


@app.get("/api/v1/sagas/<saga_id>/episodes/<episode_id>/subepisodes/<subepisode_id>")
def get_subepisode(saga_id, episode_id, subepisode_id):
    def action():
        _require_safe_parts(saga_id, episode_id, subepisode_id)
        base = _safe_child(
            SAGA_ROOT, saga_id, "episodes", episode_id, "subepisodes", subepisode_id
        )
        if not base.is_dir():
            return _fail("Subepisode not found", 404)
        turn_items = []
        for turn_id in _list_dirs(base / "turns"):
            turn_path = base / "turns" / turn_id
            turn_items.append({
                "turn": int(turn_id),
                "messages": _read_json(turn_path / "display_messages.json", {}).get("messages", []),
                "merged_text": (
                    (turn_path / "merged_text.txt").read_text(encoding="utf-8")
                    if (turn_path / "merged_text.txt").is_file()
                    else ""
                ),
            })
        turn_items.sort(key=lambda item: item["turn"])
        from storygraph.scenes import beat_view
        from story_client.demo_workspace_service import _subepisode_story
        brief = _read_json(base / "init" / "director.json", {})
        return _ok({
            "subepisode_id": subepisode_id,
            "brief": brief,
            "attributes": beat_view(brief, _subepisode_story(base)),
            "memory": _read_json(base / "memory" / "global.json", {}),
            "turns": turn_items,
        })

    return _handle(action)


@app.post("/subepisode/init")
@app.post("/api/v1/subepisodes")
def subepisode_init():
    def action():
        data = _payload()
        _require(data, "saga_id", "episode_id", "description", "characters")
        _require_safe_parts(data["saga_id"], data["episode_id"], *data["characters"])
        if data.get("parent_beat_id"):
            _require_safe_parts(data["parent_beat_id"])
        if data.get("branch_id"):
            _require_safe_parts(data["branch_id"])
        result = initialize_sub_episode(
            saga_id=data["saga_id"],
            parent_episode_id=data["episode_id"],
            description=data["description"],
            selected_characters=data["characters"],
            parent_beat_id=data.get("parent_beat_id", ""),
            branch_id=data.get("branch_id", ""),
            branch_label=data.get("branch_label", ""),
            is_branch=bool(data.get("is_branch")),
            location_id=data.get('location_id', ''),
            location_confirmed=data.get('location_confirmed', False),
        )
        return _ok(result)

    return _handle(action)


@app.post("/subepisode/turn_constrained")
@app.post("/api/v1/subepisodes/turns")
def subepisode_turn_constrained():
    def action():
        data = _payload()
        _require(data, "saga_id", "episode_id", "subepisode_id", "instruction")
        _require_safe_parts(data["saga_id"], data["episode_id"], data["subepisode_id"])
        if data.get("actors"):
            _require_safe_parts(*data["actors"])
        result = run_sub_constrained_turn(
            data["saga_id"],
            data["episode_id"],
            data["subepisode_id"],
            data["instruction"],
            data.get("actors"),
        )
        return _ok(result)

    return _handle(action)


@app.post("/subepisode/suggest")
@app.post("/subepisode/suggest_next")
@app.post("/api/v1/subepisodes/suggestions")
def subepisode_suggest():
    def action():
        data = _payload()
        _require(data, "saga_id", "episode_id", "subepisode_id")
        _require_safe_parts(data["saga_id"], data["episode_id"], data["subepisode_id"])
        return _ok(suggest_next_instruction(
            data["saga_id"], data["episode_id"], data["subepisode_id"]
        ))

    return _handle(action)


@app.post("/subepisode/finalize")
@app.post("/subepisode/finalize_story")
@app.post("/api/v1/subepisodes/finalize")
def subepisode_finalize():
    def action():
        data = _payload()
        _require(data, "saga_id", "episode_id", "subepisode_id")
        _require_safe_parts(data["saga_id"], data["episode_id"], data["subepisode_id"])
        return _ok(finalize_subepisode_story_only(
            saga_id=data["saga_id"],
            episode_id=data["episode_id"],
            subepisode_id=data["subepisode_id"],
            target_words=data.get("target_words", 700),
            style=data.get("style", "dialogue_forward"),
        ))

    return _handle(action)


@app.post("/subepisode/update_memory")
@app.post("/api/v1/subepisodes/memory")
def subepisode_update_memory():
    def action():
        data = _payload()
        _require(data, "saga_id", "episode_id", "subepisode_id")
        _require_safe_parts(data["saga_id"], data["episode_id"], data["subepisode_id"])
        return _ok(update_memory_from_turns(
            data["saga_id"], data["episode_id"], data["subepisode_id"]
        ))

    return _handle(action)


@app.get("/api/v1/director/options")
def director_options():
    return _ok({
        "actions": [
            {
                "key": "rewrite_story",
                "label": "修改/重写当前故事",
                "endpoint": "/api/v1/director/rewrite_story",
            },
            {
                "key": "new_branch",
                "label": "自己写下一个分支 Subepisode",
                "endpoint": "/api/v1/director/branch",
            },
        ]
    })


@app.get("/api/v1/director/context")
def director_context():
    def action():
        saga_id = request.args.get("saga_id", "")
        episode_id = request.args.get("episode_id", "")
        subepisode_id = request.args.get("subepisode_id", "")
        _require({"saga_id": saga_id}, "saga_id")
        _require_safe_parts(saga_id)
        if episode_id:
            _require_safe_parts(episode_id)
        if subepisode_id:
            _require_safe_parts(subepisode_id)
        return _ok(load_director_context(saga_id, episode_id, subepisode_id))

    return _handle(action)


@app.get("/api/v1/director/storage")
def director_storage():
    def action():
        saga_id = request.args.get("saga_id", "")
        episode_id = request.args.get("episode_id", "")
        subepisode_id = request.args.get("subepisode_id", "")
        _require({"saga_id": saga_id}, "saga_id")
        _require_safe_parts(saga_id)
        if episode_id:
            _require_safe_parts(episode_id)
        if subepisode_id:
            _require_safe_parts(subepisode_id)
        return _ok(build_storage_manifest(saga_id, episode_id, subepisode_id))

    return _handle(action)


@app.get("/api/v1/director/timeline")
def director_timeline():
    def action():
        saga_id = request.args.get("saga_id", "")
        episode_id = request.args.get("episode_id", "")
        _require({"saga_id": saga_id}, "saga_id")
        _require_safe_parts(saga_id)
        if episode_id:
            _require_safe_parts(episode_id)
        return _ok(build_story_timeline(saga_id, episode_id))

    return _handle(action)


@app.get("/api/v1/director/beats")
def director_beats():
    def action():
        saga_id = request.args.get("saga_id", "")
        episode_id = request.args.get("episode_id", "")
        _require({"saga_id": saga_id}, "saga_id")
        _require_safe_parts(saga_id)
        if episode_id:
            _require_safe_parts(episode_id)
        timeline = build_story_timeline(saga_id, episode_id)
        return _ok({
            "saga_id": timeline["saga_id"],
            "episode_id": timeline["episode_id"],
            "beats": timeline.get("beats", []),
        })

    return _handle(action)


@app.post("/api/v1/director/chat")
def api_director_chat():
    def action():
        data = _payload()
        _require(data, "message")
        if data.get("saga_id"):
            _require_safe_parts(data["saga_id"])
        if data.get("episode_id"):
            _require_safe_parts(data["episode_id"])
        if data.get("subepisode_id"):
            _require_safe_parts(data["subepisode_id"])
        return _ok(director_chat(
            message=data["message"],
            saga_id=data.get("saga_id", ""),
            episode_id=data.get("episode_id", ""),
            subepisode_id=data.get("subepisode_id", ""),
            mode=data.get("mode", "general"),
        ))

    return _handle(action)


@app.post("/api/v1/director/scene_image")
def director_scene_image():
    return _fail("Image generation is disabled in story-only mode.", 410)


@app.post("/api/v1/director/scene_panel")
def director_scene_panel():
    return _fail("Scene image panel is disabled in story-only mode.", 410)


@app.post("/api/v1/director/rewrite_story")
def director_rewrite_story():
    def action():
        data = _payload()
        _require(data, "saga_id", "episode_id", "subepisode_id", "instruction")
        _require_safe_parts(data["saga_id"], data["episode_id"], data["subepisode_id"])
        return _ok(rewrite_story(
            saga_id=data["saga_id"],
            episode_id=data["episode_id"],
            subepisode_id=data["subepisode_id"],
            instruction=data["instruction"],
            selected_characters=data.get("characters") or data.get("selected_characters"),
            target_words=data.get("target_words", 800),
            style=data.get("style", "dialogue_forward"),
        ))

    return _handle(action)


@app.post("/api/v1/director/accept_revision")
def director_accept_revision():
    def action():
        data = _payload()
        _require(data, "saga_id", "episode_id", "subepisode_id")
        _require_safe_parts(data["saga_id"], data["episode_id"], data["subepisode_id"])
        return _ok(accept_revision(
            saga_id=data["saga_id"],
            episode_id=data["episode_id"],
            subepisode_id=data["subepisode_id"],
            propagate_beat_ids=data.get("propagate_beat_ids") or data.get("downstream_beat_ids") or [],
        ))

    return _handle(action)


@app.post("/api/v1/director/reject_revision")
def director_reject_revision():
    def action():
        data = _payload()
        _require(data, "saga_id", "episode_id", "subepisode_id")
        _require_safe_parts(data["saga_id"], data["episode_id"], data["subepisode_id"])
        return _ok(reject_revision(
            saga_id=data["saga_id"],
            episode_id=data["episode_id"],
            subepisode_id=data["subepisode_id"],
        ))

    return _handle(action)


@app.post("/api/v1/director/revision_branch")
def director_revision_branch():
    def action():
        data = _payload()
        _require(data, "saga_id", "episode_id", "subepisode_id")
        _require_safe_parts(data["saga_id"], data["episode_id"], data["subepisode_id"])
        return _ok(create_branch_from_revision(
            saga_id=data["saga_id"],
            episode_id=data["episode_id"],
            subepisode_id=data["subepisode_id"],
            branch_label=data.get("branch_label", ""),
            propagate_beat_ids=data.get("propagate_beat_ids") or data.get("downstream_beat_ids") or [],
        ))

    return _handle(action)


@app.post("/api/v1/director/branch")
def director_branch():
    def action():
        data = _payload()
        _require(data, "saga_id", "episode_id", "description", "characters")
        _require_safe_parts(data["saga_id"], data["episode_id"], *data["characters"])
        parent_beat_id = data.get("parent_beat_id") or data.get("subepisode_id") or ""
        if parent_beat_id:
            _require_safe_parts(parent_beat_id)
        result = initialize_sub_episode(
            saga_id=data["saga_id"],
            parent_episode_id=data["episode_id"],
            description=data["description"],
            selected_characters=data["characters"],
            parent_beat_id=parent_beat_id,
            branch_label=data.get("branch_label", ""),
            is_branch=True,
            location_id=data.get('location_id', ''),
            location_confirmed=data.get('location_confirmed', False),
        )
        return _ok(result)

    return _handle(action)


if __name__ == "__main__":
    app.run(
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "5001")),
        debug=os.getenv("FLASK_DEBUG", "").lower() in {"1", "true", "yes"},
    )
