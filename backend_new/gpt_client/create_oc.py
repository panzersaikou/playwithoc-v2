import json, os, time

try:
    from jsonschema import validate, ValidationError
except Exception:
    validate = None
    ValidationError = ValueError


def _call_single_json(*args, **kwargs):
    from gpt_client.llm_client import call_single_json
    return call_single_json(*args, **kwargs)


def generate_oc(description):
    # prompt = f"""
    #     You are an expert character designer for serialized fiction.
    #     Output strict JSON only in English.

    #     User description:
    #     {description}

    #     Create a character card that is optimized for dialogue-heavy story scenes.

    #     Required JSON:
    #     {{
    #     "name": "string",
    #     "gender": "string",
    #     "age": "string",
    #     "appearance": "short sentences; include distinctive visual traits or the first impression this character gives others",
    #     "ability": "short sentences; include practical skills or powers and how they tend to be used in a scene",
    #     "personality": "short sentences; include temperament, or social behavior, emotional triggers, and speaking style under stress"
    #     }}

    #     Rules:
    #     - Fill every field even if the user gives limited input.
    #     - Keep everything in natural English.
    #     - Avoid generic phrases and stock anime clichés.
    #     - Make the character feel usable in a story, not like a wiki entry.
    #     - Return JSON only.
    #     """
    prompt = f"""
        You are an expert character designer for serialized fiction.
        Output strict JSON only in English.

        User description:
        {description}

        Create a compact character card for dialogue-heavy story scenes.

        Required JSON:
        {{
        "name": "string",
        "gender": "string",
        "age": "string",
        "appearance": "one short sentence, visible appearance only; include 1-2 distinctive traits and the first impression they give",
        "ability": "one short sentence, only the character's main practical skill or power and its typical use in a scene",
        "personality": "one short sentence, 2-3 key traits plus how they speak under stress"
        }}

        Rules:
        - Fill every field even if the input is minimal.
        - Keep everything in natural English.
        - Be concise and concrete.
        - Do not write backstory, lore, or extra explanation.
        - Do not use long descriptive phrases.
        - Avoid generic clichés and exaggerated anime-style wording.
        - Make the character immediately usable in a story scene.
        - Keep each field brief: around 8-20 words.
        - Return JSON only.
        """
    try:
        return _call_single_json(
            "You are a character design expert. Return strict JSON in English only.",
            prompt,
            max_tokens=900,
            temperature=0.55,
        )
    except Exception as e:
        return {"error": str(e)}




WORLD_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type":"string"},
        "theme": {"type":"string"},
        "era": {"type":"string"},
        "locations": {"type":"string"},
        "world_rules": {"type":"string"},
        "visual_style": {"type":"string"}
    },
    "required": ["name","theme","era","locations","world_rules","visual_style"],
    "additionalProperties": False
}


def _short_text(text: str, limit: int = 120) -> str:
    clean = " ".join((text or "").split())
    return clean[:limit] + ("..." if len(clean) > limit else "")


def _fallback_world(description: str) -> dict:
    text = (description or "A flexible story world for OC-driven narrative scenes.").strip()
    lowered = text.lower()
    name = "Warehouse Mystery" if "warehouse" in lowered else "Story World"
    theme = _short_text(text, 90)
    locations = "warehouse, archive room, industrial district" if "warehouse" in lowered else "primary scene, secondary lead location, private conversation space"
    return {
        "name": name,
        "theme": theme,
        "era": "near future" if "future" in lowered else "contemporary",
        "locations": locations,
        "world_rules": "Keep world details broad; story beats decide concrete events and relationship changes.",
        "visual_style": "grounded cinematic mystery",
        "llm_used": False,
    }


def generate_world(description):
    if os.getenv("WORLD_USE_LLM", "0").lower() not in {"1", "true", "yes"}:
        return _fallback_world(description)

    # 加一个 nonce 让模型更“在意”这次输入（降低复读旧模板概率）
    nonce = str(int(time.time()*1000))

    user_prompt = f"""
Return a **single-line** JSON object that STRICTLY matches this schema (no code fences, no comments, no line breaks):
{{"name":"string","theme":"string","era":"string","locations":"string","world_rules":"string","visual_style":"string"}}

Rules:
- Mirror the user's description faithfully; no stock phrases, no placeholders.
- English only (translate if needed).
- Do not invent the same wording as prior answers.
- One line JSON only.

User description (id={nonce}):
{description}
""".strip()

    try:
        data = _call_single_json(
            "You are a worldbuilding expert who outputs STRICT one-line JSON only.",
            user_prompt,
            max_tokens=800,
            temperature=0.7,
        )
        if validate:
            validate(instance=data, schema=WORLD_SCHEMA)
        data["llm_used"] = True
        return data
    except (json.JSONDecodeError, ValidationError) as e:
        world = _fallback_world(description)
        world["llm_error"] = f"Invalid JSON: {str(e)}"
        return world
    except Exception as e:
        world = _fallback_world(description)
        world["llm_error"] = str(e)
        return world
