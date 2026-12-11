# story_client/episode_init_service.py
import os, json, uuid
from datetime import datetime
from typing import List, Dict

# reuse the DeepSeek client wrapper
try:
    from gpt_client.llm_client import call_single_json
except Exception:
    from openai import OpenAI
    _client = OpenAI(api_key="", base_url="https://api.deepseek.com/v1")
    def call_single_json(system_prompt: str, user_prompt: str, max_tokens: int=1200) -> dict:
        resp = _client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role":"system","content":system_prompt},
                {"role":"user","content":user_prompt}
            ],
            response_format={'type':'json_object'},
            max_tokens=max_tokens
        )
        return json.loads(resp.choices[0].message.content)

from story_client.init_service import SESS_ROOT

def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path,"w",encoding="utf-8") as f:
        json.dump(data,f,ensure_ascii=False,indent=2)

def initialize_sub_episode(
    saga_id: str,
    parent_episode_id: str,
    description: str,
    selected_characters: List[str]
) -> Dict:
    """
    Create a new 'mini-episode' under a saga (inside its episodes folder).
    """
    base = os.path.join(SESS_ROOT, saga_id, "episodes", parent_episode_id)
    if not os.path.isdir(base):
        raise RuntimeError("Parent episode not found. Run saga init first.")

    sub_id = str(uuid.uuid4())[:8]
    sub_base = os.path.join(base, "subepisodes", sub_id)

    # 1. Director summary (AI rephrase)
    system_prompt = (
        "You are a story director. Output JSON: "
        "{'summary': 'refined 2-3 sentence summary (Chinese OK)', "
        "'themes': ['list of key themes'], "
        "'tensions': ['key conflict points'] }"
    )
    user_prompt = description
    try:
        director_out = call_single_json(system_prompt, user_prompt, max_tokens=600)
    except Exception as e:
        director_out = {"summary": description, "themes": [], "tensions": [], "error": str(e)}

    director_out["user_description"] = description
    director_out["timestamp"] = datetime.utcnow().isoformat()

    # 2. Copy agent cards and live memory for selected characters
    parent_cards = os.path.join(base, "init", "agents")
    parent_mems  = os.path.join(base, "memory", "agents")
    cards_out = os.path.join(sub_base, "init", "agents")
    mems_out  = os.path.join(sub_base, "memory", "agents")
    os.makedirs(cards_out, exist_ok=True)
    os.makedirs(mems_out, exist_ok=True)

    selected = []
    for name in selected_characters:
        card_path = os.path.join(parent_cards, f"{name}.card.json")
        mem_path  = os.path.join(parent_mems, f"{name}.memory.json")
        if os.path.exists(card_path):
            with open(card_path,"r",encoding="utf-8") as f: card = json.load(f)
            _write_json(os.path.join(cards_out,f"{name}.card.json"), card)
            selected.append(name)
        if os.path.exists(mem_path):
            with open(mem_path,"r",encoding="utf-8") as f: mem = json.load(f)
            _write_json(os.path.join(mems_out,f"{name}.memory.json"), mem)

    # 3. Global memory seed
    global_mem = {
        "facts": [f"Episode init: {description}"],
        "world_state": {},
        "short_term_memory": []
    }
    _write_json(os.path.join(sub_base,"memory","global.json"), global_mem)

    # 4. Save director.json
    _write_json(os.path.join(sub_base,"init","director.json"), director_out)

    return {
        "subepisode_id": sub_id,
        "summary": director_out.get("summary"),
        "themes": director_out.get("themes",[]),
        "tensions": director_out.get("tensions",[]),
        "characters": selected
    }
