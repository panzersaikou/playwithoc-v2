import json
import os
import re
import ssl
import time
import urllib.error
import urllib.request
from typing import Optional


DEFAULT_PROVIDER = os.getenv("LLM_PROVIDER", "deepseek").lower()
AIGC_API_URL = os.getenv(
    "AIGC_API_URL",
    "https://aigc-api.hkust-gz.edu.cn/v1/chat/completions",
)
AIGC_MODEL = os.getenv("AIGC_MODEL", "DeepSeek-V4-Flash")
DEEPSEEK_API_URL = os.getenv(
    "DEEPSEEK_API_URL",
    "https://api.deepseek.com/chat/completions",
)
DEFAULT_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-v4-pro")
DEFAULT_TIMEOUT = float(os.getenv("LLM_TIMEOUT", os.getenv("DEEPSEEK_TIMEOUT", "60")))
DEFAULT_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", os.getenv("DEEPSEEK_TEMPERATURE", "0.65")))
DEFAULT_RETRIES = int(os.getenv("LLM_RETRIES", "1"))
DEFAULT_RETRY_DELAY = float(os.getenv("LLM_RETRY_DELAY", "3"))
DEEPSEEK_THINKING = os.getenv("DEEPSEEK_THINKING", "enabled").lower()
DEEPSEEK_REASONING_EFFORT = os.getenv("DEEPSEEK_REASONING_EFFORT", "high")
DEEPSEEK_RESPONSE_FORMAT = os.getenv("DEEPSEEK_RESPONSE_FORMAT", "1").lower() in {"1", "true", "yes", "json"}

AIGC_MODEL_ALIASES = {
    "deepseek-v4-flash": "DeepSeek-V4-Flash",
    "deepseek-v4-pro": "DeepSeek-V4-Pro",
}

DEEPSEEK_MODEL_ALIASES = {
    "deepseek-v4-flash": "deepseek-v4-flash",
    "deepseek-v4-pro": "deepseek-v4-pro",
    "deepseek-chat": "deepseek-chat",
}


class JsonExtractionError(ValueError):
    def __init__(self, message: str, content: str):
        super().__init__(message)
        self.content = content


class ModelConnectionError(RuntimeError):
    """A transport failure, separate from model output and HTTP API errors."""

    def __init__(self, provider: str, error: Exception):
        reason = error.reason if isinstance(error, urllib.error.URLError) else error
        detail = str(reason).lower()
        self.retryable = True
        if isinstance(reason, ssl.SSLCertVerificationError) or "certificate_verify_failed" in detail:
            message = "TLS certificate verification failed; check Python's trusted certificates and network proxy."
            self.retryable = False
        elif isinstance(reason, ssl.SSLEOFError) or "unexpected_eof" in detail:
            message = "TLS connection closed unexpectedly (SSL EOF); check the Python/network/proxy path."
        elif isinstance(reason, ssl.SSLError):
            message = "TLS connection failed; check Python/OpenSSL and the network proxy."
            self.retryable = False
        elif isinstance(reason, TimeoutError) or "timed out" in detail:
            message = "API connection timed out; check network access and the request timeout."
        else:
            message = "API connection failed; check network access and the endpoint."
        # Never include the underlying URL, proxy credentials, key or response body.
        super().__init__(f"{provider}: {message}")


def get_client():
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError("openai package is required when LLM_PROVIDER is not aigc.") from exc

    compatible = _provider() in {"openai", "compatible"}
    key_name = "LLM_API_KEY" if compatible else "DEEPSEEK_API_KEY"
    api_key = os.getenv(key_name)
    if not api_key:
        raise RuntimeError(f"{key_name} is not configured.")
    return OpenAI(
        api_key=api_key,
        base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1") if compatible else os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
    )


def _aigc_key() -> str:
    key = os.getenv("AIGC_API_KEY") or os.getenv("DEEPSEEK_API_KEY")
    if not key:
        raise RuntimeError("AIGC_API_KEY is not configured.")
    return key


def _deepseek_key() -> str:
    key = os.getenv("DEEPSEEK_API_KEY")
    if not key or key == "replace_me":
        raise RuntimeError("DEEPSEEK_API_KEY is not configured.")
    return key


def _has_real_key(name: str) -> bool:
    value = os.getenv(name, "").strip()
    return bool(value and value != "replace_me")


def _normalize_aigc_model(model: str) -> str:
    clean = (model or "").strip()
    return AIGC_MODEL_ALIASES.get(clean.lower(), clean or "DeepSeek-V4-Flash")


