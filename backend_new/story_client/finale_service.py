# # story_client/finale_service.py
# # -*- coding: utf-8 -*-
# import os
# import json
# from typing import Dict, List
# from datetime import datetime

# # ===== DeepSeek JSON 调用封装 =====
# try:
#     from gpt_client.llm_client import call_single_json
# except Exception:
#     from openai import OpenAI
#     _client = OpenAI(api_key="", base_url="https://api.deepseek.com/v1")
#     def call_single_json(system_prompt: str, user_prompt: str, max_tokens: int = 1800) -> dict:
#         resp = _client.chat.completions.create(
#             model="deepseek-chat",
#             messages=[
#                 {"role":"system","content":system_prompt},
#                 {"role":"user","content":user_prompt}
#             ],
#             response_format={'type':'json_object'},
#             max_tokens=max_tokens
#         )
#         return json.loads(resp.choices[0].message.content)

# # 读取初始化时的根目录
# from story_client.init_service import SESS_ROOT

# # ===== 基础工具 =====
# def _sub_base(saga_id: str, episode_id: str, sub_id: str) -> str:
#     return os.path.join(SESS_ROOT, saga_id, "episodes", episode_id, "subepisodes", sub_id)

# def _read_json(path: str, default=None):
#     try:
#         with open(path, "r", encoding="utf-8") as f:
#             return json.load(f)
#     except Exception:
#         return default if default is not None else {}

# def _write_json(path: str, data: dict):
#     os.makedirs(os.path.dirname(path), exist_ok=True)
#     with open(path, "w", encoding="utf-8") as f:
#         json.dump(data, f, ensure_ascii=False, indent=2)

# def _read_text(path: str) -> str:
#     try:
#         with open(path, "r", encoding="utf-8") as f:
#             return f.read()
#     except Exception:
#         return ""

# def _list_turns(sub_base: str) -> List[str]:
#     tdir = os.path.join(sub_base, "turns")
#     if not os.path.isdir(tdir):
#         return []
#     nums = sorted([d for d in os.listdir(tdir) if d.isdigit()], key=lambda x: int(x))
#     return [os.path.join(tdir, n) for n in nums]

# def _load_episode_init_world_state(saga_id: str, episode_id: str) -> Dict:
#     ep_base = os.path.join(SESS_ROOT, saga_id, "episodes", episode_id)
#     # 优先用 episode 的 memory/world_state
#     ws = _read_json(os.path.join(ep_base, "memory", "global.json"), {}).get("world_state", {})
#     if ws:
#         return ws
#     # 兜底：用 episode init 的 director.start_state.world_state
#     director = _read_json(os.path.join(ep_base, "init", "director.json"), {})
#     return director.get("start_state", {}).get("world_state", {}) or {}

# def _merge_unique(dst_list: List[str], new_items: List[str]) -> List[str]:
#     """将 new_items 去重追加到 dst_list；保持原有顺序。"""
#     seen = set(dst_list)
#     for it in new_items or []:
#         if isinstance(it, str):
#             it = it.strip()
#             if it and it not in seen:
#                 dst_list.append(it)
#                 seen.add(it)
#     return dst_list

# # ===== 故事生成：素材收集 → 规划 → 成文 =====
# def build_story_materials(saga_id: str, episode_id: str, sub_id: str) -> Dict:
#     """
#     汇总写作所需的全部素材：小导演摘要、世界状态、事实、参与角色卡、以及所有回合 beats。
#     """
#     sub_base = _sub_base(saga_id, episode_id, sub_id)

#     # 小导演摘要 / 子章记忆（facts）
#     sub_dir = _read_json(os.path.join(sub_base, "init", "director.json"), {"summary":"", "themes":[], "tensions":[]})
#     sub_mem = _read_json(os.path.join(sub_base, "memory", "global.json"), {"world_state":{}, "facts":[]})

#     # 父 episode 世界观（优先 memory，其次 init/director.start_state）
#     parent_ws = _load_episode_init_world_state(saga_id, episode_id)

