import os, json
from typing import Dict, List
from datetime import datetime
import glob

try:
    from gpt_client.llm_client import call_single_json
except Exception:
    from openai import OpenAI
    _client = OpenAI(api_key="", base_url="https://api.deepseek.com/v1")
    def call_single_json(system_prompt: str, user_prompt: str, max_tokens: int = 600) -> dict:
        resp = _client.chat.completions.create(
            model="deepseek-chat",
            messages=[{"role":"system","content":system_prompt},
                      {"role":"user","content":user_prompt}],
            response_format={'type':'json_object'},
            max_tokens=max_tokens
        )
        return json.loads(resp.choices[0].message.content)

from story_client.init_service import SESS_ROOT

# --------- 小工具 ---------
def _sub_base(saga_id: str, episode_id: str, sub_id: str) -> str:
    return os.path.join(SESS_ROOT, saga_id, "episodes", episode_id, "subepisodes", sub_id)

def _read_json(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def _write_json(path: str, data: dict):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def _next_turn_index(sub_base: str) -> int:
    turns_dir = os.path.join(sub_base, "turns")
    os.makedirs(turns_dir, exist_ok=True)
    nums = [int(d) for d in os.listdir(turns_dir) if d.isdigit()]
    return (max(nums) + 1) if nums else 1

# --------- 角色扩写提示词（短、克制） ---------
def _agent_expand_prompts(agent_card: Dict, agent_mem: Dict, global_mem: Dict, sub_dir_summary: Dict, instruction: str):
    """

    结构（严格JSON）：
    {
      "expanded": "1-3句中文/英文简写",
      "state_delta": {
        "location": "可选",
        "relationship_updates": {"<Other>": "可选变化"},
        "personal_facts": ["可选事实字符串..."]
      }
    }
    """
    sys = (
        "You are a character in a story. Output STRICT JSON:\n"
        "{\"expanded\": \"1-3 sentences of your dialogue/actions/thoughts in English (first-person or close-third)\", "
        "\"state_delta\": {\"location\": \"optional\", \"relationship_updates\": {\"<Other>\": \"optional\"}, "
        "\"personal_facts\": [\"optional facts\"]}}\n"
        "Focus on dialogue and interactions. Minimal world description. JSON only."
    )

    seed = agent_card.get("memory_seed", [])
    last_state = agent_mem.get("last_state", agent_card.get("narrative_state", {}))
    world = global_mem.get("world_state", {})
    summary = sub_dir_summary.get("summary", "")
    tensions = sub_dir_summary.get("tensions", [])
    themes = sub_dir_summary.get("themes", [])

    usr = (
        f"【Your Name】{agent_card.get('agent_id','')}\n"
        f"【Memory Seed】{json.dumps(seed, ensure_ascii=False)}\n"
        f"【Last State】{json.dumps(last_state, ensure_ascii=False)}\n"
        f"【World State】{json.dumps(world, ensure_ascii=False)}\n"
        f"【Subepisode Summary】{summary}\n"
        f"【Tensions】{json.dumps(tensions, ensure_ascii=False)}  【Themes】{json.dumps(themes, ensure_ascii=False)}\n"
        f"【This Turn Instruction】{instruction}\n"
        "Please only write a brief expansion of your own actions/thoughts/lines (1-3 sentences), with as few details as possible. Then provide the minimum state_delta. Strict JSON."
    )
    return sys, usr

# --------- 应用增量到记忆 ---------
def _apply_deltas(global_mem: Dict, agent_mem: Dict, expansion: Dict, actor_name: str):
    delta = expansion.get("state_delta", {}) or {}

    # 位置变更
    if isinstance(delta.get("location"), str) and delta["location"].strip():
        agent_mem.setdefault("last_state", {})
        agent_mem["last_state"]["location"] = delta["location"].strip()

    # 个人事实 → 进入 agent 的 short_term_memory & global facts
    if isinstance(delta.get("personal_facts"), list):
        for f in delta["personal_facts"]:
            if isinstance(f, str) and f.strip():
                # agent侧
                stm = agent_mem.get("short_term_memory", [])
                stm.append(f)
                agent_mem["short_term_memory"] = stm
                # 全局侧
                facts = global_mem.get("facts", [])
                facts.append(f"[{actor_name}] {f}")
                global_mem["facts"] = facts

# --------- 主流程：限定模式回合（子章节） ---------
def run_sub_constrained_turn(
    saga_id: str,
    episode_id: str,
    subepisode_id: str,
    instruction: str,
    actors: List[str]
) -> Dict:
    """
    - 读子章节目录
    - 对选中actors逐一扩写（简短）
    - 写入 turns/<idx>，并更新 memory
    - 返回本轮结果（用于前端展示）
    """
    sub_base = _sub_base(saga_id, episode_id, subepisode_id)
    if not os.path.isdir(sub_base):
        raise RuntimeError("Subepisode not found. Initialize subepisode first.")

    # 读小导演摘要 & 全局记忆
    dir_path = os.path.join(sub_base, "init", "director.json")
    sub_dir_summary = _read_json(dir_path) if os.path.exists(dir_path) else {"summary":"", "themes":[], "tensions":[]}
    global_mem = _read_json(os.path.join(sub_base, "memory", "global.json"))

    # 读已初始化的 agent 卡 & 记忆（只加载被选角色）
    cards_dir = os.path.join(sub_base, "init", "agents")
    mems_dir  = os.path.join(sub_base, "memory", "agents")

    cards: Dict[str, Dict] = {}
    mems: Dict[str, Dict] = {}
    missing = []
    for name in actors:
        cpath = os.path.join(cards_dir, f"{name}.card.json")
        mpath = os.path.join(mems_dir,  f"{name}.memory.json")
        if not os.path.exists(cpath) or not os.path.exists(mpath):
            missing.append(name); continue
        cards[name] = _read_json(cpath)
        mems[name]  = _read_json(mpath)
    if missing:
        raise RuntimeError(f"Missing agents in subepisode: {missing}")

    # 调用 LLM 逐一扩写
    expansions: Dict[str, Dict] = {}
    for name in actors:
        sys_p, usr_p = _agent_expand_prompts(cards[name], mems[name], global_mem, sub_dir_summary, instruction)
        try:
            out = call_single_json(sys_p, usr_p, max_tokens=480)
        except Exception as e:
            out = {"expanded":"", "state_delta":{"personal_facts":[f"LLM error for {name}: {str(e)}"]}}
        expansions[name] = out

    # 合并展示文本（简单：名字：扩写）
    turn_lines = []
    for name in actors:
        txt = (expansions.get(name, {}).get("expanded") or "").strip()
        if txt:
            turn_lines.append(f"{name}: {txt}")
    merged_text = "\n".join(turn_lines)

    # 应用增量到记忆（agent & global）
    for name in actors:
        _apply_deltas(global_mem, mems[name], expansions[name], name)
        # 同时把扩写文本也收进 agent 的 short_term_memory（便于后续收尾）
        if expansions[name].get("expanded"):
            mems[name].setdefault("short_term_memory", [])
            mems[name]["short_term_memory"].append(expansions[name]["expanded"])

    # 落盘：turns/<idx>/
    idx = _next_turn_index(sub_base)
    t_dir = os.path.join(sub_base, "turns", f"{idx:03d}")
    _write_json(os.path.join(t_dir, "input.json"), {
        "mode": "constrained",
        "timestamp": datetime.utcnow().isoformat(),
        "instruction": instruction,
        "actors": actors
    })
    _write_json(os.path.join(t_dir, "per_role_output.json"), expansions)
    with open(os.path.join(t_dir, "merged_text.txt"), "w", encoding="utf-8") as f:
        f.write(merged_text)

    # 回写 memory
    _write_json(os.path.join(sub_base, "memory", "global.json"), global_mem)
    for name in actors:
        _write_json(os.path.join(sub_base, "memory", "agents", f"{name}.memory.json"), mems[name])

    # 返回给前端
    return {
        "turn_index": idx,
        "instruction": instruction,
        "actors": actors,
        "expansions": expansions,
        "merged_text": merged_text,
        "memory_tail": {
            "facts": global_mem.get("facts", [])[-8:],
            "agents": {n: {"last_state": mems[n].get("last_state", {})} for n in actors}
        }
    }

# def _list_subepisode_actors(sub_base:str)->list[str]:
#     pattern = os.path.join(sub_base,"init","agents","*card.json")
#     names = []
#     for p in glob.glob(pattern):
#         names.append(os.path.splitext(os.path.basename(p))[0])
#     return sorted(names)
def _list_subepisode_actors(sub_base: str) -> list[str]:
    pattern = os.path.join(sub_base, "init", "agents", "*.card.json")
    names = []
    for p in glob.glob(pattern):
        fn = os.path.basename(p)
        if fn.endswith(".card.json"):
            names.append(fn[:-10])  # 去掉后缀 ".card.json"
    return sorted(names)


def _load_recent_turn_summaries(sub_base: str, limit: int = 3) -> list[str]:
    turns_dir = os.path.join(sub_base, "turns")
    if not os.path.isdir(turns_dir):
        return []
    # 回合目录按数字排序
    dirs = sorted([d for d in os.listdir(turns_dir) if d.isdigit()], key=lambda x: int(x), reverse=True)
    out = []
    for d in dirs[:limit]:
        merged = os.path.join(turns_dir, d, "merged_text.txt")
        if os.path.exists(merged):
            with open(merged, "r", encoding="utf-8") as f:
                txt = f.read().strip()
                if txt:
                    out.append(txt)
    return list(reversed(out))  # 按时间顺序

def suggest_next_instruction(saga_id: str, episode_id: str, subepisode_id: str) -> dict:
    sub_base = _sub_base(saga_id, episode_id, subepisode_id)
    if not os.path.isdir(sub_base):
        raise RuntimeError("Subepisode not found. Initialize subepisode first.")

    # 读取小导演摘要、全局记忆、全部角色名、最近回合
    dir_path = os.path.join(sub_base, "init", "director.json")
    sub_dir_summary = _read_json(dir_path) if os.path.exists(dir_path) else {"summary":"", "themes":[], "tensions":[]}
    global_mem = _read_json(os.path.join(sub_base, "memory", "global.json"))
    actors = _list_subepisode_actors(sub_base)
    recent_turns = _load_recent_turn_summaries(sub_base, limit=3)

    # 构造提示词：输出严格 JSON：{"instruction":"...", "note":"(optional)"}
    sys_p = (
        "You are a story director. Output STRICT JSON only.\n"
        "Return exactly: {\"instruction\": \"one concise sentence for the next beat, mention involved characters by name\", "
        "\"note\": \"optional brief rationale\"}\n"
        "Constraints: keep it short (<= 35 words). Move the plot meaningfully. No dialogue. No spoilers."
    )
    usr_p = (
        f"【Subepisode Summary】{sub_dir_summary.get('summary','')}\n"
        f"【Themes】{json.dumps(sub_dir_summary.get('themes',[]), ensure_ascii=False)}\n"
        f"【Tensions】{json.dumps(sub_dir_summary.get('tensions',[]), ensure_ascii=False)}\n"
        f"【World Facts】{json.dumps(global_mem.get('facts', [])[-8:], ensure_ascii=False)}\n"
        f"【Recent Turns】{json.dumps(recent_turns, ensure_ascii=False)}\n"
        f"【Actors Involved】{json.dumps(actors, ensure_ascii=False)}\n"
        "Generate the next instruction that naturally includes these actors together (or most of them if natural), "
        "keeping it single, crisp, and actionable."
    )

    out = call_single_json(sys_p, usr_p, max_tokens=200)
    instruction = (out or {}).get("instruction", "") or ""
    if not instruction.strip():
        print("shit")
    # if not instruction.strip():
    #     # 兜底：给一个非常简单的推进
    #     if actors:
    #         instruction = f"{actors[0]} signals {', '.join(actors[1:])} to regroup at the courtyard and plan an immediate exit route."
    #     else:
    #         instruction = "The group regroups at the courtyard and plans an immediate exit route."
    return {"instruction": instruction.strip(), "actors": actors, "note": (out or {}).get("note","")}
