"""AI Interpretation Service.

Converts a farmer's spoken/typed field statement into structured fields:
indicator, organism, behaviour, category, traditional hypothesis, prediction
window and expected checkable event.

Two interchangeable providers:

* `gemini`  - used when GEMINI_API_KEY is set.
* `rules`   - deterministic multilingual (English / Kannada / Hindi / Marathi)
  keyword extractor, used by default and as the fallback whenever Gemini fails.

Neither provider decides reliability. It only proposes the interpretation the
farmer must confirm.
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from ..config import settings
from ..data.indicators import INDICATOR_BY_CODE, INDICATORS, UNKNOWN_INDICATOR

logger = logging.getLogger("folksense.interpretation")

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

LANGUAGE_NAMES = {"en": "English", "kn": "Kannada", "hi": "Hindi", "mr": "Marathi"}


def _is_ascii(text: str) -> bool:
    return all(ord(ch) < 128 for ch in text)


# Browser speech-to-text spells the same Hindi/Marathi word in several ways:
# nukta letters precomposed or not (ड़ / ड़), chandrabindu or anusvara or no
# nasal mark at all (चींटियाँ / चींटियां / चीटियां), and stray zero-width
# joiners. Text and keywords are folded to one form before matching.
_DEVANAGARI_DROP = {"़", "ँ", "ं", "‌", "‍"}

# Very short keywords that are also the start of unrelated common words
# (बिल -> बिलकुल "absolutely", दव -> दवा "medicine") must match a whole word.
_WHOLE_WORD_ONLY = {"बिल", "दव"}

_INDIC_LETTER = "ऀ-ॿಀ-೿"


def normalise_indic(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text or "")
    return "".join(ch for ch in decomposed if ch not in _DEVANAGARI_DROP)


def _pattern_hit(pattern: str, text: str) -> bool:
    p = pattern.lower()
    if _is_ascii(p):
        return re.search(rf"(?<![a-z]){re.escape(p)}(?![a-z])", text) is not None
    # Indian-language keywords match at the start of a word, so inflected
    # forms (ಕಪ್ಪೆಗಳು, मेंढकों, मुंग्यांनी) still count.
    folded_p, folded_t = normalise_indic(p), normalise_indic(text)
    tail = rf"(?![{_INDIC_LETTER}])" if p in _WHOLE_WORD_ONLY else ""
    return re.search(rf"(?<![{_INDIC_LETTER}]){re.escape(folded_p)}{tail}", folded_t) is not None


def _score_indicator(indicator: dict, text: str) -> tuple[int, list[str]]:
    hits: list[str] = []
    for pattern in indicator["patterns"]:
        if _pattern_hit(pattern, text):
            hits.append(pattern)
    # Longer, more specific phrases weigh more than single generic words.
    score = sum(2 if len(h) > 6 else 1 for h in hits)
    return score, hits


def _time_hint(text: str) -> str | None:
    hints = {
        "yesterday": ["yesterday", "last evening", "last night", "ನಿನ್ನೆ", "कल", "काल"],
        "this_morning": ["this morning", "morning", "ಬೆಳಿಗ್ಗೆ", "सुबह", "सकाळी"],
        "last_week": ["last week", "few days ago", "ಕಳೆದ ವಾರ", "पिछले हफ्ते", "गेल्या आठवड्यात"],
        "now": ["just now", "right now", "ಈಗ", "अभी", "आत्ता"],
    }
    for label, words in hints.items():
        if any(_pattern_hit(w, text) for w in words):
            return label
    return None


def _suggest_observed_at(hint: str | None) -> datetime:
    now = datetime.now(timezone.utc)
    if hint == "yesterday":
        return now - timedelta(days=1)
    if hint == "this_morning":
        return now.replace(hour=1, minute=30, second=0, microsecond=0)
    if hint == "last_week":
        return now - timedelta(days=5)
    return now


def _location_hint(text: str) -> str:
    markers = [
        "near ", "behind ", "beside ", "at the ", "in the ", "field", "gudda",
        "ಗದ್ದೆ", "ಜಮೀನು", "खेत", "शेत", "शेतात",
    ]
    for marker in markers:
        idx = text.lower().find(marker)
        if idx >= 0:
            return text[idx : idx + 60].strip()
    return ""


def rule_based_interpretation(text: str, language: str = "en") -> dict[str, Any]:
    raw = (text or "").strip()
    lowered = raw.lower()
    scored: list[tuple[int, list[str], dict]] = []
    for indicator in INDICATORS:
        score, hits = _score_indicator(indicator, lowered)
        if score:
            scored.append((score, hits, indicator))
    scored.sort(key=lambda t: t[0], reverse=True)

    time_hint = _time_hint(lowered)
    location = _location_hint(raw)

    if not scored:
        ind = UNKNOWN_INDICATOR
        return {
            "indicator_code": ind["code"],
            "indicator_name": ind["name"],
            "organism": "",
            "behaviour": raw[:280],
            "category": "unclassified",
            "hypothesis": "",
            "prediction_statement": ind["prediction_statement"],
            "prediction_window_hours": ind["window_hours"],
            "expected_metric": ind["metric"],
            "expected_operator": ind["operator"],
            "expected_threshold": ind["threshold"],
            "requires_pest_verification": False,
            "ai_provider": "rules",
            "ai_confidence": 0.2,
            "matched_keywords": [],
            "alternatives": [],
            "time_hint": time_hint,
            "location_hint": location,
            "suggested_observed_at": _suggest_observed_at(time_hint).isoformat(),
            "note": "No catalogue indicator matched. Please pick the closest indicator before saving.",
        }

    best_score, hits, best = scored[0]
    confidence = min(0.9, 0.5 + 0.1 * best_score)
    alternatives = [
        {
            "indicator_code": ind["code"],
            "indicator_name": ind["name"],
            "score": score,
        }
        for score, _hits, ind in scored[1:4]
    ]
    return {
        "indicator_code": best["code"],
        "indicator_name": best["name"],
        "organism": best["organism"],
        "behaviour": best["behaviour"],
        "category": best["category"],
        "hypothesis": best["hypothesis"],
        "prediction_statement": best["prediction_statement"],
        "prediction_window_hours": best["window_hours"],
        "expected_metric": best["metric"],
        "expected_operator": best["operator"],
        "expected_threshold": best["threshold"],
        "requires_pest_verification": best["requires_pest_verification"],
        "ai_provider": "rules",
        "ai_confidence": round(confidence, 2),
        "matched_keywords": hits[:6],
        "alternatives": alternatives,
        "time_hint": time_hint,
        "location_hint": location,
        "suggested_observed_at": _suggest_observed_at(time_hint).isoformat(),
        "note": "Offline extractor. Confirm or correct every field before saving.",
    }


GEMINI_SCHEMA_HINT = """
Return ONLY a JSON object with these keys:
  indicator_code: one of [{codes}]
  organism: short noun phrase
  behaviour: one sentence describing what was observed
  category: "weather" | "pest" | "phenology" | "unclassified"
  hypothesis: the traditional/local belief behind the sign, or ""
  prediction_statement: checkable statement with a threshold and time window
  prediction_window_hours: integer hours
  confidence: number between 0 and 1
  location_hint: any place mentioned, or ""
  time_hint: any time mentioned, or ""