#     # 角色卡（本 subepisode 参与角色）
#     cards_dir = os.path.join(sub_base, "init", "agents")
#     cards = {}
#     if os.path.isdir(cards_dir):
#         for fn in os.listdir(cards_dir):
#             if fn.endswith(".card.json"):
#                 name = fn[:-10]
#                 cards[name] = _read_json(os.path.join(cards_dir, fn), {})

#     # 全部回合 beats（按序）
#     turns = _list_turns(sub_base)
#     beats = []
#     for d in turns:
#         inp = _read_json(os.path.join(d, "input.json"), {})
#         per = _read_json(os.path.join(d, "per_role_output.json"), {})
#         beats.append({
#             "index": int(os.path.basename(d)),
#             "instruction": inp.get("instruction", ""),
#             "responses": { k: (per.get(k, {}).get("expanded", "") or "") for k in per.keys() }
#         })
#     print("build_story_material well")
#     return {
#         "sub_summary": sub_dir,
#         "sub_mem": sub_mem,
#         "parent_world_state": parent_ws,
#         "agent_cards": cards,
#         "beats": beats
#     }

# def plan_chapter(materials: Dict, target_words: int = 800) -> Dict:
#     """
#     第一步：让模型产出结构化写作计划（大纲、母题、节奏、叙述焦点、禁忌）。
#     """
#     sys = (
#         "You are a senior novelist and narrative designer. Output STRICT JSON only.\n"
#         "Return exactly: {\n"
#         "  \"outline\": [\"A concise 4-beat arc: setup, escalation, climax, aftermath\"],\n"
#         "  \"motifs\": [\"imagery/metaphors to recur\"],\n"
#         "  \"pacing\": \"one-line note on rhythm\",\n"
#         "  \"focus\": \"whose lens and how close (e.g., close-third rotating)\",\n"
#         "  \"do_not_do\": [\"hard constraints like no bullet lists, minimal quoted dialogue\"]\n"
#         "}\n"
#         "Constraints: Respect all facts; keep it cinematic; plan for ~" + str(target_words) + " words."
#     )
#     user = [
#         f"【Subepisode Summary】{materials['sub_summary'].get('summary','')}",
#         f"【Themes】{json.dumps(materials['sub_summary'].get('themes',[]), ensure_ascii=False)}",
#         f"【Tensions】{json.dumps(materials['sub_summary'].get('tensions',[]), ensure_ascii=False)}",
#         f"【World State】{json.dumps(materials['parent_world_state'], ensure_ascii=False)}",
#         f"【Facts】{json.dumps(materials['sub_mem'].get('facts', [])[-20:], ensure_ascii=False)}",
#         "【Agent Cards】(names + objectives/locations/personality)",
#     ]
#     cond_cards = {}
#     for n, c in materials["agent_cards"].items():
#         cond_cards[n] = {
#             "location": c.get("narrative_state", {}).get("location", ""),
#             "objective": c.get("narrative_state", {}).get("objective", ""),
#             "personality": c.get("profile_echo", {}).get("personality", ""),
#             "ability": c.get("profile_echo", {}).get("ability", "")
#         }
#     user.append(json.dumps(cond_cards, ensure_ascii=False))
#     user.append("【Beats】(ordered)")
#     for b in materials["beats"]:
#         user.append(json.dumps(b, ensure_ascii=False))
#     out = call_single_json(sys, "\n".join(user), max_tokens=800)
#     print("prepare chapter well")
#     return out or {}

