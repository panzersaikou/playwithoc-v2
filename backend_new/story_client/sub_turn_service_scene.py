import os
import json
import glob
from typing import Dict, List
from datetime import datetime

try:
    from gpt_client.llm_client import call_single_json
except Exception:
    from openai import OpenAI

    _client = OpenAI(api_key="", base_url="https://api.deepseek.com/v1")

    def call_single_json(system_prompt: str, user_prompt: str, max_tokens: int = 600) -> dict:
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


def _read_json(path: str, default=None) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default if default is not None else {}


def _write_json(path: str, data: dict):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _next_turn_index(sub_base: str) -> int:
    turns_dir = os.path.join(sub_base, "turns")
    os.makedirs(turns_dir, exist_ok=True)
    nums = [int(d) for d in os.listdir(turns_dir) if d.isdigit()]
    return (max(nums) + 1) if nums else 1


def _list_subepisode_actors(sub_base: str) -> List[str]:
    pattern = os.path.join(sub_base, "init", "agents", "*.card.json")
    names = []
    for p in glob.glob(pattern):
        fn = os.path.basename(p)
        if fn.endswith(".card.json"):
            names.append(fn[:-10])
    return sorted(names)


def _load_recent_turn_summaries(sub_base: str, limit: int = 3) -> List[str]:
    turns_dir = os.path.join(sub_base, "turns")
    if not os.path.isdir(turns_dir):
        return []

    dirs = sorted(
        [d for d in os.listdir(turns_dir) if d.isdigit()],
        key=lambda x: int(x),
        reverse=True
    )

    out = []
    for d in dirs[:limit]:
        merged = os.path.join(turns_dir, d, "merged_text.txt")
        if os.path.exists(merged):
            with open(merged, "r", encoding="utf-8") as f:
                txt = f.read().strip()
                if txt:
                    out.append(txt)

    return list(reversed(out))


def _compact_recent_memory(agent_mem: Dict, limit: int = 4) -> List[str]:
    stm = agent_mem.get("short_term_memory", [])
    if not isinstance(stm, list):
        return []
    cleaned = [x for x in stm if isinstance(x, str) and x.strip()]
    return cleaned[-limit:]


# ---------- 核心：极简 turn prompt ----------
def _agent_turn_prompts(
    actor_name: str,
    actor_card: Dict,
    actor_mem: Dict,
    global_mem: Dict,
    sub_brief: Dict,
    instruction: str,
    actors_in_scene: List[str],
    recent_turns: List[str]
):
    profile = actor_card.get("profile_echo", {})
    narrative_state = actor_card.get("narrative_state", {})
    recent_memory = _compact_recent_memory(actor_mem, limit=4)

    other_actors = [a for a in actors_in_scene if a != actor_name]

    # 🔥 scene ONLY 来自 subepisode
    scene_text = (
        sub_brief.get("scene")
        or global_mem.get("world_state", {}).get("scene", "")
        or ""
    )

    entry_point = (
        sub_brief.get("entry_point")
        or global_mem.get("world_state", {}).get("entry_point", "")
        or ""
    )

    tensions = sub_brief.get("tension", global_mem.get("active_tensions", []))
    goal = sub_brief.get("goal", global_mem.get("interaction_goal", ""))

    system_prompt = (
        "You are writing ONE short scene beat for a character in a dialogue-driven story.\n"
        "Output STRICT JSON only.\n\n"

        "Return exactly:\n"
        "{"
        "  \"stage_direction\": \"a short physical action line, present tense, 4-10 words\","
        "  \"bubble_text\": \"1-3 natural English sentences; include spoken dialogue when appropriate\","
        "  \"state_delta\": {"
        "    \"location\": \"optional string\","
        "    \"relationship_updates\": {\"<Other>\": \"optional change\"},"
        "    \"personal_facts\": [\"only concrete new facts or decisions\"]"
        "  }"
        "}\n\n"

        "Rules:\n"
        "- Stay in character.\n"
        "- Focus ONLY on the current moment.\n"
        "- Do NOT summarize the scene.\n"
        "- Do NOT narrate the whole situation.\n"
        "- React to the instruction and current tension.\n"
        "- Keep it short, direct, and playable.\n"
        "- Prefer interaction over narration.\n"
        "- Avoid abstract or philosophical lines.\n"
    )

    user_prompt = (
        f"[Actor]\n{actor_name}\n\n"
        f"[Instruction]\n{instruction}\n\n"

        f"[Scene]\n{scene_text}\n\n"
        f"[Entry Point]\n{entry_point}\n\n"

        f"[Goal]\n{goal}\n\n"
        f"[Tension]\n{json.dumps(tensions, ensure_ascii=False)}\n\n"

        f"[Other Characters]\n{json.dumps(other_actors, ensure_ascii=False)}\n\n"

        f"[Character Profile]\n{json.dumps(profile, ensure_ascii=False)}\n\n"
        f"[Current State]\n{json.dumps(narrative_state, ensure_ascii=False)}\n\n"

        f"[Recent Memory]\n{json.dumps(recent_memory, ensure_ascii=False)}\n\n"
        f"[Recent Dialogue]\n{json.dumps(recent_turns[-3:], ensure_ascii=False)}"
    )

    return system_prompt, user_prompt


