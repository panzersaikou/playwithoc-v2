import os
import json
import uuid
from datetime import datetime
from typing import Dict, List, Tuple

# ==== 可配置根目录 ====
SESS_ROOT = "./sagas"  # 建议放到你的 config 里

# ==== 外部依赖（你已有） ====
# utils: 提供 load_world_by_name / load_ocs_by_names
# call_single_json: DeepSeek JSON 输出
from neo4j_client import utils
try:
    from gpt_client.llm_client import call_single_json  # 你之前的 JSON 调用
except Exception:
    from openai import OpenAI
    _client = OpenAI(api_key="", base_url="https://api.deepseek.com/v1")
    def call_single_json(system_prompt: str, user_prompt: str, max_tokens: int = 2000) -> dict:
        resp = _client.chat.completions.create(
            model="deepseek-chat",
            messages=[{"role":"system","content":system_prompt},
                      {"role":"user","content":user_prompt}],
            response_format={'type': 'json_object'},
            max_tokens=max_tokens
        )
        return json.loads(resp.choices[0].message.content)

# ---------- 1) 构造导演初始化 Prompt ----------
def build_director_prompts(outline: str, world_info: dict, oc_info_list: list[dict]) -> Tuple[str, str]:
    system_prompt = (
        "You are a story director. Only output a strict JSON object.\n"
        "Focus on character interactions and dialogue potential.\n"
        "Do NOT include numeric RPG stats (hp/mana/weapon/etc.).\n"
        "Structure MUST EXACTLY match:\n"
        "{"
        "  \"world_init\": \"<=200 words, set tone, environment, time of day\","
        "  \"hooks\": [\"2-3 conflict or plot hooks relevant to dialogue\"],"
        "  \"start_state\": {"
        "    \"world_state\": {\"time\":\"\",\"weather\":\"\",\"key_locations\":[],"
        "                     \"tension_level\":\"\",\"tone\":\"\",\"visual_mood\":\"\"},"
        "    \"per_character_state\": {"
        "      \"<OC_NAME>\": {\"location\":\"\",\"objective\":\"\",\"motivation\":\"\","
        "                        \"attitude\":\"\",\"constraints\":[],"
        "                        \"relationships\": {\"<OTHER_OC>\":\"\"},"
        "                        \"arc_hint\":\"\"}"
        "    }"
        "  }"
        "}"
    )
    user_prompt = (
        "【outline】\n" + outline.strip() + "\n\n"
        "【world_state】(json)\n" + json.dumps(world_info, ensure_ascii=False) + "\n\n"
        "【chosen OC】(json数组)\n" + json.dumps(oc_info_list, ensure_ascii=False) + "\n\n"
        " please output single json entity based on infor above"
    )
    return system_prompt, user_prompt

# ---------- 2) 轻量校验导演输出 ----------
def validate_director_output(d: dict, selected_names: List[str]) -> Tuple[bool, str]:
    try:
        for k in ("world_init", "hooks", "start_state"):
            if k not in d: return False, f"缺少字段:{k}"
        if not isinstance(d["hooks"], list) or len(d["hooks"]) == 0:
            return False, "hooks需为非空数组"

        ss = d["start_state"]
        if "world_state" not in ss or "per_character_state" not in ss:
            return False, "start_state缺少world_state或per_character_state"
        ws = ss["world_state"]
        for f in ("time","weather","key_locations","tension_level","tone","visual_mood"):
            if f not in ws: return False, f"world_state缺少{f}"
        if not isinstance(ws["key_locations"], list) or not ws["key_locations"]:
            return False, "key_locations需为非空数组"

        pcs = ss["per_character_state"]
        if not isinstance(pcs, dict): return False, "per_character_state需为对象"
        names = set(pcs.keys()); want = set(selected_names)
        if names != want:
            return False, f"角色集合不一致; 缺少:{list(want-names)} 多余:{list(names-want)}"

        banned = {"hp","mana","inventory","weapon","weapons","ammo","damage","armor"}
        for n in selected_names:
            st = pcs[n]
            for req in ("location","objective","motivation","attitude","constraints","relationships","arc_hint"):
                if req not in st: return False, f"{n}缺少字段:{req}"
            if any(k in st for k in banned):
                return False, f"{n}出现数值化字段，请移除"
        return True, "ok"
    except Exception as e:
        return False, f"校验异常:{e}"