# def write_chapter_from_plan(materials: Dict, plan: Dict, target_words: int = 800, style: str = "third_person_close") -> str:
#     """
#     第二步：基于计划进行高质量成文（非条目、尽量少对话、电影感）。
#     """
#     sys = (
#         "You are a master prose stylist. Output STRICT JSON only.\n"
#         "Return exactly: {\"story\": \"single continuous chapter prose\"}\n"
#         "Style constraints: cinematic, sensory detail, varied sentence length; no bullet lists; "
#         "minimize quoted dialogue (<= 2 very short exchanges if essential); "
#         "close-third narration (" + style + "); "
#         "coherent arc matching outline; respect all given facts; 650-900 words unless otherwise specified."
#     )
#     user_parts = [
#         "【Plan Outline】" + json.dumps(plan, ensure_ascii=False),
#         f"【Target Words】~{target_words}",
#         f"【World State】{json.dumps(materials['parent_world_state'], ensure_ascii=False)}",
#         f"【Subepisode Facts】{json.dumps(materials['sub_mem'].get('facts', [])[-20:], ensure_ascii=False)}",
#         "【Agent Lenses】(what to reflect subtly in narration)",
#     ]
#     lenses = {}
#     for n, c in materials["agent_cards"].items():
#         lenses[n] = {
#             "motivation": c.get("narrative_state", {}).get("motivation", ""),
#             "attitude": c.get("narrative_state", {}).get("attitude", ""),
#             "constraints": c.get("narrative_state", {}).get("constraints", [])
#         }
#     user_parts.append(json.dumps(lenses, ensure_ascii=False))
#     user_parts.append("【Beats to weave】(ordered, no copy-paste; reinterpret smoothly)")
#     for b in materials["beats"]:
#         user_parts.append(json.dumps(b, ensure_ascii=False))

#     out = call_single_json(sys, "\n".join(user_parts), max_tokens=2600)
#     return (out or {}).get("story", "").strip()

# def finalize_subepisode_story_only(
#     saga_id: str,
#     episode_id: str,
#     subepisode_id: str,
#     target_words: int = 800,
#     style: str = "third_person_close"
# ) -> Dict:
#     """
#     只生成“最终故事”（高质量成文），不做记忆写回。
#     落盘：final/story.txt 与 final/plan.json
#     """
#     sub_base = _sub_base(saga_id, episode_id, subepisode_id)
#     if not os.path.isdir(sub_base):
#         raise RuntimeError("Subepisode not found.")

#     materials = build_story_materials(saga_id, episode_id, subepisode_id)
#     plan = plan_chapter(materials, target_words=target_words)
#     story_text = write_chapter_from_plan(materials, plan, target_words=target_words, style=style)

#     os.makedirs(os.path.join(sub_base, "final"), exist_ok=True)
#     with open(os.path.join(sub_base, "final", "story.txt"), "w", encoding="utf-8") as f:
#         f.write(story_text)
#     _write_json(os.path.join(sub_base, "final", "plan.json"), plan)
#     print("generate okey")
#     return {
#         "story": story_text,
#         "turn_count": len(materials["beats"]),
#         "final_paths": {
#             "story_txt": os.path.join(sub_base, "final", "story.txt"),
#             "plan_json": os.path.join(sub_base, "final", "plan.json")
#         }
#     }

# # ===== 记忆更新：仅基于各回合 state_delta（不依赖最终故事） =====
# def _collect_turn_deltas(sub_base: str) -> Dict[str, Dict]:
#     """
#     汇总 subepisode/turns/*/per_role_output.json 的 state_delta，按角色聚合：
#       return:
#       {
#         "<Name>": {
#           "last_location": "若多次更新取最后一次",
#           "personal_facts": ["去重后的汇总"],
#           "relationship_updates": {"<Other>": "最后一次变更的值", ...}
#         },
#         ...
#       }
#     同时返回全局 facts（把个人 facts 前面带 [Name] 作为全局事实追加）。
#     """
#     turns_dir = os.path.join(sub_base, "turns")
#     agg: Dict[str, Dict] = {}
#     global_facts: List[str] = []

#     if not os.path.isdir(turns_dir):
#         return {"per_character": agg, "global_facts": global_facts}

#     turn_dirs = sorted([d for d in os.listdir(turns_dir) if d.isdigit()], key=lambda x: int(x))
#     for d in turn_dirs:
#         per_path = os.path.join(turns_dir, d, "per_role_output.json")
#         if not os.path.exists(per_path):
#             continue
#         per = _read_json(per_path, {})
#         for name, payload in per.items():
#             sd = (payload or {}).get("state_delta", {}) or {}
#             node = agg.setdefault(name, {"last_location": None, "personal_facts": [], "relationship_updates": {}})