def _normalize_deepseek_model(model: str) -> str:
    clean = (model or "").strip()
    return DEEPSEEK_MODEL_ALIASES.get(clean.lower(), clean or "deepseek-v4-pro")


def _provider() -> str:
    provider = os.getenv("LLM_PROVIDER", DEFAULT_PROVIDER).strip().lower()
    if provider not in {"deepseek", "aigc", "openai", "compatible"}:
        raise RuntimeError("LLM_PROVIDER must be deepseek, aigc, openai or compatible.")
    return provider


def _sdk_model() -> str:
    if _provider() in {"openai", "compatible"}:
        model = os.getenv("LLM_MODEL", "").strip()
        if not model:
            raise RuntimeError("LLM_MODEL is not configured.")
        return model
    return _normalize_deepseek_model(os.getenv("DEEPSEEK_MODEL", DEFAULT_MODEL))


def describe_llm_config() -> dict:
    raw_aigc_model = os.getenv("AIGC_MODEL", AIGC_MODEL)
    raw_deepseek_model = os.getenv("DEEPSEEK_MODEL", DEFAULT_MODEL)
    return {
        "provider": _provider(),
        "aigc_api_url": os.getenv("AIGC_API_URL", AIGC_API_URL),
        "raw_aigc_model": raw_aigc_model,
        "aigc_model": _normalize_aigc_model(raw_aigc_model),
        "deepseek_api_url": os.getenv("DEEPSEEK_API_URL", DEEPSEEK_API_URL),
        "raw_deepseek_model": raw_deepseek_model,
        "deepseek_model": _normalize_deepseek_model(raw_deepseek_model),
        "deepseek_thinking": os.getenv("DEEPSEEK_THINKING", DEEPSEEK_THINKING),
        "deepseek_reasoning_effort": os.getenv("DEEPSEEK_REASONING_EFFORT", DEEPSEEK_REASONING_EFFORT),
        "deepseek_response_format": DEEPSEEK_RESPONSE_FORMAT,
        "timeout": DEFAULT_TIMEOUT,
        "temperature": DEFAULT_TEMPERATURE,
        "retries": DEFAULT_RETRIES,
        "retry_delay": DEFAULT_RETRY_DELAY,
        "has_aigc_api_key": _has_real_key("AIGC_API_KEY"),
        "has_deepseek_api_key": _has_real_key("DEEPSEEK_API_KEY"),
        "has_llm_api_key": _has_real_key("LLM_API_KEY"),
        "llm_model": os.getenv("LLM_MODEL", ""),
        "llm_base_url": os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"),
    }


def _post_aigc_chat(messages, max_tokens: int, temperature: Optional[float] = None) -> dict:
    model = _normalize_aigc_model(os.getenv("AIGC_MODEL", AIGC_MODEL))
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": DEFAULT_TEMPERATURE if temperature is None else temperature,
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        os.getenv("AIGC_API_URL", AIGC_API_URL),
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {_aigc_key()}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=DEFAULT_TIMEOUT) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"AIGC API HTTP {exc.code}: {body}") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise ModelConnectionError("AIGC", exc) from exc

    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"AIGC API returned non-JSON response: {raw}") from exc


def _post_deepseek_chat(
    messages,
    max_tokens: int,
    temperature: Optional[float] = None,
    json_mode: bool = False,
) -> dict:
    payload = {
        "model": _normalize_deepseek_model(os.getenv("DEEPSEEK_MODEL", DEFAULT_MODEL)),
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": DEFAULT_TEMPERATURE if temperature is None else temperature,
        "stream": False,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    thinking = os.getenv("DEEPSEEK_THINKING", DEEPSEEK_THINKING).strip().lower()
    if thinking in {"", "0", "false", "off", "none", "disabled"}:
        thinking = "disabled"
    elif thinking in {"1", "true", "on", "enabled"}:
        thinking = "enabled"
    else:
        raise RuntimeError("DEEPSEEK_THINKING must be enabled or disabled.")
    # DeepSeek enables thinking when this field is omitted; explicitly send disabled.
    payload["thinking"] = {"type": thinking}

    effort = os.getenv("DEEPSEEK_REASONING_EFFORT", DEEPSEEK_REASONING_EFFORT)
    if effort and thinking == "enabled":
        payload["reasoning_effort"] = effort

    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        os.getenv("DEEPSEEK_API_URL", DEEPSEEK_API_URL),
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {_deepseek_key()}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=DEFAULT_TIMEOUT) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"DeepSeek API HTTP {exc.code}: {body}") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise ModelConnectionError("DeepSeek", exc) from exc

    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"DeepSeek API returned non-JSON response: {raw}") from exc