def build_agent_card(oc: Dict, pc_state: Dict, world_state: Dict, hooks: List[str]) -> Dict:
    # memory_seed（固定核心信息）
    memory_seed = []
    for h in hooks[:3]:
        if isinstance(h, str) and h.strip():
            memory_seed.append(f"Hook: {h}")
    if pc_state.get("objective"):
        memory_seed.append(f"Objective: {pc_state['objective']}")
    if pc_state.get("location"):
        memory_seed.append(f"Location: {pc_state['location']}")
    memory_seed = memory_seed[:6]

    return {
        "agent_id": oc["name"],
        "profile_echo": {
            "name": oc.get("name"), "gender": oc.get("gender"), "age": oc.get("age"),
            "appearance": oc.get("appearance"), "ability": oc.get("ability"),
            "personality": oc.get("personality"), "image_path": oc.get("image_path", "")
        },
        "narrative_state": {
            "location": pc_state.get("location", ""),
            "objective": pc_state.get("objective", ""),
            "motivation": pc_state.get("motivation", ""),
            "attitude": pc_state.get("attitude", ""),
            "constraints": pc_state.get("constraints", []) if isinstance(pc_state.get("constraints", []), list) else [],
            "relationships": pc_state.get("relationships", {}) if isinstance(pc_state.get("relationships", {}), dict) else {},
            "arc_hint": pc_state.get("arc_hint", "")
        },
        "world_context": {
            "time": world_state.get("time", ""),
            "weather": world_state.get("weather", ""),
            "key_locations": world_state.get("key_locations", []),
            "tension_level": world_state.get("tension_level", ""),
            "tone": world_state.get("tone", ""),
            "visual_mood": world_state.get("visual_mood", "")
        },

        # 🔹 三层记忆
        "memory_seed": memory_seed,          # 固定核心信息（永远注入）
        "short_term_memory": [],            # 本 Episode 的对话/行动片段（初始化为空）
        "long_term_memory": []              # 从存储加载的跨章摘要（初始化主流程里填充）
    }


# ---------- 4) 目录与落盘 ----------
def _episode_ids(episode_title: str) -> Tuple[str, str]:
    ep_id = datetime.utcnow().strftime("%Y%m%d") + "-" + uuid.uuid4().hex[:6]
    safe_title = "".join(c for c in episode_title if c.isalnum() or c in (" ","-","_")).strip().replace(" ","_") or "untitled"
    return ep_id, safe_title

def _ensure_dirs(saga_id: str, ep_id: str):
    base = os.path.join(SESS_ROOT, saga_id, "episodes", ep_id)
    for sub in ("init", "init/agents", "memory", "memory/agents", "turns", "final"):
        os.makedirs(os.path.join(base, sub), exist_ok=True)
    return base

def _write_json(path: str, data: dict):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# ---------- 5) 主入口：初始化一个 Episode ----------
def initialize_episode(
    user_id: str,
    saga_id: str,
    episode_title: str,
    world_name: str,
    oc_names: List[str],
    outline: str
) -> Dict:
    # 读取世界与OC
    world_info = utils.load_world_by_name(user_id, world_name)
    oc_info_list = utils.load_ocs_by_names(user_id, oc_names)
    if not world_info: raise RuntimeError("世界不存在/读取失败")
    if not oc_info_list or len(oc_info_list) != len(oc_names): raise RuntimeError("部分OC不存在")

    # 导演初始化
    sys_p, usr_p = build_director_prompts(outline, world_info, oc_info_list)
    director = call_single_json(sys_p, usr_p, max_tokens=2200)
    ok, msg = validate_director_output(director, [o["name"] for o in oc_info_list])
    if not ok: raise RuntimeError(f"导演输出校验失败: {msg}")

    # 生成 Agent Cards
    ws = director["start_state"]["world_state"]
    pcs = director["start_state"]["per_character_state"]
    cards = { oc["name"]: build_agent_card(oc, pcs[oc["name"]], ws, director.get("hooks",[])) for oc in oc_info_list }

    # 目录与落盘
    ep_id, safe_title = _episode_ids(episode_title)
    base = _ensure_dirs(saga_id, ep_id)

    # init/
    _write_json(os.path.join(base, "init", "world.json"), world_info)
    _write_json(os.path.join(base, "init", "director.json"), director)
    _write_json(os.path.join(base, "init", "ocs.json"), oc_info_list)
    for name, card in cards.items():
        _write_json(os.path.join(base, "init", "agents", f"{name}.card.json"), card)

    # memory/（全局与每角的初始记忆）
    global_mem = {
        "world_state": ws,
        "facts": [],
        "story_summary": f"序章：{director['world_init']}".strip()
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

    # 返回概览
    return {
        "saga_id": saga_id,
        "episode_id": ep_id,
        "episode_title": episode_title,
        "paths": { "base": base },
        "world_init": director["world_init"],
        "hooks": director["hooks"],
        "world_state": ws,
        "per_character_state": pcs,
        "agents": { k: {"agent_id": v["agent_id"], "memory_seed": v["memory_seed"]} for k,v in cards.items() }
    }