#             # 位置：取最后一次非空更新
#             loc = sd.get("location")
#             if isinstance(loc, str) and loc.strip():
#                 node["last_location"] = loc.strip()

#             # 个人事实：累计并去重；同时作为全局 facts 追加一条带前缀的事实
#             pfs = sd.get("personal_facts", [])
#             if isinstance(pfs, list) and pfs:
#                 before_len = len(node["personal_facts"])
#                 node["personal_facts"] = _merge_unique(node["personal_facts"], pfs)
#                 # 新增的部分同步写到 global_facts
#                 for f in node["personal_facts"][before_len:]:
#                     global_facts.append(f"[{name}] {f}")

#             # 关系变更：同 key 以最后一次为准
#             rel_upd = sd.get("relationship_updates", {})
#             if isinstance(rel_upd, dict):
#                 for k, v in rel_upd.items():
#                     if isinstance(k, str) and isinstance(v, str):
#                         node["relationship_updates"][k] = v

#     return {"per_character": agg, "global_facts": global_facts}

# def update_memory_from_turns(
#     saga_id: str,
#     episode_id: str,
#     subepisode_id: str
# ) -> Dict:
#     """
#     读取本 subepisode 所有回合的 per_role_output.json，
#     将 state_delta 聚合后写回：
#       - memory/global.json: 追加 global facts
#       - memory/agents/<name>.memory.json: 追加 personal_facts；更新 last_state.location；记录 relationship_updates（作为日志追加）
#     不依赖最终故事文本。
#     """
#     sub_base = _sub_base(saga_id, episode_id, subepisode_id)
#     if not os.path.isdir(sub_base):
#         raise RuntimeError("Subepisode not found.")

#     # 汇总所有回合的增量
#     collected = _collect_turn_deltas(sub_base)
#     per_char = collected["per_character"]
#     new_global_facts = collected["global_facts"]

#     # 1) 写回全局记忆
#     gmem_path = os.path.join(sub_base, "memory", "global.json")
#     gmem = _read_json(gmem_path, {"world_state": {}, "facts": [], "short_term_memory": []})
#     gmem["facts"] = _merge_unique(gmem.get("facts", []), new_global_facts)
#     _write_json(gmem_path, gmem)

#     # 2) 写回角色记忆
#     agents_mem_dir = os.path.join(sub_base, "memory", "agents")
#     os.makedirs(agents_mem_dir, exist_ok=True)

#     for name, upd in per_char.items():
#         mem_path = os.path.join(agents_mem_dir, f"{name}.memory.json")
#         mem = _read_json(mem_path, {"dialog_history": [], "personal_facts": [], "unfinished_intents": [], "last_state": {}})

#         # personal_facts
#         mem["personal_facts"] = _merge_unique(mem.get("personal_facts", []), upd.get("personal_facts", []))

#         # last_state.location
#         last_loc = upd.get("last_location")
#         if isinstance(last_loc, str) and last_loc.strip():
#             mem.setdefault("last_state", {})
#             mem["last_state"]["location"] = last_loc.strip()

#         # relationship_updates 作为日志数组追加
#         rel = upd.get("relationship_updates", {})
#         if isinstance(rel, dict) and rel:
#             mem.setdefault("relationship_updates", [])
#             mem["relationship_updates"].append(rel)

#         _write_json(mem_path, mem)

#     # 3) 落盘一个简要的 turn 更新快照（便于审阅）
#     snapshot = {
#         "timestamp": datetime.utcnow().isoformat(),
#         "per_character": per_char,
#         "global_facts_added": new_global_facts
#     }
#     _write_json(os.path.join(sub_base, "final", "turn_updates_snapshot.json"), snapshot)