# ---------- 执行 turn ----------
def run_sub_constrained_turn(
    saga_id: str,
    episode_id: str,
    sub_id: str,
    instruction: str,
    selected_actors: List[str] = None
):
    sub_base = _sub_base(saga_id, episode_id, sub_id)
    if not os.path.isdir(sub_base):
        raise RuntimeError("Subepisode not found. Initialize subepisode first.")

    global_mem = _read_json(os.path.join(sub_base, "memory", "global.json"), {})
    sub_brief = _read_json(os.path.join(sub_base, "init", "director.json"), {})

    available_actors = _list_subepisode_actors(sub_base)
    actors = selected_actors or available_actors
    unknown_actors = sorted(set(actors) - set(available_actors))
    if unknown_actors:
        raise ValueError(f"Unknown actors: {', '.join(unknown_actors)}")
    if not actors:
        raise ValueError("At least one actor is required.")

    recent_turns = _load_recent_turn_summaries(sub_base)

    turn_idx = _next_turn_index(sub_base)
    turn_dir = os.path.join(sub_base, "turns", str(turn_idx))
    os.makedirs(turn_dir, exist_ok=True)

    per_role_output = {}

    for actor in actors:
        card = _read_json(os.path.join(sub_base, "init", "agents", f"{actor}.card.json"), {})
        mem = _read_json(os.path.join(sub_base, "memory", "agents", f"{actor}.memory.json"), {})

        sys_p, usr_p = _agent_turn_prompts(
            actor, card, mem, global_mem, sub_brief,
            instruction, actors, recent_turns
        )

        try:
            out = call_single_json(sys_p, usr_p, max_tokens=400)
        except Exception:
            out = {
                "stage_direction": f"{actor} pauses briefly",
                "bubble_text": f"\"We should decide what to do next,\" {actor} says.",
                "state_delta": {}
            }

        per_role_output[actor] = out

    _write_json(os.path.join(turn_dir, "per_role_output.json"), per_role_output)
    display_messages = []
    merged_lines = []
    timestamp = datetime.utcnow().isoformat() + "Z"
    for actor, out in per_role_output.items():
        stage_direction = str(out.get("stage_direction", "")).strip()
        bubble_text = str(out.get("bubble_text", "")).strip()
        display_messages.append({
            "speaker": actor,
            "timestamp": timestamp,
            "stage_direction": stage_direction,
            "bubble_text": bubble_text
        })
        action = f"*{stage_direction}*" if stage_direction else ""
        merged_lines.append(f"{actor}: {action} {bubble_text}".strip())

    merged_text = "\n".join(merged_lines)
    _write_json(
        os.path.join(turn_dir, "display_messages.json"),
        {"messages": display_messages}
    )
    with open(os.path.join(turn_dir, "merged_text.txt"), "w", encoding="utf-8") as f:
        f.write(merged_text)

    return {
        "turn": turn_idx,
        "actors": actors,
        "instruction": instruction,
        "merged_text": merged_text,
        "expansions": per_role_output,
        "messages": display_messages,
        "output_path": turn_dir
    }


# # ---------- suggestion ----------
# def suggest_next_instruction(
#     saga_id: str,
#     episode_id: str,
#     sub_id: str
# ):
#     sub_base = _sub_base(saga_id, episode_id, sub_id)
#     global_mem = _read_json(os.path.join(sub_base, "memory", "global.json"), {})

#     tensions = global_mem.get("active_tensions", [])

#     if tensions:
#         return f"Push the tension: {tensions[0]}"
#     return "Let one character take initiative."

def suggest_next_instruction(saga_id: str, episode_id: str, sub_id: str):
    sub_base = _sub_base(saga_id, episode_id, sub_id)
    global_mem = _read_json(os.path.join(sub_base, "memory", "global.json"), {})

    tensions = global_mem.get("active_tensions", [])
    actors = _list_subepisode_actors(sub_base)

    if tensions:
        instruction = f"Push the tension: {tensions[0]}"
    else:
        instruction = "Let one character take initiative."

    return {
        "instruction": instruction,
        "actors": actors,
        "note": ""
    }
