import json
import os
import re
import uuid
import hashlib
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

try:
    from gpt_client.llm_client import call_single_json
except Exception:
    call_single_json = None


SESS_ROOT = os.getenv("STORY_WORKSPACE_ROOT") or str(Path(__file__).resolve().parents[1] / "sagas")
USE_LLM = os.getenv("STORY_DEMO_USE_LLM", "1").lower() not in {"0", "false", "no"}
ALLOW_STORY_FALLBACK = os.getenv("STORY_ALLOW_FALLBACK", "0").lower() in {"1", "true", "yes"}


def _now() -> str:
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


def _safe(value: str, fallback: str = "item") -> str:
    text = "".join(c for c in str(value or "") if c.isalnum() or c in ("-", "_", " ")).strip()
    return text.replace(" ", "_") or fallback


def _read_json(path: Path, default=None):
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def _write_text(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _clear_candidate_markers(sub_base: Path):
    for name in ("accepted.json", "rejected.json", "branched.json"):
        path = sub_base / "candidate" / name
        if path.is_file():
            path.unlink()


def _call_llm_json(system_prompt: str, user_prompt: str, fallback: Dict, max_tokens: int = 1600) -> Dict:
    if not USE_LLM or call_single_json is None:
        reason = "STORY_DEMO_USE_LLM is disabled" if not USE_LLM else "LLM client import failed"
        return {**fallback, "llm_used": False, "llm_error": reason}
    try:
        out = call_single_json(system_prompt, user_prompt, max_tokens=max_tokens)
        if not isinstance(out, dict):
            raise ValueError("LLM output is not an object")
        return {**fallback, **out, "_llm_fields": list(out), "llm_used": True}
    except Exception as exc:
        return {**fallback, "llm_used": False, "llm_error": str(exc)}


def _saga_base(saga_id: str) -> Path:
    return Path(SESS_ROOT) / saga_id


def _episode_base(saga_id: str, episode_id: str) -> Path:
    return _saga_base(saga_id) / "episodes" / episode_id


def _sub_base(saga_id: str, episode_id: str, subepisode_id: str) -> Path:
    return _episode_base(saga_id, episode_id) / "subepisodes" / subepisode_id


def _episode_id(title: str) -> str:
    return f"{datetime.utcnow().strftime('%Y%m%d')}-{_safe(title, 'episode')}-{uuid.uuid4().hex[:5]}"


def _subepisode_id(existing_count: int, prefix: str = "beat") -> str:
    return f"{prefix}_{existing_count + 1:02d}_{uuid.uuid4().hex[:4]}"


def _list_dirs(path: Path) -> List[str]:
    if not path.is_dir():
        return []
    return sorted(item.name for item in path.iterdir() if item.is_dir())


def _load_episode(saga_id: str, episode_id: str) -> Dict:
    base = _episode_base(saga_id, episode_id)
    from storygraph.cast import additions_at
    from storygraph.locations import location_catalog
    original = _read_json(base / 'init/ocs.json', [])
    additions = additions_at(base)
    return {
        "director": _read_json(base / "init" / "director.json", {}),
        "world": _read_json(base / "init" / "world.json", {}),
        "ocs": original + additions,
        "base_ocs": original,
        "cast_additions": additions,
        "locations": location_catalog(base),
        "memory": _read_json(base / "memory" / "global.json", {}),
        "agent_memory": _load_agent_memories(base),
    }


def _load_agent_memories(ep_base: Path) -> Dict:
    agents_root = ep_base / "memory" / "agents"
    memories = {}
    for path in sorted(agents_root.glob("*.memory.json")):
        data = _read_json(path, {})
        name = data.get("name") or path.name.replace(".memory.json", "")
        memories[name] = data
    return memories


def _episode_at_beat(saga_id, episode_id, beat_id):
    from storygraph.cast import episode_for_path
    beats = _episode_beats(saga_id, episode_id)
    target = _find_beat(beats, beat_id)
    if target is None:
        raise ValueError('Beat was not found.')
    branch = target.get('branch_id') or 'main'
    path = _context_beats_for_new_beat(beats, {'branch_id': branch, 'parent_beat_id': beat_id}, False)
    episode = episode_for_path(_load_episode(saga_id, episode_id), path, branch)
    # An entrance planned after this beat is not part of the beat being revised.
    excluded = {p['name'] for p in episode.get('cast_additions', [])
                if p['story_entry']['after_beat_id'] == beat_id and p['name'] not in target.get('characters', [])}
    episode['ocs'] = [p for p in episode['ocs'] if p['name'] not in excluded]
    for name in excluded:
        episode['agent_memory'].pop(name, None)
    episode['director']['selected_characters'] = [p['name'] for p in episode['ocs']]
    return episode


def _episode_beats(saga_id: str, episode_id: str) -> List[Dict]:
    from storygraph.scenes import clean_details, current_place
    ep_base = _episode_base(saga_id, episode_id)
    beats = []
    for index, sub_id in enumerate(_list_dirs(ep_base / "subepisodes"), start=1):
        sub_base = _sub_base(saga_id, episode_id, sub_id)
        brief = _read_json(sub_base / "init" / "director.json", {})
        story = _subepisode_story(sub_base)
        draft_story = _read_text(sub_base / "draft" / "story.txt")
        final_story = _read_text(sub_base / "final" / "story.txt")
        pending = _read_json(sub_base / "candidate" / "revision.json", {})
        accepted_marker = _read_json(sub_base / "candidate" / "accepted.json", {})
        rejected_marker = _read_json(sub_base / "candidate" / "rejected.json", {})
        has_pending_candidate = bool(pending) and not accepted_marker.get("accepted") and not rejected_marker.get("rejected")
        beats.append({
            "subepisode_id": sub_id,
            "beat_index": brief.get("beat_index", index),
            "display_label": brief.get("display_label") or f"Beat {brief.get('beat_index', index)}",
            "title": brief.get("title") or f"Beat {index}",
            "summary": brief.get("summary") or _summary(story),
            "characters": brief.get("characters", []),
            "story": story,
            "draft_story": draft_story,
            "final_story": final_story,
            "candidate_story": pending.get("story", "") if has_pending_candidate and isinstance(pending, dict) else "",
            "candidate_revision": pending if has_pending_candidate and isinstance(pending, dict) else {},
            "accepted_revision": brief.get("accepted_revision") or (accepted_marker if isinstance(accepted_marker, dict) else {}),
            "commitments": brief.get("commitments", []),
            "character_state_delta": brief.get("character_state_delta", {}),
            "character_state_snapshot": brief.get("character_state_snapshot") or brief.get("character_state_delta", {}),
            "collected_info": brief.get("collected_info", {}),
            "parent_beat_id": brief.get("parent_beat_id", ""),
            "branch_from": brief.get("branch_from", ""),
            "branch_id": brief.get("branch_id", "main"),
            "branch_label": brief.get("branch_label", "Main"),
            "branch_root": brief.get("branch_root", ""),
            "branch_origin": brief.get("branch_origin", ""),
            "branch_step": brief.get("branch_step", 0),
            "created_at": brief.get("created_at", ""),
            "status": brief.get("status", "draft"),
            "scene_location": current_place(brief, story),
            "scene_details": clean_details(story, brief.get("scene_details")),
            "graph_contract": brief.get("graph_contract", {}) if brief.get("graph_text_hash") == hashlib.sha256(story.encode()).hexdigest() else {},
        })
    return sorted(beats, key=lambda beat: (beat.get("created_at", ""), beat.get("subepisode_id", "")))


def _find_beat(beats: List[Dict], subepisode_id: str) -> Optional[Dict]:
    for beat in beats:
        if beat.get("subepisode_id") == subepisode_id:
            return beat
    return None


def _same_timeline_beats(beats: List[Dict], target: Dict, include_target: bool = True) -> List[Dict]:
    branch_id = target.get("branch_id", "main") or "main"
    target_index = int(target.get("beat_index") or 0)
    same_branch = [beat for beat in beats if (beat.get("branch_id", "main") or "main") == branch_id]
    if not include_target:
        same_branch = [beat for beat in same_branch if beat.get("subepisode_id") != target.get("subepisode_id")]
    if branch_id == "main":
        same_branch = [beat for beat in same_branch if not beat.get("branch_from")]
    return sorted(
        [beat for beat in same_branch if int(beat.get("beat_index") or 0) >= target_index],
        key=lambda beat: (int(beat.get("beat_index") or 0), beat.get("created_at", ""), beat.get("subepisode_id", "")),
    )


def _context_beats_for_new_beat(beats: List[Dict], lineage: Dict, is_branch: bool) -> List[Dict]:
    from storygraph.legacy import _lineage
    parent_id = lineage.get("parent_beat_id") or lineage.get("branch_from")
    parent = _find_beat(beats, parent_id) if parent_id else None
    if parent_id and not parent:
        raise ValueError('Parent beat was not found.')
    branch = (parent.get('branch_id') or 'main') if is_branch and parent else (lineage.get('branch_id') or 'main')
    if not beats and branch == 'main':
        return []
    rows = _lineage([{'id': b['subepisode_id'], 'meta': b} for b in beats], branch)
    path = [r['meta'] for r in rows]
    if parent_id:
        ids = [b['subepisode_id'] for b in path]
        if parent_id not in ids:
            raise ValueError('Parent beat does not belong to this path.')
        path = path[:ids.index(parent_id) + 1]
    return path


def _main_beat_count(beats: List[Dict]) -> int:
    return sum(1 for beat in beats if beat.get("branch_id", "main") == "main" and not beat.get("branch_from"))


def _branch_child_count(beats: List[Dict], parent_beat_id: str) -> int:
    return sum(1 for beat in beats if beat.get("branch_from") == parent_beat_id)


def _branch_count(beats: List[Dict]) -> int:
    return len({beat.get("branch_id") for beat in beats if beat.get("branch_id") and beat.get("branch_id") != "main"})


def _branch_order_from_beat(beat: Dict) -> int:
    if not beat:
        return 1
    try:
        return int(beat.get("branch_order") or 0) or 1
    except (TypeError, ValueError):
        pass
    label = str(beat.get("display_label") or "")
    if "-" in label:
        try:
            return int(label.rsplit("-", 1)[1])
        except ValueError:
            return 1
    return 1


def _lineage_for_new_beat(
    existing_beats: List[Dict],
    parent_beat_id: str = "",
    branch_id: str = "",
    branch_label: str = "",
    is_branch: bool = False,
) -> Dict:
    parent = _find_beat(existing_beats, parent_beat_id) if parent_beat_id else None

    if is_branch and parent:
        branch_order = _branch_child_count(existing_beats, parent_beat_id) + 1
        label = f"Beat {parent.get('beat_index', '?')}-{branch_order}"
        return {
            "beat_index": parent.get("beat_index", len(existing_beats) + 1),
            "display_label": label,
            "parent_beat_id": parent_beat_id,
            "branch_from": parent_beat_id,
            "branch_id": f"branch_{parent_beat_id}_{branch_order}_{uuid.uuid4().hex[:4]}",
            "branch_label": branch_label or f"Branch {parent.get('beat_index', '?')}-{branch_order}",
            "branch_order": branch_order,
            "branch_root": parent_beat_id,
            "branch_origin": parent_beat_id,
            "branch_step": 1,
        }

    if parent and parent.get("branch_id", "main") != "main":
        step = int(parent.get("branch_step") or 1) + 1
        branch_order = _branch_order_from_beat(parent)
        try:
            label_index = int(parent.get("beat_index") or 0) + 1
        except (TypeError, ValueError):
            label_index = len(existing_beats) + 1
        label = f"Beat {label_index}-{branch_order}"
        return {
            "beat_index": label_index,
            "display_label": label,
            "parent_beat_id": parent_beat_id,
            "branch_from": "",
            "branch_id": branch_id or parent.get("branch_id"),
            "branch_label": branch_label or parent.get("branch_label", "Branch"),
            "branch_order": branch_order,
            "branch_root": parent.get("branch_root") or parent.get("branch_from") or parent.get("subepisode_id", ""),
            "branch_origin": parent.get("subepisode_id", ""),
            "branch_step": step,
        }

    next_index = _main_beat_count(existing_beats) + 1
    return {
        "beat_index": next_index,
        "display_label": f"Beat {next_index}",
        "parent_beat_id": parent_beat_id,
        "branch_from": "",
        "branch_id": "main",
        "branch_label": "Main",
        "branch_root": "",
        "branch_origin": "",
        "branch_step": 0,
    }


def _character_sentence(characters: List[str]) -> str:
    names = [name for name in characters if name]
    if not names:
        return "The selected characters"
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " and " + names[-1]


def _fallback_scene_details(instruction: str) -> Dict[str, str]:
    text = (instruction or "").lower()
    location = "warehouse" if "warehouse" in text else "industrial district" if "industrial" in text else "scene"
    missing = "case files" if "case file" in text or "files" in text else "goods" if "goods" in text else "evidence"
    clue = "a torn label with a partial case number" if "file" in text else "a fresh scrape across the dusty floor"
    if "photograph" in text:
        clue = "a photograph with one corner folded back"
    if "key" in text:
        clue = "a key marked with a room number that did not appear on the public floor plan"
    mood = "careful suspicion" if any(word in text for word in ("trust", "suspicious", "suspect")) else "quiet pressure"
    return {"location": location, "missing": missing, "clue": clue, "mood": mood}


def _story_from_instruction(instruction: str, characters: List[str], beat_index: int) -> str:
    actors = _character_sentence(characters)
    focal = characters[0] if characters else "The focal character"
    other_names = [name for name in characters[1:] if name]
    details = _fallback_scene_details(instruction)
    text = (instruction or "").lower()
    observers = ""
    if other_names:
        observers = f" {', '.join(other_names)} stayed close enough to affect the choice, but not close enough to make it simple."
    if beat_index == 1:
        return (
            f"{focal} reached the {details['location']} before the streetlights had fully warmed, with the case still unresolved "
            f"and the air carrying the stale smell of rain, rust, and locked rooms.{observers}\n\n"
            f"The first thing wrong was absence. A shelf had been cleared too neatly, leaving a pale rectangle in the dust "
            f"where the missing {details['missing']} should have been. {focal} crouched beside it and found {details['clue']} "
            "caught under the edge of a broken crate. It was too deliberate to be trash and too small to explain the disappearance.\n\n"
            f"{focal} put the clue away without calling anyone yet. The case had finally produced a direction, but the silence "
            f"around the {details['location']} made every possible ally feel provisional.\n\n"
            "A chain clinked somewhere behind the loading bay. It could have been wind, or it could have been someone "
            f"leaving before {focal} learned which door they had used. Either way, the search had stopped being a file "
            "on a desk and become a room that was still being watched."
        )
    if "viktor" in text:
        trust_line = "useful but unproven" if "trust" in text else "too controlled to accept without testing"
        return (
            f"Viktor was waiting inside the {details['location']}, one shoulder turned toward the open loading door "
            "as if he had been listening to the rain instead of the corridor. Alice stopped before crossing the last "
            "strip of light between them.\n\n"
            f"He told her he had seen movement near the cargo ship before the {details['missing']} disappeared. "
            "\"You are late,\" he said, and offered the detail before she asked for it. The timing made the information "
            f"{trust_line}, so Alice watched his hands while he spoke and kept the newest clue out of sight.\n\n"
            "When Viktor pointed toward the dock, Alice followed the direction but not his certainty. The lead was real "
            "enough to pursue, yet the way he had delivered it made him part of the evidence.\n\n"
            "At the threshold, Viktor glanced once toward the upper office windows. Alice pretended not to see it. "
            "If he was guiding her, she needed to know whether he was leading her toward an answer or away from one."
        )
    if "marcus" in text:
        return (
            "Marcus answered on the third ring, his voice low enough that Alice knew he had stepped away from other people. "
            f"She described the missing {details['missing']} and the clue she had found, leaving out one detail to hear what he would ask first.\n\n"
            "\"Useful does not mean honest,\" Marcus said. \"If someone gives you a clean path in a place this dirty, check what they need you to miss.\" "
            "The warning did not stop Alice, but it changed the shape of the next choice.\n\n"
            "She ended the call with a second route in mind: follow the lead, but treat every helpful answer as something that might have been placed there.\n\n"
            "Before moving again, she copied the case number into her notebook and circled the final digit twice. "
            "Marcus had heard something in her description that he refused to name, and that refusal felt like its own clue."
        )
    return (
        f"{actors} returned to the {details['location']} with the earlier clue still unresolved.\n\n"
        f"The missing {details['missing']} made the room feel staged. {focal} checked the shelves, then the floor, then the "
        "door that should have been sealed from the outside. Dust had gathered everywhere except one narrow path between "
        "the crates, where someone had walked recently and tried to brush the marks flat.\n\n"
        f"{focal} chose the path carefully. It did not answer the case, but it separated coincidence from intention and "
        "gave the next scene something sharper to test.\n\n"
        "Past the last crate, a thin strip of light showed beneath a service door that should have been dark. "
        f"{focal} slowed down, listening for movement, and understood that the missing {details['missing']} had not simply been taken. "
        "They had been moved along a route someone expected her to find."
    )


def _compact_oc_profiles(episode: Dict, characters: List[str]) -> List[Dict]:
    profiles = episode.get("ocs") or []
    by_name = {profile.get("name"): profile for profile in profiles if isinstance(profile, dict)}
    selected = []
    for name in characters:
        profile = by_name.get(name, {"name": name})
        selected.append({
            "name": profile.get("name", name),
            "personality": profile.get("personality", ""),
            "ability": profile.get("ability", ""),
            "appearance": profile.get("appearance", ""),
            "goal": profile.get("goal", ""),
            "relationship": profile.get("relationship", ""),
            "background": profile.get("background", ""),
            "story_entry": profile.get("story_entry"),
        })
    return selected


def _current_character_states(episode: Dict, characters: List[str]) -> Dict:
    memories = episode.get("agent_memory") or {}
    states = {}
    for name in characters:
        memory = memories.get(name, {})
        states[name] = memory.get("last_state", {}) if isinstance(memory, dict) else {}
    return states


def _compact_episode_context(episode: Dict) -> Dict:
    director = episode.get("director") or {}
    world = episode.get("world") or {}
    return {
        "episode_title": director.get("episode_title", ""),
        "episode_intent": director.get("episode_intent") or director.get("workspace_goal", ""),
        "world_name": director.get("world_name") or world.get("name", ""),
        "opening_constraints": director.get("opening_constraints", ""),
        "initial_commitments": director.get("initial_commitments", []),
        "selected_characters": director.get("selected_characters", []),
    }


def _story_has_meta_leak(story: str) -> bool:
    lowered = (story or "").lower()
    forbidden = (
        "author intent",
        "guided by the new intent",
        "move the story forward from the accepted workspace state",
        "resulting passage",
        "prior commitments visible",
        "timeline to track",
        "instruction",
        "workspace",
        "json",
        "beat mechanics",
        "the prompt",
    )
    return any(term in lowered for term in forbidden)


def _word_count(text: str) -> int:
    return len((text or "").split())


def _clean_beat_title(title: str) -> str:
    clean = re.sub(r"^\s*beat\s+\d+(?:-\d+)?\s*[:.\-]?\s*", "", str(title or ""), flags=re.IGNORECASE)
    return clean.strip() or "Story Beat"


def _clean_story_text(story: str) -> str:
    text = str(story or "").strip()
    text = re.sub(r"\)\s*Skip\.?", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\bSkip\.\s*", "", text)
    return text.strip()


def _apply_character_state_delta(
    saga_id: str,
    episode_id: str,
    characters: List[str],
    deltas: Dict,
    story: str,
    source: str,
):
    ep_base = _episode_base(saga_id, episode_id)
    global_mem = _read_json(ep_base / "memory" / "global.json", {"facts": [], "commitments": []})
    global_mem.setdefault("facts", []).append(f"{source}: {_summary(story, 220)}")
    global_mem["last_updated"] = _now()
    _write_json(ep_base / "memory" / "global.json", global_mem)

    for name in characters:
        agent_path = ep_base / "memory" / "agents" / f"{name}.memory.json"
        agent_mem = _read_json(agent_path, {"name": name, "last_state": {}, "short_term_memory": []})
        delta = deltas.get(name, {}) if isinstance(deltas, dict) else {}
        if isinstance(delta, dict):
            agent_mem.setdefault("last_state", {}).update({
                key: value for key, value in delta.items()
                if key in {"goal", "emotion", "location", "relationship", "attitude", "knowledge", "intent"}
            })
        memory_items = agent_mem.setdefault("short_term_memory", [])
        memory_items.append(_summary(story, 260))
        agent_mem["short_term_memory"] = memory_items[-3:]
        agent_mem["last_updated"] = _now()
        _write_json(agent_path, agent_mem)


def _state_snapshot_from_delta(episode: Dict, characters: List[str], deltas: Dict) -> Dict:
    current = _current_character_states(episode, characters)
    snapshot = {}
    for name in characters:
        state = dict(current.get(name, {}))
        delta = deltas.get(name, {}) if isinstance(deltas, dict) else {}
        if isinstance(delta, dict):
            state.update({
                key: value for key, value in delta.items()
                if key in {"goal", "emotion", "location", "relationship", "attitude", "knowledge", "intent"}
            })
        snapshot[name] = state
    return snapshot


def _collected_info(story: str, commitments: List[str], deltas: Dict, characters: List[str]) -> Dict:
    info = {}
    for name in characters:
        delta = deltas.get(name, {}) if isinstance(deltas, dict) else {}
        if not isinstance(delta, dict):
            delta = {}
        facts = []
        if delta.get("knowledge"):
            facts.append(str(delta["knowledge"]))
        facts.extend(str(item) for item in commitments[:2])
        if not facts:
            facts.append(_summary(story, 180))
        info[name] = facts[:3]
    return info


def _generate_beat_payload(
    instruction: str,
    characters: List[str],
    beat_index: int,
    episode: Dict,
    previous_beats: List[Dict],
    lineage: Optional[Dict] = None,
) -> Dict:
    from storygraph.retrieval import POINT_PROMPT, model_attributes
    from storygraph.scenes import SCENE_PROMPT
    fallback_story = _story_from_instruction(instruction, characters, beat_index)
    fallback = {
        "title": _summary(instruction, 48) or "Story Beat",
        "summary": _summary(instruction),
        "story": fallback_story,
        "commitments": [_summary(instruction, 120)],
        "character_state_delta": {
            name: {"goal": "Respond to the current story intent.", "emotion": "uncertain"}
            for name in characters
        },
    }
    system = (
        "You are the story engine for a revision-aware OC narrative workspace. "
        "Return STRICT JSON only with keys: title, summary, story, commitments, character_state_delta, graph_contract, scene_details. " + SCENE_PROMPT +
        "graph_contract is {key_points:[], location_id, new_locations:[], requires:[], effects:[], references:[], important:false, importance_reason:''}. "
        "Inside graph_contract: " + POINT_PROMPT +
        "Use graph_context stable character/location/event IDs. Facts are {scope,key,value}; scope is 'world' or a character ID. "
        "requires is an AND of nonempty OR lists of necessary facts; effects assigns facts. "
        "references are {event_id,kind,fields,required}; kind is recalls,caused_by,foreshadows or mentions. "
        "Use only previous event IDs, and fields such as text,location_id,effects,status. "
        "Keep fact keys stable across beats. Speech is not automatically truth or listener belief. "
        "Derive graph_contract from the same prose; mark key events. Do not invent prior evidence. "
        "The graph_context accepted texts and contracts override stale informal character memories. "
        "The title must be a short event name without any beat number. "
        "Generate exactly one beat, not a full chapter and not a summary. "
        "The story field must be polished English narrative prose, 180-280 words, 4 short paragraphs. "
        "Prioritize dramatizing the author's requested event. Do not explain the request; turn it into a scene. "
        "Never mention author intent, prompt, instruction, system, workspace, JSON, or beat mechanics inside the story. "
        "If the author instruction is short or grammatically rough, infer a vivid scene from it instead of repeating it. "
        "Use the selected OC profiles and previous beats as continuity constraints. "
        "A story_entry is the author's plan for a NEW main character, not evidence that they already appeared. "
        "On their first appearance, dramatize the entry_note and intended relationship. Never insert them retroactively "
        "into earlier scenes or grant knowledge of those scenes without a source. If linked_event_id is supplied, "
        "make that connection explicit in this scene and add a field-specific graph reference supported by the prose. "
        "Honor confirmed_scene_location exactly; this is the author's confirmed primary setting for this beat. "
        "Reuse graph_context.locations IDs. Prefer one broad primary location across connected beats. "
        "Keep rooms and incidental spots in the prose. Only add a location when a distinct setting matters. "
        "Respect previous_events[].scene_location when confirmed. Leave new_locations empty when reusing a place. "
        "When no place is specified by the author, choose a natural setting and establish it in the prose. "
        "Match graph_contract.location_id to scene_details.location. Use new_locations [{id,name}] for a new place. "
        "Non-focal OCs in the episode context are background only; do not mention or update them unless "
        "the author instruction or previous accepted beats explicitly bring them into this beat. "
        "Every focal character must either act, speak, notice something, or have a visible relationship-state shift. "
        "Use concrete sensory detail, specific objects, and at least one line of dialogue when a second character is present. "
        "End with one concrete new fact, clue, decision, or tension that can drive the next beat. "
        "Commitments must be 1-3 short facts that future beats should respect. "
        "character_state_delta must be an object keyed by focal character name; values may include "
        "goal, emotion, location, relationship, knowledge, attitude, or intent. "
        "Do not resolve the whole plot."
    )
    from storygraph.legacy import generation_context
    user = json.dumps({
        "graph_context": generation_context(episode, previous_beats, lineage, SESS_ROOT),
        "author_instruction": instruction,
        "confirmed_scene_location": episode.get('confirmed_scene_location'),
        "focal_characters": characters,
        "selected_oc_profiles": _compact_oc_profiles(episode, characters),
        "current_character_states": _current_character_states(episode, characters),
        "beat_index": beat_index,
        "lineage": lineage or {"branch_id": "main", "branch_label": "Main"},
        "episode_context": _compact_episode_context(episode),
        "previous_beats": [
            {k: beat.get(k) for k in (
                "subepisode_id", "beat_index", "display_label", "title", "summary",
                "characters", "commitments", "branch_id", "branch_label", "parent_beat_id",
            )}
            | {"story_excerpt": _summary(beat.get("story", ""), 280)}
            for beat in previous_beats[-4:]
        ],
        "output_rules": {
            "story_length": "180-280 English words",
            "story_style": "dramatic scene prose with concrete action, sensory detail, and character interaction",
            "forbidden_in_story": ["author intent", "instruction", "workspace", "JSON", "beat mechanics"],
            "must_track": ["visible action", "relationship state", "new clue or decision"],
        },
    }, ensure_ascii=False)
    out = _call_llm_json(system, user, fallback, max_tokens=2600)
    if not out.get("llm_used") and not ALLOW_STORY_FALLBACK:
        raise RuntimeError(f"LLM story generation failed: {out.get('llm_error', 'unknown error')}")
    if not ALLOW_STORY_FALLBACK and ('story' not in out.get('_llm_fields', out) or
                                    not isinstance(out.get('story'), str) or not out['story'].strip()):
        raise RuntimeError('Model did not return story text; no fallback story was saved.')
    out["title"] = _clean_beat_title(out.get("title") or fallback["title"])[:80]
    out["summary"] = str(out.get("summary") or _summary(out.get("story", "")))[:220]
    out["story"] = _clean_story_text(out.get("story") or fallback_story)
    if _story_has_meta_leak(out["story"]) or _word_count(out["story"]) < 140:
        if not ALLOW_STORY_FALLBACK:
            raise RuntimeError('Model returned an invalid or too-short story; no fallback story was saved.')
        out["story"] = fallback_story
        out["summary"] = _summary(fallback_story)
    contract = out.get('graph_contract')
    if isinstance(contract, dict) and 'key_points' in contract:
        attrs = model_attributes(out['story'], contract.pop('key_points'))
        if attrs:
            contract['key_points'] = attrs['key_points']
    if not isinstance(out.get("commitments"), list):
        out["commitments"] = fallback["commitments"]
    if not isinstance(out.get("character_state_delta"), dict):
        out["character_state_delta"] = fallback["character_state_delta"]
    return out


def _summary(text: str, limit: int = 150) -> str:
    clean = " ".join((text or "").split())
    return clean[:limit] + ("..." if len(clean) > limit else "")


def initialize_episode(
    user_id: str,
    saga_id: str,
    episode_title: str,
    world_name: str = "",
    oc_names: Optional[List[str]] = None,
    outline: str = "",
    chapter_time: str = "",
    chapter_place: str = "",
    opening_situation: str = "",
    world_profile: Optional[Dict] = None,
    oc_profiles: Optional[List[Dict]] = None,
) -> Dict:
    oc_names = oc_names or []
    oc_profiles = oc_profiles or [{"name": name} for name in oc_names]
    world_profile = world_profile or {"name": world_name, "source": "neo4j_or_manual"}
    episode_id = _episode_id(episode_title)
    base = _episode_base(saga_id, episode_id)

    fallback_director = {
        "workspace_goal": outline,
        "opening_constraints": opening_situation,
        "initial_commitments": [
            "Start from selected OC profiles.",
            "Keep relationship states uncertain until shown through interaction.",
            "Represent the story as accepted beats that can be revised later.",
        ],
    }
    director_plan = _call_llm_json(
        "Return STRICT JSON only with keys: workspace_goal, opening_constraints, initial_commitments. "
        "Summarize the starting narrative workspace for an OC story system. Do not write a story yet.",
        json.dumps({
            "episode_title": episode_title,
            "outline": outline,
            "world": world_profile,
            "ocs": oc_profiles,
            "opening_situation": opening_situation,
        }, ensure_ascii=False),
        fallback_director,
        max_tokens=1000,
    )

    director = {
        "user_id": user_id,
        "saga_id": saga_id,
        "episode_id": episode_id,
        "episode_title": episode_title,
        "episode_intent": outline,
        "workspace_goal": director_plan.get("workspace_goal", outline),
        "world_name": world_name,
        "selected_characters": oc_names,
        "opening_constraints": opening_situation,
        "initial_commitments": director_plan.get("initial_commitments", fallback_director["initial_commitments"]),
        "chapter_time": chapter_time,
        "chapter_place": chapter_place,
        "workspace_version": 0,
        "created_at": _now(),
    }
    global_memory = {
        "workspace_version": 0,
        "facts": [],
        "commitments": director.get("initial_commitments", fallback_director["initial_commitments"]),
        "story_summary": outline,
    }

    _write_json(base / "init" / "director.json", director)
    _write_json(base / "init" / "world.json", world_profile)
    _write_json(base / "init" / "ocs.json", oc_profiles)
    _write_json(base / "memory" / "global.json", global_memory)
    oc_by_name = {oc.get("name"): oc for oc in oc_profiles if isinstance(oc, dict)}
    for name in oc_names:
        oc = oc_by_name.get(name, {})
        initial_state = {
            "goal": oc.get("goal") or "Pursue the current story premise.",
            "emotion": "Uncertain",
            "location": chapter_place or "Unassigned",
            "attitude": oc.get("personality", ""),
            "knowledge": "Only knows the initial premise and personal background.",
            "relationship": "Unresolved until shown through interaction.",
        }
        _write_json(
            base / "memory" / "agents" / f"{name}.memory.json",
            {
                "name": name,
                "profile": oc,
                "last_state": initial_state,
                "short_term_memory": [],
            },
        )

    return {
        "saga_id": saga_id,
        "episode_id": episode_id,
        "episode_title": episode_title,
        "world_init": outline,
        "world_state": {"world_name": world_name, "chapter_time": chapter_time, "chapter_place": chapter_place},
        "per_character_state": {
            name: _read_json(base / "memory" / "agents" / f"{name}.memory.json", {}).get("last_state", {})
            for name in oc_names
        },
        "paths": {"base": str(base)},
    }


def initialize_sub_episode(
    saga_id: str,
    parent_episode_id: str,
    description: str,
    selected_characters: Optional[List[str]] = None,
    parent_beat_id: str = "",
    branch_id: str = "",
    branch_label: str = "",
    is_branch: bool = False,
    location_id: str = '',
    location_confirmed: bool = False,
) -> Dict:
    selected_characters = selected_characters or []
    ep_base = _episode_base(saga_id, parent_episode_id)
    if not ep_base.is_dir():
        raise RuntimeError("Parent episode not found. Run episode init first.")

    existing = _list_dirs(ep_base / "subepisodes")
    previous_beats = _episode_beats(saga_id, parent_episode_id)
    lineage = _lineage_for_new_beat(
        previous_beats,
        parent_beat_id=parent_beat_id,
        branch_id=branch_id,
        branch_label=branch_label,
        is_branch=is_branch,
    )
    subepisode_id = _subepisode_id(len(existing))
    sub_base = _sub_base(saga_id, parent_episode_id, subepisode_id)
    beat_index = lineage["beat_index"]
    episode = _load_episode(saga_id, parent_episode_id)
    context_beats = _context_beats_for_new_beat(previous_beats, lineage, is_branch)
    from storygraph.cast import episode_for_path, validate_focal_characters
    from storygraph.locations import select_location
    from storygraph.scenes import beat_view, scene_fields
    episode = episode_for_path(episode, context_beats, lineage['branch_id'])
    validate_focal_characters(episode, selected_characters)
    episode['confirmed_scene_location'] = select_location(episode['locations'], location_id, location_confirmed)
    generated = _generate_beat_payload(description, selected_characters, beat_index, episode, context_beats, lineage)
    scene = scene_fields(generated, episode, subepisode_id)
    previously_seen = {name for beat in context_beats for name in beat.get('characters', [])}
    introduced = [p['name'] for p in episode.get('cast_additions', [])
                  if p['name'] in selected_characters and p['name'] not in previously_seen]
    if introduced and isinstance(generated.get('graph_contract'), dict) and generated['graph_contract']:
        generated['graph_contract'].update(important=True,
                    importance_reason='Main-character introduction: ' + ', '.join(introduced))
    title = _clean_beat_title(generated["title"])
    story = generated["story"]
    state_snapshot = _state_snapshot_from_delta(
        episode,
        selected_characters,
        generated.get("character_state_delta", {}),
    )
    collected_info = _collected_info(
        story,
        generated.get("commitments", []),
        generated.get("character_state_delta", {}),
        selected_characters,
    )

    brief = {
        "subepisode_id": subepisode_id,
        "beat_index": beat_index,
        "display_label": lineage["display_label"],
        "title": title,
        "summary": generated["summary"],
        "user_description": description,
        "characters": selected_characters,
        "parent_beat_id": lineage["parent_beat_id"],
        "branch_from": lineage["branch_from"],
        "branch_id": lineage["branch_id"],
        "branch_label": lineage["branch_label"],
        "branch_root": lineage["branch_root"],
        "branch_origin": lineage["branch_origin"],
        "branch_step": lineage["branch_step"],
        "commitments": generated.get("commitments", []),
        "character_state_delta": generated.get("character_state_delta", {}),
        "character_state_snapshot": state_snapshot,
        "collected_info": collected_info,
        "llm_error": generated.get("llm_error", ""),
        "status": "draft",
        "graph_contract": generated.get("graph_contract", {}),
        **scene,
        "introduced_characters": introduced,
        "graph_text_hash": hashlib.sha256(story.encode()).hexdigest() if generated.get("graph_contract") else "",
        "created_at": _now(),
    }
    _write_json(sub_base / "init" / "director.json", brief)
    _write_json(sub_base / "memory" / "global.json", {
        "facts": [description],
        "short_term_memory": [],
        "commitments": generated.get("commitments", []),
    })
    _write_text(sub_base / "draft" / "story.txt", story)
    if lineage["branch_id"] == "main":
        _apply_character_state_delta(
            saga_id,
            parent_episode_id,
            selected_characters,
            generated.get("character_state_delta", {}),
            story,
            lineage["display_label"],
        )

    return {
        "subepisode_id": subepisode_id,
        "beat_index": beat_index,
        "display_label": lineage["display_label"],
        "title": title,
        "summary": brief["summary"],
        "characters": selected_characters,
        "parent_beat_id": lineage["parent_beat_id"],
        "branch_from": lineage["branch_from"],
        "branch_id": lineage["branch_id"],
        "branch_label": lineage["branch_label"],
        "branch_root": lineage["branch_root"],
        "branch_origin": lineage["branch_origin"],
        "branch_step": lineage["branch_step"],
        "story": story,
        "commitments": generated.get("commitments", []),
        "character_state_delta": generated.get("character_state_delta", {}),
        "character_state_snapshot": state_snapshot,
        "collected_info": collected_info,
        "llm_used": generated.get("llm_used", False),
        **scene,
        "attributes": beat_view(brief, story),
        "llm_error": generated.get("llm_error", ""),
    }


def run_sub_constrained_turn(
    saga_id: str,
    episode_id: str,
    subepisode_id: str,
    instruction: str,
    actors: Optional[List[str]] = None,
) -> Dict:
    actors = actors or []
    sub_base = _sub_base(saga_id, episode_id, subepisode_id)
    if not sub_base.is_dir():
        raise RuntimeError("Subepisode not found. Initialize subepisode first.")

    turns_base = sub_base / "turns"
    turn_index = len(_list_dirs(turns_base)) + 1
    episode = _load_episode(saga_id, episode_id)
    previous_beats = _episode_beats(saga_id, episode_id)
    brief = _read_json(sub_base / "init" / "director.json", {})
    beat_index = brief.get("beat_index", turn_index)
    lineage = {
        "display_label": brief.get("display_label"),
        "parent_beat_id": brief.get("parent_beat_id", ""),
        "branch_from": brief.get("branch_from", ""),
        "branch_id": brief.get("branch_id", "main"),
        "branch_label": brief.get("branch_label", "Main"),
        "branch_root": brief.get("branch_root", ""),
        "branch_origin": brief.get("branch_origin", ""),
        "branch_step": brief.get("branch_step", 0),
    }
    context_beats = _context_beats_for_new_beat(previous_beats, {**lineage, 'parent_beat_id': subepisode_id}, False)
    from storygraph.cast import episode_for_path, validate_focal_characters
    episode = _episode_at_beat(saga_id, episode_id, subepisode_id)
    validate_focal_characters(episode, actors)
    episode['confirmed_scene_location'] = brief.get('scene_location') if brief.get('scene_location', {}).get('status') == 'confirmed' else None
    generated = _generate_beat_payload(instruction, actors, beat_index, episode, context_beats, lineage)
    from storygraph.scenes import scene_fields
    scene = scene_fields(generated, episode, subepisode_id)
    story = generated["story"]
    turn = {
        "turn": turn_index,
        "instruction": instruction,
        "actors": actors,
        "merged_text": story,
        "commitments": generated.get("commitments", []),
        "character_state_delta": generated.get("character_state_delta", {}),
        "llm_used": generated.get("llm_used", False),
        "llm_error": generated.get("llm_error", ""),
        "created_at": _now(),
    }
    turn_dir = turns_base / f"{turn_index:03d}"
    _write_json(turn_dir / "input.json", {"instruction": instruction, "actors": actors})
    _write_json(turn_dir / "display_messages.json", {"messages": [{"role": "assistant", "content": story}]})
    _write_text(turn_dir / "merged_text.txt", story)

    mem = _read_json(sub_base / "memory" / "global.json", {"facts": []})
    mem.setdefault("facts", []).append(f"Turn {turn_index}: {instruction}")
    mem.setdefault("commitments", []).extend(generated.get("commitments", []))
    _write_json(sub_base / "memory" / "global.json", mem)

    if lineage['branch_id'] == 'main':
        _apply_character_state_delta(saga_id, episode_id, actors,
                                     generated.get('character_state_delta', {}), story, f'Turn {turn_index}')
    brief["character_state_delta"] = generated.get("character_state_delta", {})
    # A turn is not the accepted beat until finalize. Keep the contract beside that turn.
    _write_json(turn_dir / 'graph.json', {'graph_contract': generated.get('graph_contract', {}),
                                        **scene,
                                        'graph_text_hash': hashlib.sha256(story.encode()).hexdigest()})
    brief["character_state_snapshot"] = _state_snapshot_from_delta(
        episode,
        actors,
        generated.get("character_state_delta", {}),
    )
    brief["collected_info"] = _collected_info(
        story,
        generated.get("commitments", []),
        generated.get("character_state_delta", {}),
        actors,
    )
    _write_json(sub_base / "init" / "director.json", brief)
    return turn


def finalize_subepisode_story_only(
    saga_id: str,
    episode_id: str,
    subepisode_id: str,
    target_words: int = 700,
    style: str = "dialogue_forward",
) -> Dict:
    sub_base = _sub_base(saga_id, episode_id, subepisode_id)
    if not sub_base.is_dir():
        raise RuntimeError("Subepisode not found.")

    turn_dirs = _list_dirs(sub_base / "turns")
    latest_turn = ""
    if turn_dirs:
        latest_turn = _read_text(sub_base / "turns" / turn_dirs[-1] / "merged_text.txt")
    story = latest_turn or _read_text(sub_base / "draft" / "story.txt")
    brief = _read_json(sub_base / "init" / "director.json", {})
    from_graph = bool(brief.get('graph_revision')) and len(turn_dirs) <= brief.get('graph_applied_turn_count', -1)
    if from_graph:
        story = _read_text(sub_base / 'final/story.txt')
    if not from_graph and (not story or _story_has_meta_leak(story) or _word_count(story) < 70):
        if not ALLOW_STORY_FALLBACK:
            raise RuntimeError('No valid generated story to finalize; no fallback story was saved.')
        story = _story_from_instruction(brief.get("user_description", ""), brief.get("characters", []), brief.get("beat_index", 1))

    _write_text(sub_base / "final" / "story.txt", story)
    meta = _read_json(sub_base / "init" / "director.json", {})
    meta["status"] = brief.get('status', 'accepted') if from_graph else 'accepted'
    if latest_turn and not from_graph:
        meta.update(_read_json(sub_base / 'turns' / turn_dirs[-1] / 'graph.json',
                               {'graph_contract': {}, 'graph_text_hash': ''}))
    meta["finalized_at"] = _now()
    _write_json(sub_base / "init" / "director.json", meta)

    return {
        "story": story,
        "turn_count": len(turn_dirs),
        "title": meta.get("title", "Narrative View"),
        "final_paths": {
            "story_txt": str(sub_base / "final" / "story.txt"),
            "story_relpath": str(Path(saga_id) / "episodes" / episode_id / "subepisodes" / subepisode_id / "final" / "story.txt"),
        },
        "note": "story-only demo backend",
    }


def update_memory_from_turns(saga_id: str, episode_id: str, subepisode_id: str) -> Dict:
    sub_base = _sub_base(saga_id, episode_id, subepisode_id)
    mem = _read_json(sub_base / "memory" / "global.json", {"facts": []})
    mem["last_updated"] = _now()
    mem["finished"] = True
    _write_json(sub_base / "memory" / "global.json", mem)
    return {"updated": True, "memory_path": str(sub_base / "memory" / "global.json")}


def suggest_next_instruction(saga_id: str, episode_id: str, subepisode_id: str) -> Dict:
    return {
        "instruction": "Continue with a concrete character decision that preserves existing commitments.",
        "saga_id": saga_id,
        "episode_id": episode_id,
        "subepisode_id": subepisode_id,
    }


def _revision_scope(
    instruction: str,
    target: Dict,
    later_beats: List[Dict],
) -> Dict:
    target_characters = set(target.get("characters") or [])
    reconsider_fallback = []
    preserve_fallback = []
    for beat in later_beats:
        beat_characters = set(beat.get("characters") or [])
        overlap = sorted(target_characters.intersection(beat_characters))
        item = {
            "beat_id": beat.get("subepisode_id"),
            "title": beat.get("title"),
            "reason": (
                f"Shares focal character(s) with the revised beat: {', '.join(overlap)}. Review manually before propagation."
                if overlap else "No focal character overlap with the revised beat."
            ),
            "shared_characters": overlap,
            "recommendation": "less_need_to_revise" if overlap else "preserve",
            "selected_by_default": False,
        }
        if overlap:
            reconsider_fallback.append(item)
        else:
            preserve_fallback.append(item)

    fallback = {
        "direct_target": {
            "beat_id": target.get("subepisode_id"),
            "title": target.get("title"),
            "reason": "The user selected this beat as the revision target.",
            "shared_characters": target.get("characters", []),
        },
        "reconsider": reconsider_fallback,
        "preserve": preserve_fallback,
    }
    system = (
        "You classify downstream effects in a revision-aware narrative workspace. "
        "Return STRICT JSON only with keys: direct_target, reconsider, preserve. "
        "Hard constraint: if a later beat has no focal character overlap with the target revision, it must be preserve. "
        "Use recommendation='very_need_to_revise' only when the later beat clearly depends on the changed relationship state, "
        "revealed information, trust, goals, or narrative commitment from the target revision. "
        "Use recommendation='less_need_to_revise' when the later beat has overlapping focal characters but can probably remain valid. "
        "Sharing one character alone is not sufficient for very_need_to_revise. "
        "Preserve beats that can still happen without contradiction."
    )
    user = json.dumps({
        "revision_instruction": instruction,
        "target_beat": target,
        "later_beats": later_beats,
    }, ensure_ascii=False)
    out = _call_llm_json(system, user, fallback, max_tokens=1400)
    if not isinstance(out.get("direct_target"), dict):
        out["direct_target"] = fallback["direct_target"]
    if not isinstance(out.get("reconsider"), list):
        out["reconsider"] = fallback["reconsider"]
    if not isinstance(out.get("preserve"), list):
        out["preserve"] = fallback["preserve"]
    out["reconsider"] = _normalize_scope_items(out["reconsider"], later_beats, "reconsider")
    out["preserve"] = _normalize_scope_items(out["preserve"], later_beats, "preserve")
    out = _enforce_character_overlap_scope(out, fallback)
    return out


def _normalize_scope_items(items: List, later_beats: List[Dict], default_status: str) -> List[Dict]:
    by_id = {beat.get("subepisode_id"): beat for beat in later_beats}
    normalized = []
    for item in items:
        if isinstance(item, dict):
            beat_id = item.get("beat_id") or item.get("subepisode_id")
            beat = by_id.get(beat_id, {})
            normalized.append({
                "beat_id": beat_id,
                "title": item.get("title") or beat.get("title", ""),
                "reason": item.get("reason") or f"Marked {default_status} by dependency classifier.",
                "shared_characters": item.get("shared_characters", []),
                "recommendation": item.get("recommendation") or ("very_need_to_revise" if default_status == "reconsider" else "preserve"),
                "selected_by_default": item.get("selected_by_default", default_status == "reconsider"),
            })
        else:
            beat_id = str(item)
            beat = by_id.get(beat_id, {})
            normalized.append({
                "beat_id": beat_id,
                "title": beat.get("title", ""),
                "reason": f"Marked {default_status} by dependency classifier.",
                "shared_characters": [],
                "recommendation": "very_need_to_revise" if default_status == "reconsider" else "preserve",
                "selected_by_default": default_status == "reconsider",
            })
    return normalized


def _enforce_character_overlap_scope(scope: Dict, fallback: Dict) -> Dict:
    fallback_reconsider = {item.get("beat_id"): item for item in fallback.get("reconsider", []) if item.get("beat_id")}
    fallback_preserve = {item.get("beat_id"): item for item in fallback.get("preserve", []) if item.get("beat_id")}
    known_ids = set(fallback_reconsider) | set(fallback_preserve)
    reconsider_by_id = {
        item.get("beat_id"): item
        for item in scope.get("reconsider", [])
        if item.get("beat_id") in known_ids
    }
    preserve_by_id = {
        item.get("beat_id"): item
        for item in scope.get("preserve", [])
        if item.get("beat_id") in known_ids
    }

    for beat_id, item in fallback_preserve.items():
        existing = preserve_by_id.get(beat_id) or reconsider_by_id.pop(beat_id, None) or item
        existing["recommendation"] = "preserve"
        existing["selected_by_default"] = False
        existing["shared_characters"] = []
        existing["reason"] = item.get("reason") or "No focal character overlap with the revised beat."
        preserve_by_id[beat_id] = existing

    for beat_id, item in fallback_reconsider.items():
        if beat_id in preserve_by_id:
            existing = preserve_by_id[beat_id]
            existing["shared_characters"] = existing.get("shared_characters") or item.get("shared_characters", [])
            existing["reason"] = existing.get("reason") or item.get("reason")
            reconsider_by_id.pop(beat_id, None)
            continue
        existing = reconsider_by_id.get(beat_id) or item
        existing["shared_characters"] = existing.get("shared_characters") or item.get("shared_characters", [])
        existing["reason"] = existing.get("reason") or item.get("reason")
        recommendation = existing.get("recommendation") or item.get("recommendation") or "less_need_to_revise"
        if recommendation != "very_need_to_revise":
            recommendation = "less_need_to_revise"
            existing["selected_by_default"] = False
        else:
            existing["selected_by_default"] = existing.get("selected_by_default", True)
        existing["recommendation"] = recommendation
        reconsider_by_id[beat_id] = existing
    preserve_by_id = {beat_id: item for beat_id, item in preserve_by_id.items() if beat_id not in reconsider_by_id}
    scope["reconsider"] = list(reconsider_by_id.values())
    scope["preserve"] = list(preserve_by_id.values())
    return scope


def _candidate_reconsider_ids(candidate: Dict) -> set:
    analysis = candidate.get("dependency_analysis") if isinstance(candidate, dict) else {}
    if not isinstance(analysis, dict):
        return set()
    preserve_ids = {
        item.get("beat_id")
        for item in analysis.get("preserve", [])
        if isinstance(item, dict) and item.get("beat_id")
    }
    reconsider_ids = {
        item.get("beat_id")
        for item in analysis.get("reconsider", [])
        if (
            isinstance(item, dict)
            and item.get("beat_id")
            and item.get("recommendation") != "preserve"
        )
    }
    return reconsider_ids - preserve_ids


def _revision_scope_maps(beats: List[Dict]) -> Dict[str, Dict]:
    result = {}
    for beat in beats:
        pending = beat.get("candidate_revision") or beat.get("accepted_revision") or {}
        if not pending:
            continue
        scope = pending.get("dependency_analysis") or {}
        direct = scope.get("direct_target") or {}
        if direct.get("beat_id"):
            result[direct["beat_id"]] = {"status": "target", **direct}
        for item in scope.get("reconsider", []):
            beat_id = item.get("beat_id")
            if beat_id:
                result[beat_id] = {"status": "reconsider", **item}
        for item in scope.get("preserve", []):
            beat_id = item.get("beat_id")
            if beat_id and beat_id not in result:
                result[beat_id] = {"status": "preserve", **item}
    return result


def _subepisode_story(sub_base: Path) -> str:
    if _read_json(sub_base / 'init/director.json', {}).get('status') == 'cancelled':
        return ''
    accepted_marker = _read_json(sub_base / "candidate" / "accepted.json", {})
    rejected_marker = _read_json(sub_base / "candidate" / "rejected.json", {})
    if rejected_marker.get("rejected"):
        return (
            _read_text(sub_base / "final" / "story.txt")
            or _read_text(sub_base / "draft" / "story.txt")
        )
    if accepted_marker.get("accepted"):
        return (
            _read_text(sub_base / "final" / "story.txt")
            or _read_text(sub_base / "candidate" / "story.txt")
            or _read_text(sub_base / "draft" / "story.txt")
        )
    return (
        _read_text(sub_base / "final" / "story.txt")
        or _read_text(sub_base / "draft" / "story.txt")
    )


def build_story_timeline(saga_id: str, episode_id: str = "") -> Dict:
    from storygraph.scenes import beat_view, current_place
    episodes_root = _saga_base(saga_id) / "episodes"
    episode_ids = [episode_id] if episode_id else _list_dirs(episodes_root)
    nodes = []
    beats = []
    edges = []

    for ep_index, ep_id in enumerate(episode_ids, start=1):
        ep_base = _episode_base(saga_id, ep_id)
        if not ep_base.is_dir():
            continue
        director = _read_json(ep_base / "init" / "director.json", {})
        episode_node_id = f"episode:{ep_id}"
        nodes.append({
            "id": episode_node_id,
            "type": "episode",
            "title": director.get("episode_title") or ep_id,
            "summary": director.get("episode_intent", ""),
            "status": "episode",
            "ref": {"saga_id": saga_id, "episode_id": ep_id, "subepisode_id": ""},
        })

        previous_main_id = episode_node_id
        beat_node_ids = {}
        current_episode_beats = []
        timeline_scope = _revision_scope_maps(_episode_beats(saga_id, ep_id))
        sub_ids = _list_dirs(ep_base / "subepisodes")
        for beat_index, sub_id in enumerate(sub_ids, start=1):
            sub_base = _sub_base(saga_id, ep_id, sub_id)
            brief = _read_json(sub_base / "init" / "director.json", {})
            story = _subepisode_story(sub_base)
            draft_story = _read_text(sub_base / "draft" / "story.txt")
            final_story = _read_text(sub_base / "final" / "story.txt")
            pending = _read_json(sub_base / "candidate" / "revision.json", {})
            accepted_marker = _read_json(sub_base / "candidate" / "accepted.json", {})
            rejected_marker = _read_json(sub_base / "candidate" / "rejected.json", {})
            has_pending_candidate = bool(pending) and not accepted_marker.get("accepted") and not rejected_marker.get("rejected")
            dependency = timeline_scope.get(sub_id, {})
            brief_status = brief.get("status", "draft")
            status = (
                brief_status
                if brief_status == "auto_revised"
                else dependency.get("status") or ("candidate" if has_pending_candidate else brief_status)
            )
            beat = {
                "id": f"beat:{ep_id}:{sub_id}",
                "node_id": f"subepisode:{ep_id}:{sub_id}",
                "type": "beat",
                "beat_id": sub_id,
                "beat_index": brief.get("beat_index", beat_index),
                "display_label": brief.get("display_label") or f"Beat {brief.get('beat_index', beat_index)}",
                "episode_id": ep_id,
                "subepisode_id": sub_id,
                "title": brief.get("title") or f"Beat {beat_index}",
                "summary": brief.get("summary") or _summary(story),
                "story": story,
                "draft_story": draft_story,
                "final_story": final_story,
                "candidate_story": pending.get("story", "") if has_pending_candidate else "",
                "candidate_revision": pending if has_pending_candidate else {},
                "accepted_revision": brief.get("accepted_revision") or (accepted_marker if isinstance(accepted_marker, dict) else {}),
                "status": status,
                "participants": brief.get("characters", []),
                "scene_location": current_place(brief, story),
                "attributes": beat_view(brief, story),
                "character_state_delta": brief.get("character_state_delta", {}),
                "character_state_snapshot": brief.get("character_state_snapshot") or brief.get("character_state_delta", {}),
                "collected_info": brief.get("collected_info", {}),
                "dependency": dependency.get("reason", ""),
                "shared_characters": dependency.get("shared_characters", []),
                "parent_beat_id": brief.get("parent_beat_id", ""),
                "branch_from": brief.get("branch_from", ""),
                "branch_id": brief.get("branch_id", "main"),
                "branch_label": brief.get("branch_label", "Main"),
                "branch_root": brief.get("branch_root", ""),
                "branch_origin": brief.get("branch_origin", ""),
                "branch_step": brief.get("branch_step", 0),
                "story_source": "candidate" if has_pending_candidate else ("final_story" if (sub_base / "final" / "story.txt").is_file() else "draft"),
                "ref": {"saga_id": saga_id, "episode_id": ep_id, "subepisode_id": sub_id, "beat_id": sub_id},
            }
            beats.append(beat)
            current_episode_beats.append(beat)
            nodes.append({**beat, "id": beat["node_id"]})
            beat_node_ids[sub_id] = beat["node_id"]

        for beat in current_episode_beats:
            node_id = beat["node_id"]
            parent_id = beat.get("parent_beat_id", "")
            branch_from = beat.get("branch_from", "")
            if branch_from and branch_from in beat_node_ids:
                edges.append({
                    "from": beat_node_ids[branch_from],
                    "to": node_id,
                    "type": "branch_from",
                    "branch_id": beat.get("branch_id"),
                    "branch_label": beat.get("branch_label"),
                })
            elif parent_id and parent_id in beat_node_ids:
                edges.append({
                    "from": beat_node_ids[parent_id],
                    "to": node_id,
                    "type": "continues_on_branch" if beat.get("branch_id") != "main" else "next_beat",
                    "branch_id": beat.get("branch_id"),
                    "branch_label": beat.get("branch_label"),
                })
            elif beat.get("branch_id") == "main":
                edges.append({"from": previous_main_id, "to": node_id, "type": "next_beat", "branch_id": "main"})
                previous_main_id = node_id

    episode_memory = {}
    workspace_version = 0
    if episode_id:
        episode_data = _load_episode(saga_id, episode_id)
        episode_memory = episode_data.get("agent_memory", {})
        workspace_version = int((episode_data.get("memory") or {}).get("workspace_version") or 0)
    branch_map = {
        "main": {
            "branch_id": "main",
            "branch_label": "Main",
            "branch_root": "",
            "branch_root_label": "",
        }
    }
    for beat in beats:
        branch_id = beat.get("branch_id", "main")
        if not branch_id or branch_id == "main":
            continue
        root_id = beat.get("branch_root") or beat.get("branch_from") or ""
        branch_map.setdefault(branch_id, {
            "branch_id": branch_id,
            "branch_label": beat.get("branch_label") or "Branch",
            "branch_root": root_id,
            "branch_root_label": "",
        })
        if root_id:
            root_beat = next((item for item in beats if item.get("beat_id") == root_id or item.get("subepisode_id") == root_id), None)
            if root_beat:
                branch_map[branch_id]["branch_root_label"] = root_beat.get("display_label") or root_beat.get("title", "")

    available_cast = {}
    if episode_id:
        from storygraph.cast import episode_for_path
        from storygraph.legacy import _lineage
        source_beats = _episode_beats(saga_id, episode_id)
        for branch in branch_map:
            rows = _lineage([{'id': b['subepisode_id'], 'meta': b} for b in source_beats], branch) if source_beats else []
            visible = episode_for_path(episode_data, [r['meta'] for r in rows], branch)
            available_cast[branch] = [p['name'] for p in visible['ocs']]
    return {
        "saga_id": saga_id,
        "episode_id": episode_id,
        "workspace_version": workspace_version,
        "available_cast_by_branch": available_cast,
        "nodes": nodes,
        "beats": beats,
        "edges": edges,
        "branches": list(branch_map.values()),
        "agent_memory": episode_memory,
        "episode_context": _compact_episode_context(episode_data) if episode_id else {},
        "episode_profiles": episode_data.get('ocs', []) if episode_id else [],
        "locations": episode_data.get('locations', []) if episode_id else [],
    }


def load_director_context(saga_id: str, episode_id: str = "", subepisode_id: str = "") -> Dict:
    episode = _load_episode(saga_id, episode_id) if episode_id else {}
    subepisode = {}
    final_story = ""
    if episode_id and subepisode_id:
        episode = _episode_at_beat(saga_id, episode_id, subepisode_id)
        sub_base = _sub_base(saga_id, episode_id, subepisode_id)
        subepisode = {
            "brief": _read_json(sub_base / "init" / "director.json", {}),
            "memory": _read_json(sub_base / "memory" / "global.json", {}),
        }
        final_story = _subepisode_story(sub_base)
    return {"episode": episode, "subepisode": subepisode, "final_story": final_story}


def build_storage_manifest(saga_id: str, episode_id: str = "", subepisode_id: str = "") -> Dict:
    root = _saga_base(saga_id)
    manifest = {
        "workspace_root": str(Path(SESS_ROOT).resolve()),
        "saga_dir": str(root),
        "exists": root.is_dir(),
        "episodes": [],
    }
    episode_ids = [episode_id] if episode_id else _list_dirs(root / "episodes")
    for ep_id in episode_ids:
        ep_base = _episode_base(saga_id, ep_id)
        if not ep_base.is_dir():
            continue
        ep_item = {
            "episode_id": ep_id,
            "episode_dir": str(ep_base),
            "files": {
                "director": str(ep_base / "init" / "director.json"),
                "world": str(ep_base / "init" / "world.json"),
                "ocs": str(ep_base / "init" / "ocs.json"),
                "global_memory": str(ep_base / "memory" / "global.json"),
            },
            "subepisodes": [],
        }
        sub_ids = [subepisode_id] if subepisode_id else _list_dirs(ep_base / "subepisodes")
        for sub_id in sub_ids:
            sub_base = _sub_base(saga_id, ep_id, sub_id)
            if not sub_base.is_dir():
                continue
            ep_item["subepisodes"].append({
                "subepisode_id": sub_id,
                "subepisode_dir": str(sub_base),
                "files": {
                    "brief": str(sub_base / "init" / "director.json"),
                    "draft_story": str(sub_base / "draft" / "story.txt"),
                    "final_story": str(sub_base / "final" / "story.txt"),
                    "candidate_revision": str(sub_base / "candidate" / "revision.json"),
                    "candidate_story": str(sub_base / "candidate" / "story.txt"),
                    "memory": str(sub_base / "memory" / "global.json"),
                    "turns_dir": str(sub_base / "turns"),
                },
            })
        manifest["episodes"].append(ep_item)
    return manifest


def director_chat(message: str, saga_id: str = "", episode_id: str = "", subepisode_id: str = "", mode: str = "general") -> Dict:
    context = load_director_context(saga_id, episode_id, subepisode_id) if saga_id and episode_id else {}
    fallback = {
        "prompt": "Continue with one concrete character decision that follows the current clue, preserves unresolved trust, and introduces a new tension for the next beat.",
        "reason": "Fallback prompt based on revision-aware continuation rules.",
    }
    out = _call_llm_json(
        "You are a director assistant for a revision-aware OC narrative workspace. "
        "Return STRICT JSON only with keys: prompt, reason. "
        "Write one concise English author prompt for the Continue operation. "
        "The prompt must be 1-2 sentences, story-facing, and directly usable by the author. "
        "Do not mention JSON, workspace mechanics, API, or system internals.",
        json.dumps({
            "author_request": message,
            "mode": mode,
            "context": context,
            "task": "Suggest the next Continue prompt from the selected beat and current character states.",
        }, ensure_ascii=False),
        fallback,
        max_tokens=600,
    )
    prompt = str(out.get("prompt") or fallback["prompt"]).strip()
    return {
        "reply": prompt,
        "prompt": prompt,
        "reason": out.get("reason", ""),
        "message": message,
        "context": {"saga_id": saga_id, "episode_id": episode_id, "subepisode_id": subepisode_id},
        "llm_used": out.get("llm_used", False),
        "llm_error": out.get("llm_error", ""),
    }


def rewrite_story(
    saga_id: str,
    episode_id: str,
    subepisode_id: str,
    instruction: str,
    selected_characters: Optional[List[str]] = None,
    target_words: int = 800,
    style: str = "dialogue_forward",
) -> Dict:
    sub_base = _sub_base(saga_id, episode_id, subepisode_id)
    if not sub_base.is_dir():
        raise RuntimeError("Subepisode not found.")
    current = _subepisode_story(sub_base)
    all_beats = _episode_beats(saga_id, episode_id)
    target_brief = _read_json(sub_base / "init" / "director.json", {})
    target_index = target_brief.get("beat_index", 0)
    target_characters = selected_characters or target_brief.get("characters", [])
    target = {
        "subepisode_id": subepisode_id,
        "beat_index": target_index,
        "title": target_brief.get("title", "Target Beat"),
        "summary": target_brief.get("summary", ""),
        "characters": target_characters,
        "original_characters": target_brief.get("characters", []),
        "story": current,
        "commitments": target_brief.get("commitments", []),
        "character_state_delta": target_brief.get("character_state_delta", {}),
        "branch_id": target_brief.get("branch_id", "main"),
        "branch_label": target_brief.get("branch_label", "Main"),
    }
    same_timeline = _same_timeline_beats(all_beats, target, include_target=False)
    later_beats = [beat for beat in same_timeline if int(beat.get("beat_index") or 0) > int(target_index or 0)]
    episode = _episode_at_beat(saga_id, episode_id, subepisode_id)
    from storygraph.cast import validate_focal_characters
    validate_focal_characters(episode, target_characters)
    scope = _revision_scope(instruction, target, later_beats)

    fallback_candidate = (
        f"{current.strip()}\n\n"
        f"The same event now carries a different pressure: {instruction.strip().rstrip('.')}. "
        "The character interaction turns more guarded, and the relationship state becomes visible through what is said, "
        "what is withheld, and which detail is treated as evidence rather than comfort."
    ).strip()
    from storygraph.scenes import SCENE_PROMPT, clean_details
    generation = _call_llm_json(
        "You rewrite one selected story beat in a revision-aware OC narrative workspace. "
        "Return STRICT JSON only with keys: title, story, change_notes, character_state_delta. "
        "The story field must be polished English narrative prose, 180-280 words, 4 short paragraphs. "
        "Prioritize dramatizing the requested revision. Do not explain the revision; turn it into scene prose. "
        "Do not mention author intent, prompt, instruction, system, workspace, JSON, or beat mechanics inside the story. "
        "Preserve the target beat's concrete event unless the revision explicitly contradicts it. "
        "Focus on character interaction, visible action, relationship state, and what changes in the focal character's interpretation. "
        "Use concrete sensory detail, specific objects, and dialogue when another character is present. "
        "character_state_delta must be an object keyed by focal character name; values may include "
        "goal, emotion, location, relationship, knowledge, attitude, or intent. "
        "Do not rewrite unrelated later beats inside the story field." + SCENE_PROMPT,
        json.dumps({
            "revision_instruction": instruction,
            "target_beat": target,
            "dependency_scope": scope,
            "selected_oc_profiles": _compact_oc_profiles(episode, target_characters),
            "current_character_states": _current_character_states(episode, target_characters),
            "style": style,
        }, ensure_ascii=False),
        {
            "title": "Candidate Revision",
            "story": fallback_candidate,
            "change_notes": "Direct target updated; downstream beats classified for reconsider/preserve.",
            "character_state_delta": {},
        },
        max_tokens=2600,
    )
    if not generation.get("llm_used") and not ALLOW_STORY_FALLBACK:
        raise RuntimeError(f"LLM revision failed: {generation.get('llm_error', 'unknown error')}")
    candidate = _clean_story_text(generation.get("story") or fallback_candidate)
    if _story_has_meta_leak(candidate) or _word_count(candidate) < 140:
        candidate = fallback_candidate
    payload = {
        "title": generation.get("title", "Candidate Revision"),
        "story": candidate,
        "scene_details": clean_details(candidate, generation.get("scene_details")),
        "instruction": instruction,
        "change_notes": generation.get("change_notes", "Direct target updated; dependent later beats require review before commit."),
        "dependency_analysis": scope,
        "selected_characters": target_characters,
        "character_state_delta": generation.get("character_state_delta", {}),
        "target_words": target_words,
        "style": style,
        "storage": {
            "candidate_json": str(sub_base / "candidate" / "revision.json"),
            "candidate_story": str(sub_base / "candidate" / "story.txt"),
        },
        "llm_used": generation.get("llm_used", False),
        "llm_error": generation.get("llm_error", ""),
        "created_at": _now(),
    }
    _clear_candidate_markers(sub_base)
    _write_json(sub_base / "candidate" / "revision.json", payload)
    _write_text(sub_base / "candidate" / "story.txt", candidate)
    return payload


def _propagate_revision_to_beat(
    saga_id: str,
    episode_id: str,
    beat_id: str,
    source_candidate: Dict,
) -> Dict:
    sub_base = _sub_base(saga_id, episode_id, beat_id)
    if not sub_base.is_dir():
        return {"beat_id": beat_id, "updated": False, "error": "Beat not found."}

    brief = _read_json(sub_base / "init" / "director.json", {})
    current = _subepisode_story(sub_base)
    characters = brief.get("characters", [])
    episode = _episode_at_beat(saga_id, episode_id, beat_id)
    fallback_story = (
        f"{current.strip()}\n\n"
        "After the earlier revision, the same event is reinterpreted through the updated relationship state. "
        "The scene keeps its original concrete outcome, but the characters now act with the new suspicion, caution, or withheld knowledge established upstream."
    ).strip()
    from storygraph.scenes import SCENE_PROMPT
    generation = _call_llm_json(
        "You update a downstream story beat after an earlier accepted revision in a revision-aware OC narrative workspace. "
        "Return STRICT JSON only with keys: title, story, change_notes, character_state_delta. "
        "The story field must be polished English narrative prose, 180-280 words, 4 short paragraphs. "
        "Preserve the downstream beat's main event unless it directly contradicts the accepted upstream revision. "
        "Make the effect of the upstream revision visible through character behavior, withheld information, trust, suspicion, goals, or interpretation. "
        "Write the result as an actual scene, not as analysis, summary, or workflow description. "
        "Use concrete sensory detail, specific objects, and dialogue when another character is present. "
        "Do not mention author intent, prompt, instruction, system, workspace, JSON, or beat mechanics." + SCENE_PROMPT,
        json.dumps({
            "accepted_upstream_revision": {
                "instruction": source_candidate.get("instruction", ""),
                "story": source_candidate.get("story", ""),
                "character_state_delta": source_candidate.get("character_state_delta", {}),
            },
            "downstream_beat": {
                "beat_id": beat_id,
                "title": brief.get("title", ""),
                "characters": characters,
                "current_story": current,
                "commitments": brief.get("commitments", []),
            },
            "selected_oc_profiles": _compact_oc_profiles(episode, characters),
            "current_character_states": _current_character_states(episode, characters),
        }, ensure_ascii=False),
        {
            "title": brief.get("title", "Updated Beat"),
            "story": fallback_story,
            "change_notes": "Downstream beat updated to reflect the accepted upstream revision.",
            "character_state_delta": {},
        },
        max_tokens=2600,
    )
    if not generation.get("llm_used") and not ALLOW_STORY_FALLBACK:
        raise RuntimeError(f"LLM downstream revision failed for {beat_id}: {generation.get('llm_error', 'unknown error')}")

    story = _clean_story_text(generation.get("story") or fallback_story)
    if _story_has_meta_leak(story) or _word_count(story) < 130:
        story = fallback_story
    delta = generation.get("character_state_delta", {})
    if not isinstance(delta, dict):
        delta = {}

    _write_text(sub_base / "final" / "story.txt", story)
    _save_revision_scene(brief, generation, story, episode)
    brief["status"] = "auto_revised"
    brief["auto_revised_at"] = _now()
    brief["auto_revision_source"] = source_candidate.get("instruction", "")
    brief["summary"] = _summary(story)
    if delta:
        brief["character_state_delta"] = delta
    brief["character_state_snapshot"] = _state_snapshot_from_delta(episode, characters, delta)
    brief["collected_info"] = _collected_info(story, brief.get("commitments", []), delta, characters)
    _write_json(sub_base / "init" / "director.json", brief)
    _apply_character_state_delta(
        saga_id,
        episode_id,
        characters,
        delta,
        story,
        f"Auto revised {brief.get('display_label', beat_id)}",
    )
    return {
        "beat_id": beat_id,
        "display_label": brief.get("display_label", ""),
        "title": generation.get("title") or brief.get("title", ""),
        "updated": True,
        "story": story,
        "change_notes": generation.get("change_notes", ""),
        "llm_used": generation.get("llm_used", False),
        "llm_error": generation.get("llm_error", ""),
    }


def _save_revision_scene(brief, source, story, episode):
    from storygraph.scenes import clean_details, suggested_place
    brief['scene_details'] = clean_details(story, source.get('scene_details'))
    brief.pop('scene_points', None)
    if brief.get('scene_location', {}).get('status') != 'confirmed':
        brief['scene_location'] = suggested_place(brief['scene_details'], episode.get('locations', [])) or {}


def accept_revision(
    saga_id: str,
    episode_id: str,
    subepisode_id: str,
    propagate_beat_ids: Optional[List[str]] = None,
) -> Dict:
    sub_base = _sub_base(saga_id, episode_id, subepisode_id)
    candidate = _read_json(sub_base / "candidate" / "revision.json", {})
    if not candidate:
        story = _subepisode_story(sub_base)
    else:
        story = candidate.get("story", "")

    _write_text(sub_base / "final" / "story.txt", story)
    brief = _read_json(sub_base / "init" / "director.json", {})
    brief["status"] = "accepted"
    if candidate:
        _save_revision_scene(brief, candidate, story, _load_episode(saga_id, episode_id))
    brief["accepted_revision_at"] = _now()
    if candidate.get("character_state_delta"):
        brief["character_state_delta"] = candidate.get("character_state_delta", {})
    brief["accepted_revision"] = {
        key: value for key, value in candidate.items()
        if key in {"title", "instruction", "change_notes", "dependency_analysis", "selected_characters", "character_state_delta", "created_at"}
    }
    snapshot = _state_snapshot_from_delta(
        _load_episode(saga_id, episode_id),
        brief.get("characters", []),
        candidate.get("character_state_delta", {}),
    )
    brief["character_state_snapshot"] = snapshot
    brief["collected_info"] = _collected_info(
        story,
        brief.get("commitments", []),
        candidate.get("character_state_delta", {}),
        brief.get("characters", []),
    )
    _write_json(sub_base / "init" / "director.json", brief)

    ep_base = _episode_base(saga_id, episode_id)
    global_mem = _read_json(ep_base / "memory" / "global.json", {"facts": [], "commitments": []})
    global_mem["workspace_version"] = int(global_mem.get("workspace_version") or 0) + 1
    _write_json(ep_base / "memory" / "global.json", global_mem)

    _apply_character_state_delta(
        saga_id,
        episode_id,
        brief.get("characters", []),
        candidate.get("character_state_delta", {}),
        story,
        f"Accepted revision {brief.get('display_label', subepisode_id)}",
    )

    marker = sub_base / "candidate" / "accepted.json"
    _write_json(marker, {"accepted": True, "accepted_at": _now()})
    all_beats = _episode_beats(saga_id, episode_id)
    target_for_scope = _find_beat(all_beats, subepisode_id) or {
        "subepisode_id": subepisode_id,
        "beat_index": brief.get("beat_index", 0),
        "branch_id": brief.get("branch_id", "main"),
    }
    target_characters = set(brief.get("characters") or candidate.get("selected_characters") or [])
    candidate_reconsider_ids = _candidate_reconsider_ids(candidate)
    allowed_propagation = {
        beat.get("subepisode_id")
        for beat in _same_timeline_beats(all_beats, target_for_scope, include_target=False)
        if int(beat.get("beat_index") or 0) > int(brief.get("beat_index") or 0)
        and target_characters.intersection(set(beat.get("characters") or []))
        and beat.get("subepisode_id") in candidate_reconsider_ids
    }
    propagated = []
    for beat_id in propagate_beat_ids or []:
        if beat_id and beat_id in allowed_propagation:
            propagated.append(_propagate_revision_to_beat(saga_id, episode_id, beat_id, candidate))
    return {
        "accepted": True,
        "story": story,
        "title": brief.get("title", "Accepted Revision"),
        "propagated": propagated,
        "workspace_message": "Candidate committed. Future operations continue from the accepted story state.",
    }


def reject_revision(saga_id: str, episode_id: str, subepisode_id: str) -> Dict:
    sub_base = _sub_base(saga_id, episode_id, subepisode_id)
    candidate = _read_json(sub_base / "candidate" / "revision.json", {})
    if not candidate:
        return {"rejected": False, "message": "No pending candidate to reject."}

    _write_json(sub_base / "candidate" / "rejected.json", {
        "rejected": True,
        "rejected_at": _now(),
        "message": "Candidate discarded. Accepted/draft story remains unchanged.",
    })
    return {
        "rejected": True,
        "story": _subepisode_story(sub_base),
        "message": "Candidate discarded. Timeline rolled back to the current accepted story.",
    }


def create_branch_from_revision(
    saga_id: str,
    episode_id: str,
    subepisode_id: str,
    branch_label: str = "",
    propagate_beat_ids: Optional[List[str]] = None,
) -> Dict:
    target_base = _sub_base(saga_id, episode_id, subepisode_id)
    candidate = _read_json(target_base / "candidate" / "revision.json", {})
    if not candidate:
        raise RuntimeError("No pending revision candidate. Run Revise before creating a revision branch.")

    all_beats = _episode_beats(saga_id, episode_id)
    target = _find_beat(all_beats, subepisode_id)
    if not target:
        raise RuntimeError("Revision target beat not found.")

    target_index = int(target.get("beat_index") or 0)
    source_tail = _same_timeline_beats(all_beats, target, include_target=True)
    if not source_tail:
        source_tail = [target]

    branch_order = len({
        beat.get("branch_id")
        for beat in all_beats
        if beat.get("branch_root") == subepisode_id and beat.get("branch_id")
    }) + 1
    branch_id = f"branch_rev_{subepisode_id}_{branch_order}_{uuid.uuid4().hex[:4]}"
    label = branch_label or f"Branch {target_index}-{branch_order}"
    display_suffix = branch_order
    target_characters = set(target.get("characters") or candidate.get("selected_characters") or [])
    candidate_reconsider_ids = _candidate_reconsider_ids(candidate)
    source_tail_ids = {
        beat.get("subepisode_id")
        for beat in source_tail
        if beat.get("subepisode_id") == subepisode_id
        or (
            target_characters.intersection(set(beat.get("characters") or []))
            and beat.get("subepisode_id") in candidate_reconsider_ids
        )
    }
    propagate_source_ids = set(propagate_beat_ids or []).intersection(source_tail_ids)
    new_ids = []
    source_to_new_id = {}
    previous_new_id = ""

    for offset, source in enumerate(source_tail, start=1):
        new_id = _subepisode_id(len(_list_dirs(_episode_base(saga_id, episode_id) / "subepisodes")), prefix="branch")
        source_base = _sub_base(saga_id, episode_id, source["subepisode_id"])
        new_base = _sub_base(saga_id, episode_id, new_id)
        new_story = candidate.get("story", "") if source["subepisode_id"] == subepisode_id else source.get("story", "")
        new_brief = dict(_read_json(source_base / "init" / "director.json", {}))
        new_brief.update({
            "subepisode_id": new_id,
            "beat_index": source.get("beat_index", target_index + offset - 1),
            "display_label": f"Beat {source.get('beat_index', target_index + offset - 1)}-{display_suffix}",
            "parent_beat_id": previous_new_id or subepisode_id,
            "branch_from": subepisode_id if offset == 1 else "",
            "branch_id": branch_id,
            "branch_label": label,
            "branch_order": display_suffix,
            "branch_root": subepisode_id,
            "branch_origin": source["subepisode_id"],
            "status": "accepted_branch",
            "created_at": _now(),
        })
        if source["subepisode_id"] == subepisode_id:
            new_brief["title"] = _clean_beat_title(candidate.get("title") or new_brief.get("title") or "Branch Revision")
            new_brief["summary"] = _summary(new_story)
            _save_revision_scene(new_brief, candidate, new_story, _load_episode(saga_id, episode_id))
            new_brief["character_state_delta"] = candidate.get("character_state_delta", {})
            new_brief["character_state_snapshot"] = _state_snapshot_from_delta(
                _load_episode(saga_id, episode_id),
                new_brief.get("characters", []),
                candidate.get("character_state_delta", {}),
            )
            new_brief["collected_info"] = _collected_info(
                new_story,
                new_brief.get("commitments", []),
                candidate.get("character_state_delta", {}),
                new_brief.get("characters", []),
            )
            new_brief["branch_revision_instruction"] = candidate.get("instruction", "")

        _write_json(new_base / "init" / "director.json", new_brief)
        _write_json(new_base / "memory" / "global.json", _read_json(source_base / "memory" / "global.json", {"facts": []}))
        _write_text(new_base / "draft" / "story.txt", new_story)
        _write_text(new_base / "final" / "story.txt", new_story)
        new_ids.append(new_id)
        source_to_new_id[source["subepisode_id"]] = new_id
        previous_new_id = new_id

    propagated = []
    for source_id in propagate_source_ids:
        new_id = source_to_new_id.get(source_id)
        if new_id and new_id != new_ids[0]:
            propagated.append(_propagate_revision_to_beat(saga_id, episode_id, new_id, candidate))

    ep_base = _episode_base(saga_id, episode_id)
    global_mem = _read_json(ep_base / "memory" / "global.json", {"facts": [], "commitments": []})
    global_mem["workspace_version"] = int(global_mem.get("workspace_version") or 0) + 1
    global_mem.setdefault("facts", []).append(f"{label} created from {target.get('display_label', subepisode_id)}.")
    _write_json(ep_base / "memory" / "global.json", global_mem)
    _write_json(target_base / "candidate" / "branched.json", {
        "branched": True,
        "branch_id": branch_id,
        "branch_label": label,
        "created_subepisodes": new_ids,
        "propagated": propagated,
        "created_at": _now(),
    })
    _write_json(target_base / "candidate" / "rejected.json", {
        "rejected": True,
        "rejected_at": _now(),
        "message": "Candidate materialized as a branch; main path remains unchanged.",
    })

    return {
        "branched": True,
        "branch_id": branch_id,
        "branch_label": label,
        "branch_root": subepisode_id,
        "created_subepisodes": new_ids,
        "propagated": propagated,
        "first_subepisode_id": new_ids[0] if new_ids else "",
        "message": "Revision candidate saved as a new branch. Main timeline remains unchanged.",
    }