#     return {
#         "updated": True,
#         "characters": sorted(list(per_char.keys())),
#         "global_facts_added_count": len(new_global_facts),
#         "paths": {
#             "global_mem": gmem_path,
#             "agents_mem_dir": agents_mem_dir,
#             "turn_updates_snapshot": os.path.join(sub_base, "final", "turn_updates_snapshot.json")
#         }
#     }
# story_client/finale_service.py  —— 极简版（单章节直出 + 最简记忆）
# -*- coding: utf-8 -*-
import os, json
from typing import Dict, List
from datetime import datetime

# ===== LLM JSON 调用封装（不改你现有依赖） =====
try:
    from gpt_client.llm_client import call_single_json
except Exception:
    from openai import OpenAI
    _client = OpenAI(api_key="", base_url="https://api.deepseek.com/v1")
    def call_single_json(system_prompt: str, user_prompt: str, max_tokens: int = 1800) -> dict:
        resp = _client.chat.completions.create(
            model="deepseek-chat",
            messages=[{"role":"system","content":system_prompt},
                      {"role":"user","content":user_prompt}],
            response_format={'type':'json_object'},
            max_tokens=max_tokens
        )
        return json.loads(resp.choices[0].message.content)

# 读取初始化时的根目录
from story_client.init_service import SESS_ROOT

# ===== 基础工具 =====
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
    tdir = os.path.join(sub_base, "turns")
    if not os.path.isdir(tdir):
        return []
    nums = sorted([d for d in os.listdir(tdir) if d.isdigit()], key=lambda x: int(x))
    return [os.path.join(tdir, n) for n in nums]

def _load_episode_world_state(saga_id: str, episode_id: str) -> Dict:
    """优先 episode/memory/global.json.world_state；兜底 episode/init/director.start_state.world_state。"""
    ep_base = os.path.join(SESS_ROOT, saga_id, "episodes", episode_id)
    ws = _read_json(os.path.join(ep_base, "memory", "global.json"), {}).get("world_state", {})
    if ws: return ws
    director = _read_json(os.path.join(ep_base, "init", "director.json"), {})
    return director.get("start_state", {}).get("world_state", {}) or {}

def _snapshot_agents(sub_base: str) -> Dict[str, Dict]:
    """读取本 sub 的 agent 卡片，抽取最少必要字段。"""
    cards_dir = os.path.join(sub_base, "init", "agents")
    out = {}
    if os.path.isdir(cards_dir):
        for fn in os.listdir(cards_dir):
            if fn.endswith(".card.json"):
                name = fn[:-10]
                c = _read_json(os.path.join(cards_dir, fn), {})
                ns = c.get("narrative_state", {})
                pe = c.get("profile_echo", {})
                out[name] = {
                    "location": ns.get("location", ""),
                    "objective": ns.get("objective", ""),
                    "motivation": ns.get("motivation", ""),
                    "attitude": ns.get("attitude", ""),
                    "personality": pe.get("personality", ""),
                    "ability": pe.get("ability", "")
                }
    return out

def _last_turns_text(sub_base: str, max_turns: int = 6) -> str:
    """拼接最近若干回合的文本（优先 merged_text.txt；否则拼 per_role_output.expanded）。"""
    dirs = _list_turn_dirs(sub_base)
    tails = dirs[-max_turns:]
    chunks: List[str] = []
    for d in tails:
        merged = os.path.join(d, "merged_text.txt")
        if os.path.isfile(merged):
            t = _read_text(merged).strip()
            if t: chunks.append(t)
            continue
        per = _read_json(os.path.join(d, "per_role_output.json"), {})
        # 按角色顺序拼
        segs = []
        for name, obj in per.items():
            x = (obj.get("expanded") or obj.get("say") or "").strip()
            if x:
                segs.append(f"[{name}] {x}")
        if segs:
            chunks.append("\n".join(segs))
    return "\n\n".join(chunks).strip()