def _message_content(response: dict, provider_label: str = "LLM") -> str:
    if isinstance(response, dict) and response.get("error"):
        error = response["error"]
        if isinstance(error, dict):
            message = error.get("message") or error
        else:
            message = error
        raise RuntimeError(f"{provider_label} API error: {message}")
    try:
        content = response["choices"][0]["message"].get("content") or ""
        content = content.strip()
    except Exception as exc:
        raise RuntimeError(f"Unexpected LLM response shape: {response}") from exc
    if not content:
        raise RuntimeError(f"{provider_label} API returned empty content.")
    return content


def _is_transient_aigc_error(error: Exception) -> bool:
    if isinstance(error, ModelConnectionError):
        return error.retryable
    text = str(error).lower()
    transient_terms = (
        "timeout",
        "timed out",
        "ratelimit",
        "rate limit",
        "no deployments available",
        "temporarily unavailable",
        "connection reset",
        "connection aborted",
        "empty content",
    )
    return any(term in text for term in transient_terms)


def _aigc_message_with_retries(messages, max_tokens: int, temperature: Optional[float] = None) -> str:
    attempts = max(1, DEFAULT_RETRIES + 1)
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            return _message_content(_post_aigc_chat(messages, max_tokens, temperature), "AIGC")
        except Exception as exc:
            last_error = exc
            if attempt >= attempts or not _is_transient_aigc_error(exc):
                raise
            time.sleep(DEFAULT_RETRY_DELAY * attempt)
    raise RuntimeError(str(last_error))


def _deepseek_message_with_retries(
    messages,
    max_tokens: int,
    temperature: Optional[float] = None,
    json_mode: bool = False,
) -> str:
    attempts = max(1, DEFAULT_RETRIES + 1)
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            return _message_content(
                _post_deepseek_chat(messages, max_tokens, temperature, json_mode),
                "DeepSeek",
            )
        except Exception as exc:
            last_error = exc
            if attempt >= attempts or not _is_transient_aigc_error(exc):
                raise
            time.sleep(DEFAULT_RETRY_DELAY * attempt)
    raise RuntimeError(str(last_error))


def call_single_text(system_prompt: str, user_prompt: str, max_tokens: int = 800) -> str:
    """
    普通文本回复（非结构化）。
    """
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ]
    provider = _provider()
    if provider == "aigc":
        return _aigc_message_with_retries(messages, max_tokens)
    if provider == "deepseek":
        return _deepseek_message_with_retries(messages, max_tokens)

    response = get_client().chat.completions.create(
        model=_sdk_model(),
        messages=messages,
        max_tokens=max_tokens,
        temperature=DEFAULT_TEMPERATURE,
        stream=False,
        timeout=DEFAULT_TIMEOUT
    )
    return response.choices[0].message.content.strip()


def _extract_json_object(content: str) -> dict:
    text = (content or "").strip()
    text = re.sub(r"^```(?:json)?\\s*|\\s*```$", "", text, flags=re.IGNORECASE | re.DOTALL)
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        first_error = exc
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        candidate = text[start:end + 1]
        try:
            return json.loads(candidate)
        except json.JSONDecodeError as exc:
            raise JsonExtractionError(f"模型返回的不是合法 JSON: {exc}", candidate) from exc
    raise JsonExtractionError(f"模型返回的不是合法 JSON: {first_error}", content)


def _repair_json_with_model(content: str, max_tokens: int) -> dict:
    repair_messages = [
        {
            "role": "system",
            "content": (
                "Repair the user's malformed JSON into one valid JSON object. "
                "Preserve all keys and values as much as possible. Return JSON only."
            ),
        },
        {"role": "user", "content": content[:12000]},
    ]
    provider = _provider()
    repair_tokens = min(max(max_tokens, 1200), 3000)
    if provider == "deepseek":
        repaired = _deepseek_message_with_retries(repair_messages, repair_tokens, temperature=0.0, json_mode=True)
    elif provider == "aigc":
        repaired = _aigc_message_with_retries(repair_messages, repair_tokens, temperature=0.0)
    else:
        response = get_client().chat.completions.create(
            model=_sdk_model(),
            messages=repair_messages,
            response_format={'type': 'json_object'},
            max_tokens=repair_tokens,
            temperature=0.0,
            stream=False,
            timeout=DEFAULT_TIMEOUT
        )
        repaired = response.choices[0].message.content.strip()
    return _extract_json_object(repaired)