Never invent a crop duration, a weather measurement or a reliability score.
"""


def gemini_interpretation(text: str, language: str = "en") -> dict[str, Any]:
    codes = ", ".join(INDICATOR_BY_CODE.keys()) + ", unknown_sign"
    prompt = (
        "You extract structured field-observation data for a farm advisory app. "
        f"The farmer wrote (language: {LANGUAGE_NAMES.get(language, language)}):\n"
        f'"""{text}"""\n\n'
        "Choose the closest catalogue indicator. If nothing fits, use unknown_sign.\n"
        + GEMINI_SCHEMA_HINT.format(codes=codes)
    )
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
    }
    url = GEMINI_URL.format(model=settings.gemini_model)
    with httpx.Client(timeout=25.0) as client:
        resp = client.post(url, headers={"x-goog-api-key": settings.gemini_api_key}, json=body)
    if resp.status_code != 200:
        raise RuntimeError(f"Gemini HTTP {resp.status_code}: {resp.text[:200]}")
    payload = resp.json()
    candidates = payload.get("candidates") or []
    if not candidates:
        raise RuntimeError("Gemini returned no candidates")
    parts = candidates[0].get("content", {}).get("parts") or []
    raw_text = "".join(p.get("text", "") for p in parts).strip()
    if raw_text.startswith("```"):
        raw_text = re.sub(r"^```[a-zA-Z]*\n?|```$", "", raw_text).strip()
    data = json.loads(raw_text)

    code = str(data.get("indicator_code") or "unknown_sign").strip()
    ind = INDICATOR_BY_CODE.get(code, UNKNOWN_INDICATOR)
    window = data.get("prediction_window_hours")
    try:
        window_int = max(1, min(720, int(window))) if window is not None else ind["window_hours"]
    except (TypeError, ValueError):
        window_int = ind["window_hours"] if code in INDICATOR_BY_CODE else 48

    time_hint = str(data.get("time_hint") or "").strip().lower()
    if time_hint and "yester" in time_hint:
        hint_key = "yesterday"
    elif time_hint and "week" in time_hint:
        hint_key = "last_week"
    elif time_hint:
        hint_key = "now"
    else:
        hint_key = None

    return {
        "indicator_code": ind["code"],
        "indicator_name": ind["name"],
        "organism": str(data.get("organism") or ind["organism"])[:120],
        "behaviour": str(data.get("behaviour") or "")[:600],
        "category": str(data.get("category") or ind["category"]),
        "hypothesis": str(data.get("hypothesis") or ind["hypothesis"])[:600],
        "prediction_statement": str(
            data.get("prediction_statement") or ind["prediction_statement"]
        )[:400],
        "prediction_window_hours": window_int,
        "expected_metric": ind["metric"],
        "expected_operator": ind["operator"],
        "expected_threshold": ind["threshold"],
        "requires_pest_verification": ind["requires_pest_verification"],
        "ai_provider": "gemini",
        "ai_confidence": float(data.get("confidence") or 0.6),
        "matched_keywords": [],
        "alternatives": [],
        "time_hint": time_hint or None,
        "location_hint": str(data.get("location_hint") or "")[:200],
        "suggested_observed_at": _suggest_observed_at(
            hint_key or _time_hint(text.lower())
        ).isoformat(),
        "note": "Gemini interpretation. Confirm or correct every field before saving.",
    }


def translate_to_english(text: str, language: str = "en") -> str:
    """Render a recorded observation in English alongside its original language.

    English input is returned unchanged. For the other languages the LLM is used
    when a key is configured; without a key an empty string is returned and the
    caller falls back to the confirmed English structure fields.
    """
    raw = (text or "").strip()
    if not raw or language == "en":
        return raw
    if not settings.gemini_api_key:
        return ""
    prompt = (
        "Translate this field observation from a farmer into simple, natural English. "
        "Keep the same meaning, one or two sentences, no quotes, no commentary. "
        f"The text is in {LANGUAGE_NAMES.get(language, language)}.\n"
        f'"""{raw}"""'
    )
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1},
    }
    try:
        url = GEMINI_URL.format(model=settings.gemini_model)
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(url, headers={"x-goog-api-key": settings.gemini_api_key}, json=body)
        if resp.status_code != 200:
            raise RuntimeError(f"Gemini HTTP {resp.status_code}")
        parts = (resp.json().get("candidates") or [{}])[0].get("content", {}).get("parts") or []
        out = "".join(p.get("text", "") for p in parts).strip().strip('"').strip()
        return out[:600]
    except Exception as exc:  # noqa: BLE001 - translation is best effort
        logger.warning("English translation failed: %s", exc)
        return ""


def english_rendering(
    text: str, language: str, draft: dict[str, Any] | None = None
) -> str:
    """English version of the farmer's words, with an honest offline fallback."""
    if language == "en":
        return (text or "").strip()
    translated = translate_to_english(text, language)
    if translated:
        return translated
    if draft:
        # Without a key, the offline extractor's English indicator and behaviour
        # still describe what was reported, so the record is readable in English.
        parts = [draft.get("indicator_name") or "", draft.get("behaviour") or ""]
        return " — ".join(p.strip() for p in parts if p and p.strip())[:600]
    return ""


