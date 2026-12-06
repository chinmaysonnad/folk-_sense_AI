"""Small Gemini REST client shared by the chatbot pieces.

The API key is sent in the x-goog-api-key header (never in the URL, so it is
not written to request logs). Busy (429/5xx) or retired (404) models fall
through to the next model in the list.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

import httpx

from ..config import settings

logger = logging.getLogger("folksense.gemini")

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
FALLBACK_MODELS = [
    "gemini-3.1-flash-lite",
    "gemini-flash-lite-latest",
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.7-flash",
    "gemini-flash-latest",
]
RETRYABLE = {404, 429, 500, 502, 503, 504}


class GeminiUnavailable(RuntimeError):
    """No key, rejected key, network down, or every model busy."""


def available() -> bool:
    return bool(settings.gemini_api_key)


def post(body: dict, timeout: float = 30.0) -> dict:
    if not settings.gemini_api_key:
        raise GeminiUnavailable("no key")
    models = [settings.gemini_model] + [m for m in FALLBACK_MODELS if m != settings.gemini_model]
    last_status: Any = None
    network_errors = 0
    with httpx.Client(timeout=timeout) as client:
        for model in models:
            try:
                resp = client.post(
                    GEMINI_URL.format(model=model),
                    headers={"x-goog-api-key": settings.gemini_api_key},
                    json=body,
                )
            except httpx.HTTPError as exc:
                logger.warning("Gemini %s unreachable: %s", model, exc.__class__.__name__)
                last_status = exc.__class__.__name__
                network_errors += 1
                if network_errors >= 2:  # network is down: stop early
                    break
                continue
            if resp.status_code == 200:
                if model != settings.gemini_model:
                    logger.info("Gemini answered with fallback model %s", model)
                return resp.json()
            logger.warning("Gemini %s HTTP %s: %s", model, resp.status_code, resp.text[:200])
            if resp.status_code in (400, 401, 403):
                raise GeminiUnavailable(
                    f"Gemini rejected the request ({resp.status_code}). Check that the GEMINI_API_KEY is valid."
                )
            last_status = resp.status_code
            if resp.status_code not in RETRYABLE:
                break
    raise GeminiUnavailable(f"Gemini could not be reached ({last_status}). Please try again in a minute.")


def _text(payload: dict) -> str:
    cand = (payload.get("candidates") or [{}])[0]
    parts = (cand.get("content") or {}).get("parts") or []
    return "".join(p.get("text", "") for p in parts).strip()


def parse_json(raw: str) -> Any:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-zA-Z]*\n?|```$", "", raw).strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}|\[.*\]", raw, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                return None
        return None


def json_call(system: str, contents: list[dict], temperature: float = 0.2, timeout: float = 30.0) -> Any:
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": contents,
        "generationConfig": {"temperature": temperature, "responseMimeType": "application/json"},
    }
    return parse_json(_text(post(body, timeout=timeout)))


def grounded_search(prompt: str, timeout: float = 40.0) -> tuple[str, list[dict]]:
    """Gemini with Google Search grounding: (answer text, [{title, url}])."""
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "tools": [{"google_search": {}}],
        "generationConfig": {"temperature": 0.1},
    }
    payload = post(body, timeout=timeout)
    cand = (payload.get("candidates") or [{}])[0]
    meta = cand.get("groundingMetadata") or {}
    sources = []
    seen = set()
    for chunk in meta.get("groundingChunks") or []:
        web = chunk.get("web") or {}
        url, title = web.get("uri"), web.get("title")
        if url and url not in seen:
            seen.add(url)
            sources.append({"title": title or url, "url": url})
    return _text(payload), sources