# ===== 仅生成一个“单章节故事” =====
def finalize_subepisode_story_only(
    saga_id: str,
    episode_id: str,
    subepisode_id: str,
    target_words: int = 800,
    style: str = "third_person_close"
) -> Dict:
    """
    极简版：一次 LLM 直接生成最终故事，不做复杂规划。
    输入：父 episode 世界状态 + 本 sub 小导演摘要（若有）+ 角色快照 + 最近回合文本（若有）
    输出：final/story.txt
    """
    sub_base = _sub_base(saga_id, episode_id, subepisode_id)
    if not os.path.isdir(sub_base):
        raise RuntimeError("Subepisode not found.")

    # —— 1) 收最少上下文（可缺省）
    parent_ws   = _load_episode_world_state(saga_id, episode_id)
    sub_summary = _read_json(os.path.join(sub_base, "init", "director.json"), {})
    sub_mem     = _read_json(os.path.join(sub_base, "memory", "global.json"), {})
    agents_snap = _snapshot_agents(sub_base)
    recent_text = _last_turns_text(sub_base, max_turns=6)

    # —— 2) 单次调用：严格 JSON，仅返回 {"story": "..."}
    sys = (
        "You are a senior novelist. Output STRICT JSON only: {\"story\":\"...\"}.\n"
        "Write ONE self-contained chapter with cinematic prose, coherent arc, and minimal dialogue.\n"
        f"Target length ~{target_words} words. Style: {style}. No bullet lists."
    )
    user_parts = [
        "【World State】" + json.dumps(parent_ws, ensure_ascii=False),
        "【Sub Summary】" + json.dumps(sub_summary, ensure_ascii=False),
        "【Facts (optional)】" + json.dumps(sub_mem.get("facts", [])[-12:], ensure_ascii=False),
        "【Agent Snapshots】" + json.dumps(agents_snap, ensure_ascii=False),
        "【Recent Turns Text】" + (recent_text[:5000] if recent_text else "(none)"),
        "Write a single flowing chapter. Do NOT enumerate beats. Return JSON only."
    ]
    out = call_single_json(sys, "\n".join(user_parts), max_tokens=2400)
    story_text = (out or {}).get("story", "").strip()

    # —— 3) 落盘（仅 story.txt）
    final_dir = os.path.join(sub_base, "final")
    os.makedirs(final_dir, exist_ok=True)
    story_path = os.path.join(final_dir, "story.txt")
    with open(story_path, "w", encoding="utf-8") as f:
        f.write(story_text)

    # —— 4) 返回（保持轻量；前端可用 /files/ 映射访问）
    rel_story = os.path.relpath(story_path, SESS_ROOT)
    return {
        "story": story_text,
        "turn_count": len(_list_turn_dirs(sub_base)),
        "final_paths": {"story_txt": story_path, "story_relpath": rel_story},
        "note": "planned-outline removed; single-pass chapter generated"
    }

# ===== 最简版：基于回合“更新记忆”（只打标记） =====
def update_memory_from_turns(saga_id: str, episode_id: str, subepisode_id: str) -> Dict:
    """
    极简记忆：仅写状态标记与元信息（不做复杂 facts/聚合）。
    """
    sub_base = _sub_base(saga_id, episode_id, subepisode_id)
    mem_path = os.path.join(sub_base, "memory", "global.json")
    mem = _read_json(mem_path, default={"world_state": {}, "facts": []})

    story_txt = _read_text(os.path.join(sub_base, "final", "story.txt"))
    turns = _list_turn_dirs(sub_base)

    mem["finished"] = True
    mem["turn_count"] = len(turns)
    mem["last_updated"] = datetime.utcnow().isoformat() + "Z"
    if story_txt:
        # 取前 180 字作为摘要（足够简单）
        mem["story_summary"] = story_txt[:180]

    _write_json(mem_path, mem)

    rel_mem = os.path.relpath(mem_path, SESS_ROOT)
    return {
        "memory_path": mem_path,
        "memory_relpath": rel_mem,
        "turn_count": len(turns),
        "updated": True
    }