def interpret(text: str, language: str = "en") -> dict[str, Any]:
    if not (text or "").strip():
        raise ValueError("Observation text is empty")
    if settings.gemini_api_key:
        try:
            return gemini_interpretation(text, language)
        except Exception as exc:  # noqa: BLE001 - fall back, never block the farmer
            logger.warning("Gemini interpretation failed, using rules: %s", exc)
            result = rule_based_interpretation(text, language)
            result["note"] = (
                "Gemini was unavailable, so the offline extractor was used. "
                "Confirm or correct every field before saving."
            )
            return result
    return rule_based_interpretation(text, language)


def normalise_farmer_edits(draft: dict[str, Any], edits: dict[str, Any]) -> dict[str, Any]:
    """Merge a farmer's corrected fields over an interpretation draft."""
    result = dict(draft)
    result.update({k: v for k, v in edits.items() if v is not None})
    code = str(result.get("indicator_code") or "unknown_sign")
    ind = INDICATOR_BY_CODE.get(code, UNKNOWN_INDICATOR)
    result["indicator_code"] = ind["code"]
    result["indicator_name"] = ind["name"] if code in INDICATOR_BY_CODE else result.get(
        "indicator_name", ind["name"]
    )
    if code in INDICATOR_BY_CODE:
        # A farmer may change the indicator; the checkable rule always comes
        # from the curated catalogue for that indicator.
        result["expected_metric"] = ind["metric"]
        result["expected_operator"] = ind["operator"]
        result["expected_threshold"] = ind["threshold"]
        result["requires_pest_verification"] = ind["requires_pest_verification"]
        result["category"] = ind["category"]
    try:
        result["prediction_window_hours"] = max(
            1, min(720, int(result.get("prediction_window_hours") or 48))
        )
    except (TypeError, ValueError):
        result["prediction_window_hours"] = 48
    return result
