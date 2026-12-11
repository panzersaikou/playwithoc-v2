import os
import json
from typing import Dict, List
from datetime import datetime

try:
    from gpt_client.llm_client import call_single_json
except Exception:
    from openai import OpenAI

    _client = OpenAI(api_key="", base_url="https://api.deepseek.com/v1")

    def call_single_json(system_prompt: str, user_prompt: str, max_tokens: int = 1800) -> dict:
        resp = _client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            response_format={"type": "json_object"},
            max_tokens=max_tokens
        )
        return json.loads(resp.choices[0].message.content)

from story_client.init_service_scene import SESS_ROOT


# ---------- helpers ----------
def _sub_base(saga_id: str, episode_id: str, sub_id: str) -> str:
    return os.path.join(SESS_ROOT, saga_id, "episodes", episode_id, "subepisodes", sub_id)


def _read_json(path: str, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default if default is not None else {}


def _write_json(path: str, data: dict):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _read_text(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


def _list_turn_dirs(sub_base: str) -> List[str]:
    turns_dir = os.path.join(sub_base, "turns")
    if not os.path.isdir(turns_dir):
        return []
    nums = sorted(
        [d for d in os.listdir(turns_dir) if d.isdigit()],
        key=lambda x: int(x)
    )
    return [os.path.join(turns_dir, n) for n in nums]


def _load_episode_scene_state(saga_id: str, episode_id: str) -> Dict:
    """
    Weak background only.
    Prefer episode global memory if it has something.
    Keep compatibility with old director format if present.
    """
    ep_base = os.path.join(SESS_ROOT, saga_id, "episodes", episode_id)

    gmem = _read_json(os.path.join(ep_base, "memory", "global.json"), default={})
    ws = gmem.get("world_state", {})
    if isinstance(ws, dict) and ws:
        return ws

    director = _read_json(os.path.join(ep_base, "init", "director.json"), default={})

    # new weak director
    if isinstance(director, dict):
        maybe = {
            "episode_intent": director.get("episode_intent", ""),
            "tone": director.get("tone", ""),
            "character_dynamics": director.get("character_dynamics", []),
            "soft_constraints": director.get("soft_constraints", [])
        }
        if any(v for v in maybe.values()):
            return maybe

    # old structure compatibility
    return director.get("start_state", {}).get("world_state", {}) or {}


def _snapshot_agents(sub_base: str) -> Dict[str, Dict]:
    cards_dir = os.path.join(sub_base, "init", "agents")
    out = {}
    if os.path.isdir(cards_dir):
        for fn in os.listdir(cards_dir):
            if fn.endswith(".card.json"):
                name = fn[:-10]
                card = _read_json(os.path.join(cards_dir, fn), default={})
                ns = card.get("narrative_state", {})
                pe = card.get("profile_echo", {})
                wc = card.get("world_context", {})
                out[name] = {
                    "appearance": pe.get("appearance", ""),
                    "ability": pe.get("ability", ""),
                    "personality": pe.get("personality", ""),
                    "location": ns.get("location", ""),
                    "objective": ns.get("objective", ""),
                    "motivation": ns.get("motivation", ""),
                    "attitude": ns.get("attitude", ""),
                    "constraints": ns.get("constraints", []),
                    "relationships": ns.get("relationships", {}),
                    "arc_hint": ns.get("arc_hint", ""),
                    "scene_context": wc
                }
    return out


def _snapshot_agent_memories(sub_base: str, tail: int = 6) -> Dict[str, Dict]:
    mems_dir = os.path.join(sub_base, "memory", "agents")
    out = {}
    if not os.path.isdir(mems_dir):
        return out

    for fn in os.listdir(mems_dir):
        if not fn.endswith(".memory.json"):
            continue
        name = fn[:-13]
        mem = _read_json(os.path.join(mems_dir, fn), default={})

        short_term = mem.get("short_term_memory", [])
        if not isinstance(short_term, list):
            short_term = []

        dialog_history = mem.get("dialog_history", [])
        if not isinstance(dialog_history, list):
            dialog_history = []

        relationship_updates = mem.get("relationship_updates", [])
        if not isinstance(relationship_updates, list):
            relationship_updates = []

        out[name] = {
            "last_state": mem.get("last_state", {}),
            "personal_facts": mem.get("personal_facts", [])[-8:] if isinstance(mem.get("personal_facts", []), list) else [],
            "recent_memory": short_term[-tail:],
            "recent_dialog_history": dialog_history[-tail:],
            "recent_relationship_updates": relationship_updates[-3:]
        }

    return out


def _collect_display_messages(sub_base: str) -> List[Dict]:
    """
    Preferred source: turns/*/display_messages.json
    Fallbacks:
    - per_role_output.json
    - merged_text.txt
    """
    turns = _list_turn_dirs(sub_base)
    messages: List[Dict] = []

    for d in turns:
        display_path = os.path.join(d, "display_messages.json")
        if os.path.exists(display_path):
            payload = _read_json(display_path, default={})
            msg_list = payload.get("messages", [])
            if isinstance(msg_list, list):
                for m in msg_list:
                    if not isinstance(m, dict):
                        continue
                    messages.append({
                        "speaker": m.get("speaker", ""),
                        "timestamp": m.get("timestamp", ""),
                        "stage_direction": m.get("stage_direction", ""),
                        "bubble_text": m.get("bubble_text", "")
                    })
            continue

        per_path = os.path.join(d, "per_role_output.json")
        if os.path.exists(per_path):
            per = _read_json(per_path, default={})
            if isinstance(per, dict):
                for speaker, obj in per.items():
                    if not isinstance(obj, dict):
                        continue
                    display = obj.get("display", {}) if isinstance(obj.get("display", {}), dict) else {}
                    stage_direction = display.get("stage_direction") or obj.get("stage_direction_display") or obj.get("stage_direction") or ""
                    bubble_text = display.get("bubble_text") or obj.get("bubble_text") or obj.get("expanded") or ""
                    timestamp = display.get("timestamp", "")
                    messages.append({
                        "speaker": speaker,
                        "timestamp": timestamp,
                        "stage_direction": stage_direction,
                        "bubble_text": bubble_text
                    })
            continue

        merged_path = os.path.join(d, "merged_text.txt")
        if os.path.exists(merged_path):
            text = _read_text(merged_path).strip()
            if text:
                messages.append({
                    "speaker": "Scene",
                    "timestamp": "",
                    "stage_direction": "",
                    "bubble_text": text
                })

    return messages


def _messages_to_prompt_text(messages: List[Dict], limit: int = 30) -> str:
    trimmed = messages[-limit:]
    blocks = []

    for m in trimmed:
        speaker = m.get("speaker", "").strip() or "Unknown"
        timestamp = m.get("timestamp", "").strip()
        stage = m.get("stage_direction", "").strip()
        bubble = m.get("bubble_text", "").strip()

        piece = [f"[{speaker}]"]
        if timestamp:
            piece.append(f"time={timestamp}")
        if stage:
            piece.append(f"action={stage}")
        if bubble:
            piece.append(f"speech={bubble}")

        blocks.append(" | ".join(piece))

    return "\n".join(blocks)


# ---------- finalize prompt ----------
def _build_finalize_prompt(
    scene_state: Dict,
    sub_brief: Dict,
    global_mem: Dict,
    agent_cards: Dict,
    agent_mems: Dict,
    display_messages: List[Dict],
    target_words: int = 700,
    style: str = "dialogue_forward_close_third"
):
    system_prompt = (
        "You are rewriting a sequence of scene beats into one polished English story scene.\n"
        "Output STRICT JSON only.\n\n"

        "Return exactly:\n"
        "{"
        "  \"scene_title\": \"a short title\","
        "  \"story\": \"the final story scene text\""
        "}\n\n"

        "CRITICAL RULES:\n"
        "- This is NOT a summary.\n"
        "- This is NOT a transcript.\n"
        "- Rewrite the material into a natural story scene.\n"
        "- Stay close to what actually happened in the scene messages.\n"
        "- Do NOT invent major new plot events.\n"
        "- Do NOT let episode-level material dominate the local scene.\n"
        "- The subepisode scene and scene messages are the main sources of truth.\n\n"

        "BALANCE RULES:\n"
        "- The scene should feel like real fiction, not a chat log.\n"
        "- But it must remain interaction-driven.\n"
        "- Rough target balance: about 60% dialogue/reaction and 40% connective narration/action.\n"
        "- Use narration only to clarify movement, silence, pressure, interruption, and visible emotional shifts.\n"
        "- Keep prose lean and sharp.\n"
        "- Prefer spoken conflict, hesitation, interruption, and subtext over explanation.\n"
        "- Characters should reveal emotion through voice, timing, gesture, and choice, not blunt self-analysis.\n\n"

        "STYLE RULES:\n"
        "- Keep the scene unfolding in real time.\n"
        "- Distinct voices for each character.\n"
        "- Avoid purple prose.\n"
        "- Avoid generic fantasy narration cliches.\n"
        "- Avoid repetitive structure like 'X did Y. Z replied.' over and over.\n"
        "- Do not over-explain background.\n"
        "- Do not neatly resolve all tension.\n"
        "- End on a live tension, unstable pause, or meaningful shift.\n\n"

        f"- Target length: about {target_words} words.\n"
        f"- Style hint: {style}."
    )

    global_memory_payload = {
        "story_summary": global_mem.get("story_summary", ""),
        "interaction_goal": global_mem.get("interaction_goal", ""),
        "active_tensions": global_mem.get("active_tensions", []),
        "facts": global_mem.get("facts", [])[-12:]
    }

    user_prompt = (
        "[Weak Episode Context]\n"
        f"{json.dumps(scene_state, ensure_ascii=False)}\n\n"

        "[Subepisode Brief]\n"
        f"{json.dumps(sub_brief, ensure_ascii=False)}\n\n"

        "[Global Memory]\n"
        f"{json.dumps(global_memory_payload, ensure_ascii=False)}\n\n"

        "[Agent Cards]\n"
        f"{json.dumps(agent_cards, ensure_ascii=False)}\n\n"

        "[Agent Memories]\n"
        f"{json.dumps(agent_mems, ensure_ascii=False)}\n\n"

        "[Scene Messages]\n"
        f"{_messages_to_prompt_text(display_messages, limit=36)}\n\n"

        "Rewrite this into a clean, alive, dialogue-forward scene.\n"
        "Do not simply preserve the original message order line by line.\n"
        "Do not flatten it into summary."
    )

    return system_prompt, user_prompt


# ---------- main finalize ----------
def finalize_subepisode_story_only(
    saga_id: str,
    episode_id: str,
    subepisode_id: str,
    target_words: int = 700,
    style: str = "dialogue_forward_close_third"
) -> Dict:
    """
    Finalize a subepisode into one polished English scene.
    Compatible with existing app endpoint and storage layout.
    """
    sub_base = _sub_base(saga_id, episode_id, subepisode_id)
    if not os.path.isdir(sub_base):
        raise RuntimeError("Subepisode not found.")

    scene_state = _load_episode_scene_state(saga_id, episode_id)
    sub_brief = _read_json(os.path.join(sub_base, "init", "director.json"), default={})
    global_mem = _read_json(os.path.join(sub_base, "memory", "global.json"), default={})
    agent_cards = _snapshot_agents(sub_base)
    agent_mems = _snapshot_agent_memories(sub_base, tail=6)
    display_messages = _collect_display_messages(sub_base)

    if not display_messages:
        raise RuntimeError("No scene messages found for this subepisode.")

    sys_p, usr_p = _build_finalize_prompt(
        scene_state=scene_state,
        sub_brief=sub_brief,
        global_mem=global_mem,
        agent_cards=agent_cards,
        agent_mems=agent_mems,
        display_messages=display_messages,
        target_words=target_words,
        style=style
    )

    out = call_single_json(sys_p, usr_p, max_tokens=2600)
    story_text = (out or {}).get("story", "").strip()
    scene_title = (out or {}).get("scene_title", "").strip()

    if not story_text:
        raise RuntimeError("Finalization returned empty story text.")

    final_dir = os.path.join(sub_base, "final")
    os.makedirs(final_dir, exist_ok=True)

    story_path = os.path.join(final_dir, "story.txt")
    with open(story_path, "w", encoding="utf-8") as f:
        f.write(story_text)

    context_snapshot = {
        "scene_title": scene_title,
        "target_words": target_words,
        "style": style,
        "message_count": len(display_messages),
        "scene_state": scene_state,
        "sub_brief": sub_brief,
        "global_memory_tail": {
            "facts": global_mem.get("facts", [])[-12:],
            "active_tensions": global_mem.get("active_tensions", [])
        },
        "characters": list(agent_cards.keys()),
        "generated_at": datetime.utcnow().isoformat() + "Z"
    }
    _write_json(os.path.join(final_dir, "context_snapshot.json"), context_snapshot)

    rel_story = os.path.relpath(story_path, SESS_ROOT)

    return {
        "story": story_text,
        "scene_title": scene_title,
        "turn_count": len(_list_turn_dirs(sub_base)),
        "message_count": len(display_messages),
        "final_paths": {
            "story_txt": story_path,
            "story_relpath": rel_story,
            "context_snapshot": os.path.join(final_dir, "context_snapshot.json")
        },
        "note": "finalized from scene messages and local scene memory"
    }


# ---------- memory update ----------
def update_memory_from_turns(
    saga_id: str,
    episode_id: str,
    subepisode_id: str
) -> Dict:
    """
    Lightweight memory update after finalization.
    Keeps compatibility with existing endpoint.
    Important: store continuity facts, not a heavy literary summary.
    """
    sub_base = _sub_base(saga_id, episode_id, subepisode_id)
    if not os.path.isdir(sub_base):
        raise RuntimeError("Subepisode not found.")

    gmem_path = os.path.join(sub_base, "memory", "global.json")
    gmem = _read_json(gmem_path, default={"world_state": {}, "facts": []})

    story_txt = _read_text(os.path.join(sub_base, "final", "story.txt")).strip()
    turns = _list_turn_dirs(sub_base)
    display_messages = _collect_display_messages(sub_base)

    gmem["finished"] = True
    gmem["turn_count"] = len(turns)
    gmem["message_count"] = len(display_messages)
    gmem["last_updated"] = datetime.utcnow().isoformat() + "Z"

    # keep a very short continuity summary only
    if story_txt:
        gmem["story_summary"] = story_txt[:220]

    # store recent concrete message facts, not the whole literary rewrite
    recent_facts = []
    for m in display_messages[-12:]:
        speaker = (m.get("speaker") or "").strip()
        bubble = (m.get("bubble_text") or "").strip()
        if speaker and bubble:
            recent_facts.append(f"[{speaker}] {bubble[:120]}")

    facts = gmem.get("facts", [])
    if not isinstance(facts, list):
        facts = []
    facts.extend(recent_facts)
    gmem["facts"] = facts[-40:]

    _write_json(gmem_path, gmem)

    # update each agent memory minimally
    agent_cards = _snapshot_agents(sub_base)
    mems_dir = os.path.join(sub_base, "memory", "agents")
    if os.path.isdir(mems_dir):
        for name in agent_cards.keys():
            mem_path = os.path.join(mems_dir, f"{name}.memory.json")
            mem = _read_json(mem_path, default={})

            mem["last_updated"] = datetime.utcnow().isoformat() + "Z"
            mem["finished_subepisode"] = True

            stm = mem.get("short_term_memory", [])
            if not isinstance(stm, list):
                stm = []

            # only keep a tiny completion marker, not the whole rewritten scene
            stm.append(f"[Subepisode finished] {subepisode_id}")
            mem["short_term_memory"] = stm[-20:]

            _write_json(mem_path, mem)

    snapshot = {
        "updated": True,
        "turn_count": len(turns),
        "message_count": len(display_messages),
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }
    _write_json(os.path.join(sub_base, "final", "turn_updates_snapshot.json"), snapshot)

    return {
        "updated": True,
        "memory_path": gmem_path,
        "memory_relpath": os.path.relpath(gmem_path, SESS_ROOT),
        "turn_count": len(turns),
        "message_count": len(display_messages),
        "paths": {
            "global_mem": gmem_path,
            "turn_updates_snapshot": os.path.join(sub_base, "final", "turn_updates_snapshot.json")
        }
    }
