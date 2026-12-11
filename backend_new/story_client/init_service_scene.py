import os
import json
import uuid
from datetime import datetime
from typing import Dict, List, Tuple

# ==== Configurable root directory ====
SESS_ROOT = os.path.abspath(
    os.getenv("SAGA_ROOT", os.path.join(os.path.dirname(__file__), "..", "sagas"))
)

# ==== External dependencies ====
from neo4j_client import utils

try:
    from gpt_client.llm_client import call_single_json
except Exception:
    from openai import OpenAI

    _client = OpenAI(api_key="", base_url="https://api.deepseek.com/v1")

    def call_single_json(system_prompt: str, user_prompt: str, max_tokens: int = 2000) -> dict:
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


# ---------- 1) Helper: compact OC info for director ----------
def _compact_oc_for_director(oc: Dict) -> Dict:
    return {
        "name": oc.get("name", ""),
        "appearance": oc.get("appearance", ""),
        "ability": oc.get("ability", ""),
        "personality": oc.get("personality", "")
    }


# ---------- 2) Build director prompts (WEAK episode guidance only) ----------
def build_director_prompts(
    outline: str,
    oc_info_list: List[Dict],
    chapter_time: str = "",
    chapter_place: str = "",
    opening_situation: str = ""
) -> Tuple[str, str]:
    compact_ocs = [_compact_oc_for_director(oc) for oc in oc_info_list]
    oc_names = [oc.get("name", "") for oc in oc_info_list]

    system_prompt = (
        "You are a high-level episode planner for an English, dialogue-driven story.\n"
        "Output STRICT JSON only. No explanations. No markdown.\n\n"

        "Your role is to provide LIGHT narrative direction for the episode.\n"
        "You are NOT allowed to design a concrete scene.\n"
        "You are NOT allowed to decide exact locations, exact actions, or a full opening setup.\n"
        "You are NOT allowed to heavily constrain later subepisodes.\n\n"

        "Return exactly this structure:\n"
        "{"
        "  \"episode_intent\": \"1-2 concise sentences describing the broad narrative direction of this episode\","
        "  \"character_dynamics\": [\"2 to 4 short relationship or tension directions that may develop\"],"
        "  \"tone\": \"a short tone hint\","
        "  \"soft_constraints\": [\"0 to 3 light boundaries or priorities for this episode\"]"
        "}\n\n"

        "Hard rules:\n"
        "- English only.\n"
        "- Keep everything abstract and light.\n"
        "- No scene description.\n"
        "- No physical blocking.\n"
        "- No exact timeline.\n"
        "- No concrete environment narration.\n"
        "- No lore dump.\n"
        "- No RPG stats, inventories, weapons lists, or game systems.\n"
        "- character_dynamics must be short and interaction-oriented.\n"
        "- soft_constraints must remain optional and non-binding.\n"
    )

    user_prompt = (
        "[Episode Outline]\n"
        f"{outline.strip()}\n\n"
        "[Selected Characters]\n"
        f"{json.dumps(compact_ocs, ensure_ascii=False)}\n\n"
        "[Selected Character Names]\n"
        f"{json.dumps(oc_names, ensure_ascii=False)}\n\n"
        "[Optional Background Time]\n"
        f"{chapter_time.strip()}\n\n"
        "[Optional Background Place]\n"
        f"{chapter_place.strip()}\n\n"
        "[Optional Background Situation]\n"
        f"{opening_situation.strip()}\n\n"
        "Provide only a loose episode direction. Keep it light."
    )

    return system_prompt, user_prompt


# ---------- 3) Validate director output ----------
def validate_director_output(d: dict, selected_names: List[str]) -> Tuple[bool, str]:
    try:
        if not isinstance(d, dict):
            return False, "Director output must be a JSON object."

        required = ("episode_intent", "character_dynamics", "tone", "soft_constraints")
        for key in required:
            if key not in d:
                return False, f"Missing field: {key}"

        if not isinstance(d["episode_intent"], str) or not d["episode_intent"].strip():
            return False, "episode_intent must be a non-empty string."

        if not isinstance(d["tone"], str):
            return False, "tone must be a string."

        if not isinstance(d["character_dynamics"], list):
            return False, "character_dynamics must be a list."

        if not isinstance(d["soft_constraints"], list):
            return False, "soft_constraints must be a list."

        for item in d["character_dynamics"]:
            if not isinstance(item, str) or not item.strip():
                return False, "Each character_dynamics item must be a non-empty string."

        for item in d["soft_constraints"]:
            if not isinstance(item, str):
                return False, "Each soft_constraints item must be a string."

        banned_words = {
            "scene_intro",
            "start_state",
            "world_state",
            "per_character_state",
            "location",
            "public_situation",
            "immediate_pressure",
            "visual_mood"
        }

        dumped = json.dumps(d, ensure_ascii=False).lower()
        if any(word.lower() in dumped for word in banned_words):
            return False, "Director output contains scene-level fields that should not exist anymore."

        return True, "ok"

    except Exception as e:
        return False, f"Validation error: {e}"