def _json_with_retries(fetch_content, max_tokens: int = 1200) -> dict:
    attempts = max(1, DEFAULT_RETRIES + 1)
    last_error = None
    last_content = ""
    for attempt in range(1, attempts + 1):
        try:
            last_content = fetch_content()
            return _extract_json_object(last_content)
        except ModelConnectionError:
            # The transport layer already used its bounded retry budget.
            raise
        except Exception as exc:
            last_error = exc
            if attempt >= attempts:
                break
            time.sleep(DEFAULT_RETRY_DELAY * attempt)
    if isinstance(last_error, JsonExtractionError) and (last_error.content or last_content):
        return _repair_json_with_model(last_error.content or last_content, max_tokens)
    if last_error:
        raise last_error
    raise RuntimeError(str(last_error))


def call_single_json(
    system_prompt: str,
    user_prompt: str,
    max_tokens: int = 1200,
    temperature: Optional[float] = None,
) -> dict:
    """
    固定 JSON 输出。
    - system_prompt / user_prompt 必须提示模型 "输出严格 JSON"
    - 返回 Python dict
    """
    json_system_prompt = (
        f"{system_prompt}\n\n"
        "JSON OUTPUT REQUIREMENT: Return one valid JSON object only. "
        "Do not wrap it in markdown. Example JSON object: {\"example\": \"value\"}."
    )
    messages = [
        {"role": "system", "content": json_system_prompt},
        {"role": "user", "content": user_prompt}
    ]
    provider = _provider()
    if provider == "aigc":
        return _json_with_retries(lambda: _aigc_message_with_retries(messages, max_tokens, temperature), max_tokens)
    if provider == "deepseek":
        if not DEEPSEEK_RESPONSE_FORMAT:
            return _json_with_retries(
                lambda: _deepseek_message_with_retries(messages, max_tokens, temperature, json_mode=False),
                max_tokens,
            )
        try:
            return _json_with_retries(
                lambda: _deepseek_message_with_retries(messages, max_tokens, temperature, json_mode=True),
                max_tokens,
            )
        except ModelConnectionError:
            # Changing JSON mode cannot repair a failed TLS connection.
            raise
        except Exception as json_mode_error:
            try:
                return _json_with_retries(
                    lambda: _deepseek_message_with_retries(messages, max_tokens, temperature, json_mode=False),
                    max_tokens,
                )
            except ModelConnectionError:
                raise
            except Exception as plain_mode_error:
                raise RuntimeError(
                    "DeepSeek JSON generation failed. "
                    f"json_mode_error={json_mode_error}; plain_mode_error={plain_mode_error}"
                ) from plain_mode_error

    response = get_client().chat.completions.create(
        model=_sdk_model(),
        messages=messages,
        response_format={'type': 'json_object'},
        max_tokens=max_tokens,
        temperature=DEFAULT_TEMPERATURE if temperature is None else temperature,
        stream=False,
        timeout=DEFAULT_TIMEOUT
    )
    return _extract_json_object(response.choices[0].message.content.strip())


def init_multi_round(system_prompt: str, first_user_prompt: str) -> tuple[str, list[dict]]:
    """
    多轮对话初始化。
    """
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": first_user_prompt}
    ]
    provider = _provider()
    if provider == "aigc":
        reply = _aigc_message_with_retries(messages, 1000)
        messages.append({"role": "assistant", "content": reply})
        return reply, messages
    if provider == "deepseek":
        reply = _deepseek_message_with_retries(messages, 1000)
        messages.append({"role": "assistant", "content": reply})
        return reply, messages

    response = get_client().chat.completions.create(
        model=_sdk_model(),
        messages=messages,
        temperature=DEFAULT_TEMPERATURE,
        timeout=DEFAULT_TIMEOUT
    )
    reply = response.choices[0].message.content.strip()
    messages.append({"role": "assistant", "content": reply})
    return reply, messages


def continue_multi_round(messages: list[dict], user_prompt: str) -> tuple[str, list[dict]]:
    """
    多轮对话追加一轮。
    """
    messages.append({"role": "user", "content": user_prompt})
    provider = _provider()
    if provider == "aigc":
        reply = _aigc_message_with_retries(messages, 1000)
        messages.append({"role": "assistant", "content": reply})
        return reply, messages
    if provider == "deepseek":
        reply = _deepseek_message_with_retries(messages, 1000)
        messages.append({"role": "assistant", "content": reply})
        return reply, messages

    response = get_client().chat.completions.create(
        model=_sdk_model(),
        messages=messages,
        temperature=DEFAULT_TEMPERATURE,
        timeout=DEFAULT_TIMEOUT
    )
    reply = response.choices[0].message.content.strip()
    messages.append({"role": "assistant", "content": reply})
    return reply, messages
