import json
from typing import Dict, List, Optional

def _build_director_prompts(outline: str, world_info: dict, oc_info_list: list[dict]) -> tuple[str, str]:
    """
    返回 (system_prompt, user_prompt)
    - 以电影导演视角初始化世界与每个OC的“叙事起始状态”
    - 不使用hp/mana/weapon数值；强调地点、目标、态度、关系与限制
    """
    system_prompt = (
        "你是“导演”，只做初始化。请以电影导演/编剧分镜的视角，产出一个严格JSON对象（json），"
        "不要任何解释或多余文本。"
        "输出字段必须 EXACT 匹配以下结构："
        "{"
        "  \"world_init\": \"(≤200字的开场气氛与背景，强调视觉/声场/时代/冲突气息)\","
        "  \"hooks\": [\"线索或冲突A\", \"线索或冲突B\"],"
        "  \"start_state\": {"
        "    \"world_state\": {"
        "      \"time\": \"时间/时段，如 黎明/正午/夜幕\","
        "      \"weather\": \"天气/环境氛围，如 薄雾/细雨/闷热\","
        "      \"key_locations\": [\"关键场景A\", \"关键场景B\"],"
        "      \"tension_level\": \"低/中/高（整体紧张度）\","
        "      \"tone\": \"整体基调，如 沉着/压抑/诡秘\","
        "      \"visual_mood\": \"画面感标签，如 冷色调/高对比/手持感 等\""
        "    },"
        "    \"per_character_state\": {"
        "      \"<OC_NAME>\": {"
        "        \"location\": \"当前所处具体位置（从 key_locations 或其子区）\","
        "        \"objective\": \"当前明确目标（可执行且与hooks相关）\","
        "        \"motivation\": \"深层动因（性格/背景驱动）\","
        "        \"attitude\": \"表现气质/说话风格，如 冷静/急躁/克制\","
        "        \"constraints\": [\"该角色的限制/禁忌/不得触碰线\"],"
        "        \"relationships\": {\"<OTHER_OC>\": \"关系简述，如 疏离/合作/防备\"},"
        "        \"arc_hint\": \"该角色在本会话可能的弧线方向（1句）\""
        "      }"
        "      /* 所有被选OC都必须出现为键，且仅限这些OC */"
        "    }"
        "  }"
        "}"
        "注意："
        "1) 严格输出json对象，不要额外文本。"
        "2) 不要出现数值化RPG字段（如hp/mana/武器/弹药等）。"
        "3) location/objective/attitude/constraints/relationships为必填；relationships仅出现被选OC。"
        "4) world_init≤200字，hooks为2~3条。"
    )

    # 世界与角色作为JSON注入，模型据此构建“非数值化”的导演起始态
    user_prompt = (
        "【大纲】\n" + outline.strip() + "\n\n"
        "【世界观】(json)\n" + json.dumps(world_info, ensure_ascii=False) + "\n\n"
        "【被选OC（json数组，来自Neo4j固定字段）】\n" + json.dumps(oc_info_list, ensure_ascii=False) + "\n\n"
        "请基于以上信息进行“导演初始化”，严格按上文结构输出单个json对象。"
    )
    return system_prompt, user_prompt

def _validate_director_output(dout: dict, selected_names: list[str]) -> tuple[bool, str]:
    """
    校验点（非数值化版本）：
    - 顶层字段：world_init/hooks/start_state
    - hooks 为 2~3 条非空字符串
    - start_state.world_state 包含: time/weather/key_locations/tension_level/tone/visual_mood
    - per_character_state：键集合与 selected_names 完全一致
    - 每个角色必含：location/objective/motivation/attitude/constraints/relationships/arc_hint
      * constraints 为数组（可空数组）
      * relationships 仅包含 selected_names 中除自身之外的人名
    - 严禁出现明显RPG数值字段（hp/mana/inventory/weapon等）——若出现直接报错
    """
    try:
        if not isinstance(dout, dict):
            return False, "返回非对象"

        # 顶层
        for key in ("world_init", "hooks", "start_state"):
            if key not in dout:
                return False, f"缺少字段: {key}"
        if not isinstance(dout["world_init"], str) or not dout["world_init"].strip():
            return False, "world_init 必须为非空字符串"

        hooks = dout["hooks"]
        if not isinstance(hooks, list) or not (1 <= len(hooks) <= 5):
            return False, "hooks 需为数组（建议2~3条）"
        if any((not isinstance(h, str) or not h.strip()) for h in hooks):
            return False, "hooks 内必须为非空字符串"

        ss = dout["start_state"]
        if not isinstance(ss, dict):
            return False, "start_state 应为对象"
        if "world_state" not in ss or "per_character_state" not in ss:
            return False, "start_state 缺少 world_state 或 per_character_state"

        # world_state
        ws = ss["world_state"]
        for f in ("time", "weather", "key_locations", "tension_level", "tone", "visual_mood"):
            if f not in ws:
                return False, f"world_state 缺少字段 {f}"
        if not isinstance(ws["key_locations"], list) or len(ws["key_locations"]) == 0:
            return False, "world_state.key_locations 需为非空数组"

        # per_character_state
        pcs = ss["per_character_state"]
        if not isinstance(pcs, dict):
            return False, "per_character_state 应为对象"

        pcs_names = set(pcs.keys())
        want = set(selected_names)
        if pcs_names != want:
            missing = list(want - pcs_names)
            extra = list(pcs_names - want)
            msg = []
            if missing: msg.append(f"缺少角色: {missing}")
            if extra:   msg.append(f"出现未选角色: {extra}")
            return False, "；".join(msg) or "角色集合不一致"

        # 禁止字段（数值化RPG痕迹）
        banned_keys = {"hp", "mana", "inventory", "weapon", "weapons", "ammo", "damage", "armor"}
        # 必填字段
        required = ("location", "objective", "motivation", "attitude", "constraints", "relationships", "arc_hint")

        for name in selected_names:
            st = pcs[name]
            if not isinstance(st, dict):
                return False, f"{name} 的状态应为对象"

            # 禁止出现RPG字段
            if any(k in st for k in banned_keys):
                bad = [k for k in st.keys() if k in banned_keys]
                return False, f"{name} 出现了不期望的数值RPG字段: {bad}"

            # 必填存在性
            for f in required:
                if f not in st:
                    return False, f"{name} 缺少字段 {f}"

            # 具体类型检查
            if not isinstance(st["location"], str) or not st["location"].strip():
                return False, f"{name}.location 必须为非空字符串"
            for f in ("objective", "motivation", "attitude", "arc_hint"):
                if not isinstance(st[f], str) or not st[f].strip():
                    return False, f"{name}.{f} 必须为非空字符串"

            if not isinstance(st["constraints"], list):
                return False, f"{name}.constraints 必须为数组（可为空）"

            rel = st["relationships"]
            if not isinstance(rel, dict):
                return False, f"{name}.relationships 必须为对象"
            # relationships 仅能包含其他被选OC
            allowed = want - {name}
            rel_names = set(rel.keys())
            if not rel_names.issubset(allowed):
                extra = list(rel_names - allowed)
                return False, f"{name}.relationships 出现未选或自身角色: {extra}"

        return True, "ok"
    except Exception as e:
        return False, f"校验异常: {e}"