# ---------- 4) Build agent card ----------
def build_agent_card(oc: Dict, director: Dict) -> Dict:
    dynamics = director.get("character_dynamics", [])
    tone = director.get("tone", "")
    intent = director.get("episode_intent", "")
    soft_constraints = director.get("soft_constraints", [])

    memory_seed: List[str] = []

    if isinstance(intent, str) and intent.strip():
        memory_seed.append(f"Episode Intent: {intent.strip()}")

    if isinstance(tone, str) and tone.strip():
        memory_seed.append(f"Episode Tone: {tone.strip()}")

    if isinstance(dynamics, list):
        for item in dynamics[:3]:
            if isinstance(item, str) and item.strip():
                memory_seed.append(f"Possible Dynamic: {item.strip()}")

    if isinstance(soft_constraints, list):
        for item in soft_constraints[:2]:
            if isinstance(item, str) and item.strip():
                memory_seed.append(f"Soft Constraint: {item.strip()}")

    memory_seed = memory_seed[:8]

    return {
        "agent_id": oc["name"],
        "profile_echo": {
            "name": oc.get("name"),
            "gender": oc.get("gender"),
            "age": oc.get("age"),
            "appearance": oc.get("appearance"),
            "ability": oc.get("ability"),
            "personality": oc.get("personality"),
            "image_path": oc.get("image_path", "")
        },
        "narrative_state": {
            "location": "",
            "objective": "",
            "motivation": "",
            "attitude": "",
            "constraints": [],
            "relationships": {},
            "arc_hint": ""
        },
        "world_context": {
            "episode_intent": intent,
            "tone": tone,
            "character_dynamics": dynamics if isinstance(dynamics, list) else [],
            "soft_constraints": soft_constraints if isinstance(soft_constraints, list) else []
        },
        "memory_seed": memory_seed,
        "short_term_memory": [],
        "long_term_memory": []
    }


# ---------- 5) Episode ids / filesystem ----------
def _episode_ids(episode_title: str) -> Tuple[str, str]:
    ep_id = datetime.utcnow().strftime("%Y%m%d") + "-" + uuid.uuid4().hex[:6]
    safe_title = "".join(
        c for c in episode_title if c.isalnum() or c in (" ", "-", "_")
    ).strip().replace(" ", "_") or "untitled"
    return ep_id, safe_title


def _ensure_dirs(saga_id: str, ep_id: str) -> str:
    base = os.path.join(SESS_ROOT, saga_id, "episodes", ep_id)
    for sub in ("init", "init/agents", "memory", "memory/agents", "turns", "final"):
        os.makedirs(os.path.join(base, sub), exist_ok=True)
    return base


def _write_json(path: str, data: dict):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# ---------- 6) Main entry: initialize one episode ----------
def initialize_episode(
    user_id: str,
    saga_id: str,
    episode_title: str,
    world_name: str,
    oc_names: List[str],
    outline: str,
    chapter_time: str = "",
    chapter_place: str = "",
    opening_situation: str = ""
) -> Dict:
    # world becomes optional background storage only
    world_info = utils.load_world_by_name(user_id, world_name) if world_name else {}
    oc_info_list = utils.load_ocs_by_names(user_id, oc_names)

    if not oc_info_list or len(oc_info_list) != len(oc_names):
        raise RuntimeError("Some OCs were not found.")

    # Director = weak episode guidance only
    sys_p, usr_p = build_director_prompts(
        outline=outline,
        oc_info_list=oc_info_list,
        chapter_time=chapter_time,
        chapter_place=chapter_place,
        opening_situation=opening_situation
    )
    director = call_single_json(sys_p, usr_p, max_tokens=1200)

    ok, msg = validate_director_output(director, [o["name"] for o in oc_info_list])
    if not ok:
        raise RuntimeError(f"Director output validation failed: {msg}")

    # Agent cards: no concrete scene state here
    cards = {
        oc["name"]: build_agent_card(oc, director)
        for oc in oc_info_list
    }

    # filesystem
    ep_id, safe_title = _episode_ids(episode_title)
    base = _ensure_dirs(saga_id, ep_id)

    # init/
    _write_json(os.path.join(base, "init", "world.json"), world_info or {})
    _write_json(os.path.join(base, "init", "director.json"), director)
    _write_json(os.path.join(base, "init", "ocs.json"), oc_info_list)
    for name, card in cards.items():
        _write_json(os.path.join(base, "init", "agents", f"{name}.card.json"), card)

    # memory/
    global_mem = {
        "language": "English",
        "world_state": {},  # intentionally weak/empty; subepisode should define the actual scene
        "facts": [],
        "story_summary": director.get("episode_intent", "").strip(),
        "active_hooks": director.get("character_dynamics", []),
        "cast": [oc["name"] for oc in oc_info_list],
        "scene_mode": "weak_episode_guidance",
        "episode_intent": director.get("episode_intent", ""),
        "episode_tone": director.get("tone", ""),
        "episode_soft_constraints": director.get("soft_constraints", []),
        "last_updated": datetime.utcnow().isoformat() + "Z"
    }
    _write_json(os.path.join(base, "memory", "global.json"), global_mem)

    for name, card in cards.items():
        agent_mem = {
            "dialog_history": [],
            "personal_facts": [],
            "unfinished_intents": [],
            "last_state": card["narrative_state"]
        }
        _write_json(os.path.join(base, "memory", "agents", f"{name}.memory.json"), agent_mem)

    # response
    return {
        "saga_id": saga_id,
        "episode_id": ep_id,
        "episode_title": episode_title,
        "paths": {"base": base},
        "episode_intent": director.get("episode_intent", ""),
        "character_dynamics": director.get("character_dynamics", []),
        "tone": director.get("tone", ""),
        "soft_constraints": director.get("soft_constraints", []),
        "agents": {
            k: {
                "agent_id": v["agent_id"],
                "memory_seed": v["memory_seed"]
            }
            for k, v in cards.items()
        }
    }
