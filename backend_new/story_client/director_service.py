import json
import os
from datetime import datetime
from typing import Dict, List

from gpt_client.llm_client import call_single_json, call_single_text
from story_client.init_service_scene import SESS_ROOT


def _sub_base(saga_id: str, episode_id: str, subepisode_id: str) -> str:
    return os.path.join(SESS_ROOT, saga_id, "episodes", episode_id, "subepisodes", subepisode_id)


def _episode_base(saga_id: str, episode_id: str) -> str:
    return os.path.join(SESS_ROOT, saga_id, "episodes", episode_id)


def _read_json(path: str, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default if default is not None else {}


def _read_text(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


def _write_json(path: str, data: dict):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _write_text(path: str, text: str):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def _list_turns(sub_base: str) -> List[Dict]:
    turns_dir = os.path.join(sub_base, "turns")
    if not os.path.isdir(turns_dir):
        return []

    out = []
    for name in sorted([d for d in os.listdir(turns_dir) if d.isdigit()], key=lambda x: int(x)):
        turn_dir = os.path.join(turns_dir, name)
        out.append({
            "turn": int(name),
            "merged_text": _read_text(os.path.join(turn_dir, "merged_text.txt")).strip(),
            "messages": _read_json(os.path.join(turn_dir, "display_messages.json"), {}).get("messages", []),
        })
    return out


def _shorten(text: str, limit: int = 140) -> str:
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "..."


def _node_status(sub_base: str) -> str:
    if os.path.exists(os.path.join(sub_base, "final", "story.txt")):
        return "finalized"
    turns_dir = os.path.join(sub_base, "turns")
    if os.path.isdir(turns_dir) and any(name.isdigit() for name in os.listdir(turns_dir)):
        return "in_progress"
    return "initialized"


def _subepisode_summary(sub_base: str, brief: Dict) -> str:
    final_story = _read_text(os.path.join(sub_base, "final", "story.txt")).strip()
    if final_story:
        return _shorten(final_story)

    turns = _list_turns(sub_base)
    if turns:
        return _shorten(turns[-1].get("merged_text", ""))

    return _shorten(
        brief.get("scene")
        or brief.get("summary")
        or brief.get("user_description")
        or brief.get("goal")
        or ""
    )


def _subepisode_title(subepisode_id: str, brief: Dict) -> str:
    title = (
        brief.get("title")
        or brief.get("scene_title")
        or brief.get("goal")
        or brief.get("entry_point")
        or brief.get("user_description")
        or brief.get("scene")
        or subepisode_id
    )
    return _shorten(title, limit=48)


def build_story_timeline(saga_id: str, episode_id: str = "") -> Dict:
    saga_base = os.path.join(SESS_ROOT, saga_id)
    episodes_base = os.path.join(saga_base, "episodes")

    nodes = []
    beats = []
    edges = []
    episode_dirs = []

    if episode_id:
        episode_dirs = [episode_id]
    elif os.path.isdir(episodes_base):
        episode_dirs = sorted(
            [name for name in os.listdir(episodes_base) if os.path.isdir(os.path.join(episodes_base, name))]
        )

    previous_node_id = None

    for episode_index, ep_id in enumerate(episode_dirs, start=1):
        ep_base = os.path.join(episodes_base, ep_id)
        if not os.path.isdir(ep_base):
            continue

        director = _read_json(os.path.join(ep_base, "init", "director.json"), {})
        episode_node_id = f"episode:{ep_id}"
        episode_title = _shorten(
            director.get("title")
            or director.get("episode_title")
            or director.get("episode_intent")
            or ep_id,
            limit=60
        )

        nodes.append({
            "id": episode_node_id,
            "type": "episode",
            "title": episode_title,
            "summary": _shorten(director.get("episode_intent", "")),
            "status": "episode",
            "position": {
                "episode_index": episode_index,
                "subepisode_index": 0,
                "x": episode_index,
                "y": 0,
            },
            "ref": {
                "saga_id": saga_id,
                "episode_id": ep_id,
                "subepisode_id": "",
            },
        })

        if previous_node_id:
            edges.append({"from": previous_node_id, "to": episode_node_id, "type": "next_episode"})
        previous_node_id = episode_node_id

        sub_base_root = os.path.join(ep_base, "subepisodes")
        if not os.path.isdir(sub_base_root):
            continue

        previous_sub_node_id = episode_node_id
        sub_ids = sorted(
            [name for name in os.listdir(sub_base_root) if os.path.isdir(os.path.join(sub_base_root, name))]
        )
        for sub_index, sub_id in enumerate(sub_ids, start=1):
            sub_base = os.path.join(sub_base_root, sub_id)
            brief = _read_json(os.path.join(sub_base, "init", "director.json"), {})
            turns = _list_turns(sub_base)
            node_id = f"subepisode:{ep_id}:{sub_id}"
            title = _subepisode_title(sub_id, brief)
            summary = _subepisode_summary(sub_base, brief)
            status = _node_status(sub_base)
            has_final_story = os.path.exists(os.path.join(sub_base, "final", "story.txt"))
            beat = {
                "id": f"beat:{ep_id}:{sub_id}",
                "node_id": node_id,
                "type": "beat",
                "beat_id": sub_id,
                "beat_index": sub_index,
                "episode_index": episode_index,
                "episode_id": ep_id,
                "subepisode_id": sub_id,
                "title": title,
                "summary": summary,
                "status": status,
                "turn_count": len(turns),
                "has_final_story": has_final_story,
                "story_source": "final_story" if has_final_story else ("turns" if turns else "brief"),
                "ref": {
                    "saga_id": saga_id,
                    "episode_id": ep_id,
                    "subepisode_id": sub_id,
                    "beat_id": sub_id,
                },
            }
            beats.append(beat)

            nodes.append({
                "id": node_id,
                "type": "subepisode",
                "title": title,
                "summary": summary,
                "status": status,
                "turn_count": len(turns),
                "has_final_story": has_final_story,
                "beat_id": sub_id,
                "beat_index": sub_index,
                "story_source": beat["story_source"],
                "position": {
                    "episode_index": episode_index,
                    "subepisode_index": sub_index,
                    "x": episode_index,
                    "y": sub_index,
                },
                "ref": {
                    "saga_id": saga_id,
                    "episode_id": ep_id,
                    "subepisode_id": sub_id,
                },
            })
            edges.append({"from": previous_sub_node_id, "to": node_id, "type": "next_subepisode"})
            previous_sub_node_id = node_id
            previous_node_id = node_id

    return {
        "saga_id": saga_id,
        "episode_id": episode_id,
        "nodes": nodes,
        "beats": beats,
        "edges": edges,
    }


def load_director_context(
    saga_id: str,
    episode_id: str = "",
    subepisode_id: str = ""
) -> Dict:
    episode = {}
    subepisode = {}
    turns = []
    final_story = ""

    if episode_id:
        ep_base = _episode_base(saga_id, episode_id)
        episode = {
            "director": _read_json(os.path.join(ep_base, "init", "director.json"), {}),
            "memory": _read_json(os.path.join(ep_base, "memory", "global.json"), {}),
            "ocs": _read_json(os.path.join(ep_base, "init", "ocs.json"), []),
            "world": _read_json(os.path.join(ep_base, "init", "world.json"), {}),
        }

    if episode_id and subepisode_id:
        base = _sub_base(saga_id, episode_id, subepisode_id)
        subepisode = {
            "brief": _read_json(os.path.join(base, "init", "director.json"), {}),
            "memory": _read_json(os.path.join(base, "memory", "global.json"), {}),
        }
        turns = _list_turns(base)
        final_story = _read_text(os.path.join(base, "final", "story.txt")).strip()

    return {
        "saga_id": saga_id,
        "episode_id": episode_id,
        "subepisode_id": subepisode_id,
        "episode": episode,
        "subepisode": subepisode,
        "turns": turns,
        "final_story": final_story,
    }


def director_chat(
    message: str,
    saga_id: str = "",
    episode_id: str = "",
    subepisode_id: str = "",
    mode: str = "general"
) -> Dict:
    context = load_director_context(saga_id, episode_id, subepisode_id) if saga_id else {}

    system_prompt = (
        "You are a lightweight story director for a demo OC story platform.\n"
        "Answer briefly and practically. The user wants operational choices, not literary theory.\n"
        "Help with one of three actions when relevant:\n"
        "1) choose an existing story scene and make an image prompt,\n"
        "2) rewrite the existing story,\n"
        "3) continue by creating the next subepisode branch.\n"
        "Return concise Chinese unless the user asks otherwise."
    )
    user_prompt = (
        f"[Mode]\n{mode}\n\n"
        f"[User Message]\n{message}\n\n"
        f"[Current Context]\n{json.dumps(context, ensure_ascii=False)[:6000]}"
    )

    reply = call_single_text(system_prompt, user_prompt, max_tokens=800)
    return {
        "reply": reply,
        "actions": [
            {"key": "scene_image", "label": "选择现有故事场景生成图片"},
            {"key": "rewrite_story", "label": "修改/重写当前故事"},
            {"key": "new_branch", "label": "写下一个分支 Subepisode"},
        ],
    }


def build_scene_image_prompt(
    saga_id: str,
    episode_id: str,
    subepisode_id: str = "",
    scene_text: str = "",
    extra_instruction: str = ""
) -> Dict:
    context = load_director_context(saga_id, episode_id, subepisode_id)
    source_scene = scene_text.strip()
    if not source_scene:
        source_scene = context.get("final_story") or ""
    if not source_scene and context.get("turns"):
        source_scene = "\n".join(t.get("merged_text", "") for t in context["turns"][-3:]).strip()
    if not source_scene:
        source_scene = json.dumps(context.get("subepisode", {}).get("brief", {}), ensure_ascii=False)

    system_prompt = (
        "You create prompts for ComfyUI character/story scene illustrations.\n"
        "Output STRICT JSON only with keys: image_prompt, negative_prompt, scene_summary.\n"
        "Keep the prompt concrete: characters, environment, mood, composition, lighting.\n"
        "Do not include UI instructions or markdown."
    )
    user_prompt = (
        f"[Scene Source]\n{source_scene[:5000]}\n\n"
        f"[Extra Instruction]\n{extra_instruction}\n\n"
        f"[Episode/Subepisode Context]\n{json.dumps(context, ensure_ascii=False)[:4000]}"
    )

    out = call_single_json(system_prompt, user_prompt, max_tokens=1000)
    out.setdefault("image_prompt", source_scene[:800])
    out.setdefault("negative_prompt", "low quality, blurry, extra limbs, bad anatomy")
    out.setdefault("scene_summary", source_scene[:200])
    return out


def build_scene_panel_story(
    saga_id: str,
    episode_id: str,
    subepisode_id: str,
    scene_text: str = ""
) -> Dict:
    context = load_director_context(saga_id, episode_id, subepisode_id)
    brief = context.get("subepisode", {}).get("brief", {})

    story_text = scene_text.strip()
    source = "manual_scene_text" if story_text else ""

    if not story_text:
        story_text = context.get("final_story", "").strip()
        source = "final_story" if story_text else source

    if not story_text and context.get("turns"):
        story_text = "\n\n".join(t.get("merged_text", "") for t in context["turns"]).strip()
        source = "turns" if story_text else source

    if not story_text:
        story_text = (
            brief.get("scene")
            or brief.get("summary")
            or brief.get("user_description")
            or brief.get("goal")
            or ""
        ).strip()
        source = "subepisode_brief" if story_text else "empty"

    title = (
        brief.get("title")
        or brief.get("scene_title")
        or brief.get("goal")
        or brief.get("entry_point")
        or brief.get("user_description")
        or "Selected Scene"
    )

    return {
        "title": _shorten(title, 80),
        "summary": _shorten(story_text, 220),
        "story": story_text,
        "source": source,
        "context": {
            "saga_id": saga_id,
            "episode_id": episode_id,
            "subepisode_id": subepisode_id,
        },
    }


def save_director_image_record(
    saga_id: str,
    episode_id: str,
    subepisode_id: str,
    prompt_payload: Dict,
    image_result: Dict
) -> Dict:
    base = _sub_base(saga_id, episode_id, subepisode_id) if subepisode_id else _episode_base(saga_id, episode_id)
    stamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    record = {
        "created_at": datetime.utcnow().isoformat() + "Z",
        "prompt": prompt_payload,
        "image": image_result,
    }
    path = os.path.join(base, "director", "images", f"{stamp}.json")
    _write_json(path, record)
    record["record_path"] = path
    record["record_relpath"] = os.path.relpath(path, SESS_ROOT)
    return record


def rewrite_story(
    saga_id: str,
    episode_id: str,
    subepisode_id: str,
    instruction: str,
    target_words: int = 800,
    style: str = "dialogue_forward"
) -> Dict:
    context = load_director_context(saga_id, episode_id, subepisode_id)
    current_story = context.get("final_story", "")
    if not current_story:
        current_story = "\n".join(t.get("merged_text", "") for t in context.get("turns", [])).strip()
    if not current_story:
        raise RuntimeError("No existing story or turns found to rewrite.")

    system_prompt = (
        "You rewrite an existing English story scene for a demo OC platform.\n"
        "Output STRICT JSON only with keys: title, story, change_notes.\n"
        "Preserve the main scene events unless the user explicitly asks to change them."
    )
    user_prompt = (
        f"[Rewrite Instruction]\n{instruction}\n\n"
        f"[Target Words]\n{target_words}\n\n"
        f"[Style]\n{style}\n\n"
        f"[Current Story]\n{current_story[:7000]}\n\n"
        f"[Context]\n{json.dumps(context, ensure_ascii=False)[:4000]}"
    )

    out = call_single_json(system_prompt, user_prompt, max_tokens=3000)
    story = (out.get("story") or "").strip()
    if not story:
        raise RuntimeError("Rewrite returned empty story.")

    base = _sub_base(saga_id, episode_id, subepisode_id)
    stamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    story_path = os.path.join(base, "final", f"rewrite_{stamp}.txt")
    meta_path = os.path.join(base, "final", f"rewrite_{stamp}.json")
    _write_text(story_path, story)
    _write_json(meta_path, {
        "created_at": datetime.utcnow().isoformat() + "Z",
        "instruction": instruction,
        "target_words": target_words,
        "style": style,
        "title": out.get("title", ""),
        "change_notes": out.get("change_notes", ""),
        "story_path": story_path,
    })

    return {
        "title": out.get("title", ""),
        "story": story,
        "change_notes": out.get("change_notes", ""),
        "paths": {
            "story_txt": story_path,
            "story_relpath": os.path.relpath(story_path, SESS_ROOT),
            "meta_json": meta_path,
        },
    }