# new part
# === 新增：从 sub/memory/agents/*.memory.json 抽取最小快照 ===
def _snapshot_agent_memories(sub_base: str, tail:int = 6) -> Dict[str, Dict]:
    """
    返回 { name: { "last_state": {...}, "recent_memory": [tail条], "last_relationships": {...} } }
    - last_state：直接取 agent memory 的 last_state
    - recent_memory：取 short_term_memory 末尾 tail 条（你的回合扩写与个人事实都在这里）
    - last_relationships：如果 memory 中有 relationship_updates 日志数组，取最后一条 dict
    """
    mems_dir = os.path.join(sub_base, "memory", "agents")
    out: Dict[str, Dict] = {}
    if not os.path.isdir(mems_dir):
        return out
    for fn in os.listdir(mems_dir):
        if not fn.endswith(".memory.json"):
            continue
        name = fn[:-13]  # 去掉 ".memory.json"
        m = _read_json(os.path.join(mems_dir, fn), {})
        stm = m.get("short_term_memory", [])
        last_rel = {}
        rel_hist = m.get("relationship_updates", [])
        if isinstance(rel_hist, list) and rel_hist:
            last = rel_hist[-1]
            if isinstance(last, dict):
                last_rel = last
        out[name] = {
            "last_state": m.get("last_state", {}),
            "recent_memory": stm[-tail:] if isinstance(stm, list) else [],
            "last_relationships": last_rel
        }
    return out

# === 替换：仅用 memory（不读director、不读turns）来成文 ===
def finalize_subepisode_story_only(
    saga_id: str,
    episode_id: str,
    subepisode_id: str,
    target_words: int = 800,
    style: str = "third_person_close"
) -> Dict:
    """
    极简：只依赖 memory 来生成单章文本
    - 读取：episode 的 world_state、sub 的 global.facts、sub 的 agents memory（last_state + recent_memory）
    - 不读取：director.json、turns/*
    - 产出：final/story.txt（保持原有落盘与返回结构）
    """
    sub_base = _sub_base(saga_id, episode_id, subepisode_id)
    if not os.path.isdir(sub_base):
        raise RuntimeError("Subepisode not found.")

    # 1) 只收 memory
    parent_ws = _load_episode_world_state(saga_id, episode_id)                # episode 级 world_state
    sub_mem   = _read_json(os.path.join(sub_base, "memory", "global.json"), {})  # sub 级 global
    facts_tail = (sub_mem.get("facts", []) or [])[-12:]                       # 取最后若干条事实
    agents_mem_snap = _snapshot_agent_memories(sub_base, tail=6)              # 各角色 memory 快照

    # 2) 单次 LLM：STRICT JSON {"story": "..."}
    sys = (
        "You are a master novelist. Output STRICT JSON: {\"story\": \"...\"}.\n"
        "Write ONE self-contained chapter in English, focusing on character dialogue and interactions.\n"
        "Cinematic prose, coherent arc, minimal exposition. No bullet lists. Style: close-third narration."
    )
    usr_parts = [
        "【World State】" + json.dumps(parent_ws, ensure_ascii=False),
        "【Global Facts (tail)】" + json.dumps(facts_tail, ensure_ascii=False),
        "【Agents Memory Snapshot】" + json.dumps(agents_mem_snap, ensure_ascii=False),
        f"【Target Words】~{target_words}",
        f"【Style】{style}",
        "Return JSON only with a single key \"story\"."
    ]
    out = call_single_json(sys, "\n".join(usr_parts), max_tokens=2000)
    story_text = (out or {}).get("story", "").strip()

    # 3) 落盘：仍然写 final/story.txt（保持兼容；若你以后不想存文本，可以把这块删掉）
    final_dir = os.path.join(sub_base, "final")
    os.makedirs(final_dir, exist_ok=True)
    story_path = os.path.join(final_dir, "story.txt")
    with open(story_path, "w", encoding="utf-8") as f:
        f.write(story_text)

    # 4) 返回（结构不变）
    rel_story = os.path.relpath(story_path, SESS_ROOT)
    return {
        "story": story_text,
        "turn_count": len(_list_turn_dirs(sub_base)),  # 兼容字段，尽管我们没用 turns
        "final_paths": {"story_txt": story_path, "story_relpath": rel_story},
        "note": "finalized from memory only (no director/turns used)"
    }
