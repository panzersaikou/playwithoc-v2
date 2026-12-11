"""Hand-authored contract fixtures; not model-generated stories or a research benchmark."""
from copy import deepcopy
from .model import validate_story


def fact(scope, key, value=True):
    return {"scope": scope, "key": key, "value": value}


def event(eid, order, title, people, place, text, requires=None, effects=None, refs=None, important=False):
    return {"id": eid, "order": order, "title": title, "summary": title, "text": text,
            "participants": people, "location_id": place, "requires": requires or [],
            "effects": effects or [], "references": refs or [], "important": important,
            "importance_reason": "后续情节的信息来源" if important else "", "status": "active", "locked": False}


def base():
    return {"schema_version": 1, "title": "钟楼密道", "branch_id": "main",
            "characters": [{"id": k, "name": v} for k,v in
                           [("alice", "Alice"), ("viktor", "Viktor"), ("mira", "Mira"), ("guard", "守卫")]],
            "locations": [{"id": k, "name": v} for k,v in
                          [("workshop", "工坊"), ("library", "图书馆"), ("tower", "钟楼"), ("dock", "码头")]],
            "initial_facts": [fact("world", "entrance", "tower"), fact("alice", "entrance", "tower")],
            "events": []}


def information_story(alternative=False):
    s = base()
    s["events"] = [
        event("e1", 1, "告知入口", ["alice","viktor"], "workshop",
              'Alice 压低声音：“入口在钟楼。”Viktor 点头记下。',
              [[fact("alice", "entrance", "tower")]], [fact("viktor", "entrance", "tower")], important=True),
        event("e2", 2, "转述给 Mira", ["viktor","mira"], "library",
              'Viktor 告诉 Mira：“入口在钟楼。”Mira 相信了他。',
              [[fact("viktor", "entrance", "tower")]], [fact("mira", "entrance", "tower")]),
        event("e4", 4, "带守卫出发", ["mira","guard"], "tower",
              'Mira 对守卫说：“跟我来，我知道钟楼入口的位置。”',
              [[fact("mira", "entrance", "tower")]], [fact("world", "guard_destination", "tower")]),
        event("e5", 5, "修理台灯", ["alice"], "workshop", 'Alice 留在工坊，拧紧台灯的螺丝。')]
    if alternative:
        s["events"].insert(2, event("e3", 3, "独立查到地图", ["mira"], "library",
                                      'Mira 找到地图，独立确认了钟楼入口。', effects=[fact("mira", "entrance", "tower")]))
    return validate_story(s)


def references_story():
    s = base()
    s["title"] = "失窃事件的回声"
    s["events"] = [
        event("e0", 0, "开篇预示", ["alice"], "workshop", 'Alice 望着码头：“今晚那里会有麻烦。”',
              refs=[{"event_id":"e2", "kind":"foreshadows", "fields":["location_id"], "required":True}]),
        event("e2", 2, "档案失窃", ["viktor"], "dock", 'Viktor 在码头偷走了档案。', important=True),
        event("e3", 3, "无关的同名事件", ["alice"], "workshop", 'Alice 发现自己收藏的另一份档案也丢了。'),
        event("e4", 4, "回忆失窃地点", ["mira","guard"], "library", 'Mira 告诉守卫：“我们调查的是码头那次失窃。”',
              refs=[{"event_id":"e2", "kind":"recalls", "fields":["location_id","status"], "required":True}])]
    return validate_story(s)


def scenarios():
    cancellation = {"status":"cancelled", "text":"Alice 决定保守秘密，没有透露入口位置。",
                    "summary":"Alice 没有告知入口"}
    result = [
        {"id":"cross_character", "name":"跨人物传播", "description":"撤回告知，追踪转述与后续行动。",
         "story":information_story(), "target_id":"e1", "patch":cancellation, "expected_rewrite":["e2","e4"]},
        {"id":"alternative_source", "name":"独立来源阻断传播", "description":"Mira 另有地图，保留她后来的行动。",
         "story":information_story(True), "target_id":"e1", "patch":cancellation, "expected_rewrite":["e2"]},
        {"id":"event_references", "name":"同一关键事件的前后引用", "description":"失窃地点改变，同时检查伏笔与回忆。",
         "story":references_story(), "target_id":"e2", "patch":{"location_id":"tower", "text":"Viktor 在钟楼偷走了档案。"},
         "expected_rewrite":["e0","e4"]},
        {"id":"wording_only", "name":"措辞变化", "description":"语义契约保持不变，不强制重写依赖事件。",
         "story":information_story(), "target_id":"e1", "patch":{"text":"Alice 悄声说，钟楼里藏着入口。Viktor 记住了。"},
         "expected_rewrite":[]},
    ]
    # An independent source in the future must not rescue the earlier action.
    future = information_story(True)
    next(e for e in future["events"] if e["id"] == "e3")["order"] = 6
    result.append({"id":"future_evidence", "name":"未来证据不能补救过去", "description":"地图出现在行动之后，不能倒填人物认知。",
                   "story":validate_story(future), "target_id":"e1", "patch":cancellation, "expected_rewrite":["e2","e4"]})
    locked = information_story()
    next(e for e in locked["events"] if e["id"] == "e4")["locked"] = True
    result.append({"id":"locked_outcome", "name":"锁定结局冲突", "description":"后续行动被锁定，必须先修复支持，不能直接提交。",
                   "story":locked, "target_id":"e1", "patch":cancellation, "expected_rewrite":["e2","e4"]})
    return deepcopy(result)


def get_scenario(scenario_id):
    return next((s for s in scenarios() if s["id"] == scenario_id), None)
