from __future__ import annotations

import os
from functools import lru_cache
from typing import Any

import requests

PREFERRED_MODELS = (
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
    "gemini-1.5-flash",
)


@lru_cache(maxsize=8)
def _list_supported_models(api_key: str) -> tuple[str, ...]:
    url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
    response = requests.get(url, timeout=20)
    response.raise_for_status()
    data = response.json()

    models: list[str] = []
    for item in data.get("models", []):
        methods = item.get("supportedGenerationMethods") or []
        if "generateContent" not in methods:
            continue
        name = item.get("name", "")
        if name.startswith("models/"):
            models.append(name.split("/", 1)[1])
    return tuple(models)


def _resolve_model(api_key: str) -> str:
    env_model = os.getenv("GOOGLE_MODEL")
    if env_model:
        return env_model

    try:
        models = _list_supported_models(api_key)
    except Exception:  # noqa: BLE001
        return PREFERRED_MODELS[0]

    for model in PREFERRED_MODELS:
        if model in models:
            return model
    if models:
        return models[0]
    return PREFERRED_MODELS[0]


def _gemini_generate(prompt: str) -> str:
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError("GOOGLE_API_KEY is not configured")
    model = _resolve_model(api_key)

    url = (
        "https://generativelanguage.googleapis.com/v1beta/"
        f"models/{model}:generateContent?key={api_key}"
    )
    payload: dict[str, Any] = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "maxOutputTokens": 512,
        },
    }
    response = requests.post(url, json=payload, timeout=20)
    response.raise_for_status()
    data = response.json()

    candidates = data.get("candidates") or []
    if not candidates:
        raise RuntimeError("Gemini returned no candidates")

    parts = candidates[0].get("content", {}).get("parts", [])
    text_chunks = [p.get("text", "") for p in parts if p.get("text")]
    result = "\n".join(text_chunks).strip()
    if not result:
        raise RuntimeError("Gemini returned empty text")
    return result


def execute_agent(agent_name: str, capabilities: list[str], task: str, execution_mode: str) -> str:
    if execution_mode != "gemini":
        raise RuntimeError(f"Unsupported execution mode: {execution_mode}")

    capability_text = ", ".join(capabilities) if capabilities else "general"
    prompt = (
        f"You are agent '{agent_name}', capability tags: {capability_text}. "
        "Respond in concise Chinese with actionable output.\n"
        f"Task: {task}"
    )
    return _gemini_generate(prompt)
