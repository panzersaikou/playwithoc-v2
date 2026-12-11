import os
import json
import uuid
from datetime import datetime
from typing import List, Dict

try:
    from gpt_client.llm_client import call_single_json
except Exception:
    from openai import OpenAI

    _client = OpenAI(api_key="", base_url="https://api.deepseek.com/v1")

    def call_single_json(system_prompt: str, user_prompt: str, max_tokens: int = 1200) -> dict:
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
def _write_json(path: str, data: dict):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _read_json(path: str, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default if default is not None else {}


# ---------- 1) Subepisode prompt（核心改造） ----------
def _build_subepisode_brief_prompt(
    description: str,
    selected_characters: List[str],
    parent_global_mem: Dict
):
    system_prompt = (
        "You are designing a SMALL, SELF-CONTAINED scene for an English, dialogue-driven story.\n"
        "Output STRICT JSON only.\n\n"

        "This scene must stand on its own.\n"
        "Episode-level context is only weak background and MUST NOT dominate.\n\n"

        "Focus on:\n"
        "- concrete situation\n"
        "- physical environment\n"
        "- immediate interaction\n"
        "- playable tension\n\n"

        "Return exactly this JSON structure:\n"
        "{"
        "  \"scene\": \"2-4 concise sentences describing the physical situation and what is happening\","
        "  \"goal\": \"one short sentence describing what interaction should happen\","
        "  \"tension\": [\"2 to 4 concrete actionable conflicts\"],"
        "  \"entry_point\": \"one short sentence describing how the scene begins physically\""
        "}\n\n"

        "Rules:\n"
        "- English only.\n"
        "- Must be concrete (place, situation, interaction).\n"
        "- Must be playable in dialogue.\n"
        "- Avoid abstract storytelling language.\n"
        "- No lore dump.\n"
        "- No generic emotional filler.\n"
        "- tension must be directly actionable.\n"
    )

    # ⚠️ episode 只保留“弱提示”
    weak_episode_guidance = {
        "episode_intent": parent_global_mem.get("episode_intent", ""),
        "episode_tone": parent_global_mem.get("episode_tone", ""),
        "character_dynamics": parent_global_mem.get("active_hooks", [])[-3:],
        "soft_constraints": parent_global_mem.get("episode_soft_constraints", [])
    }

    user_prompt = (
        "[Subepisode Request]\n"
        f"{description.strip()}\n\n"

        "[Selected Characters]\n"
        f"{json.dumps(selected_characters, ensure_ascii=False)}\n\n"

        "[Weak Episode Guidance]\n"
        f"{json.dumps(weak_episode_guidance, ensure_ascii=False)}\n\n"

        "Build a concrete, dialogue-playable scene."
    )

    return system_prompt, user_prompt


# ---------- 2) Initialize subepisode ----------
def initialize_sub_episode(
    saga_id: str,
    parent_episode_id: str,
    description: str,
    selected_characters: List[str]
) -> Dict:

    base = os.path.join(SESS_ROOT, saga_id, "episodes", parent_episode_id)
    if not os.path.isdir(base):
        raise RuntimeError("Parent episode not found. Run episode init first.")

    sub_id = str(uuid.uuid4())[:8]
    sub_base = os.path.join(base, "subepisodes", sub_id)

    # 读取 episode memory（仅弱参考）
    parent_global_mem = _read_json(
        os.path.join(base, "memory", "global.json"),
        default={}
    )

    # ===== 生成 subepisode scene =====
    sys_p, usr_p = _build_subepisode_brief_prompt(
        description=description,
        selected_characters=selected_characters,
        parent_global_mem=parent_global_mem
    )

    try:
        brief = call_single_json(sys_p, usr_p, max_tokens=900)
    except Exception as e:
        brief = {
            "scene": description.strip(),
            "goal": "",
            "tension": [],
            "entry_point": "",
            "error": str(e)
        }

    # ===== 兜底 =====
    if not isinstance(brief.get("scene"), str):
        brief["scene"] = description.strip()

    if not isinstance(brief.get("goal"), str):
        brief["goal"] = ""

    if not isinstance(brief.get("tension"), list):
        brief["tension"] = []

    if not isinstance(brief.get("entry_point"), str):
        brief["entry_point"] = ""

    # ===== metadata =====
    brief["user_description"] = description
    brief["timestamp"] = datetime.utcnow().isoformat() + "Z"
    brief["language"] = "English"

    # ===== copy agents =====
    parent_cards = os.path.join(base, "init", "agents")
    parent_mems = os.path.join(base, "memory", "agents")

    cards_out = os.path.join(sub_base, "init", "agents")
    mems_out = os.path.join(sub_base, "memory", "agents")

    os.makedirs(cards_out, exist_ok=True)
    os.makedirs(mems_out, exist_ok=True)

    selected = []

    for name in selected_characters:
        card_path = os.path.join(parent_cards, f"{name}.card.json")
        mem_path = os.path.join(parent_mems, f"{name}.memory.json")

        if os.path.exists(card_path):
            with open(card_path, "r", encoding="utf-8") as f:
                card = json.load(f)
            _write_json(os.path.join(cards_out, f"{name}.card.json"), card)
            selected.append(name)

        if os.path.exists(mem_path):
            with open(mem_path, "r", encoding="utf-8") as f:
                mem = json.load(f)
            _write_json(os.path.join(mems_out, f"{name}.memory.json"), mem)

    # ===== global memory（scene 核心）=====
    global_mem = {
        "language": "English",

        # 🔥 scene核心
        "world_state": {
            "scene": brief.get("scene", ""),
            "entry_point": brief.get("entry_point", "")
        },

        "facts": [],
        "short_term_memory": [],

        # 🔥 控制 turn 行为
        "interaction_goal": brief.get("goal", ""),
        "active_tensions": brief.get("tension", []),

        "scene_mode": "subepisode_scene_driven",

        # 🔥 弱 episode 信息（仅保留，不主导）
        "episode_intent": parent_global_mem.get("episode_intent", ""),
        "episode_tone": parent_global_mem.get("episode_tone", ""),

        "selected_characters": selected,
        "parent_episode_id": parent_episode_id,

        "last_updated": datetime.utcnow().isoformat() + "Z"
    }

    _write_json(os.path.join(sub_base, "memory", "global.json"), global_mem)

    # 存 brief（当作 subepisode director）
    _write_json(os.path.join(sub_base, "init", "director.json"), brief)

    return {
        "subepisode_id": sub_id,
        "summary": brief.get("scene", ""),
        "scene": brief.get("scene", ""),
        "goal": brief.get("goal", ""),
        "tension": brief.get("tension", []),
        "entry_point": brief.get("entry_point", ""),
        "characters": selected
    }
