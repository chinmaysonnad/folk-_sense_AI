"""Farm-advisory service: observation -> detailed solution in the farmer's language.

The farmer records a sign (voice or text), confirms the interpretation, and then
asks for help. This service sends the confirmed observation together with the
crop, stage and measured forecast to an LLM and returns a structured action plan
written in the same language the observation was recorded in.

Two providers:

* `gemini`  - used when GEMINI_API_KEY is set (the same provider that interprets
  observations).
* `offline` - curated, language-matched guidance from `data/advisory_text.py`.
  It keeps the feature usable without a key and never invents pesticide doses.

The advisory is advice, not a reliability claim: this module never computes or
changes hit rates, baselines or predictions.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from ..config import settings
from ..data.advisory_text import DISCLAIMERS, NOTES, OFFLINE
from ..data.indicators import INDICATOR_BY_CODE
from ..models import FolkObservation
from . import weather

logger = logging.getLogger("folksense.advisory")

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
LANGUAGE_NAMES = {"en": "English", "kn": "Kannada", "hi": "Hindi", "mr": "Marathi"}


def build_context(db: Session, obs: FolkObservation) -> dict[str, Any]:
    """Crop, stage, field and measured-forecast facts sent to the model."""
    crop = obs.crop
    variety = crop.variety if crop else None
    lat = obs.latitude or (obs.farm.latitude if obs.farm else None)
    lon = obs.longitude or (obs.farm.longitude if obs.farm else None)

    rain = temp_max = rain_prob = None
    source = ""
    if lat is not None and lon is not None:
        try:
            rows, _missing = weather.get_forecast(db, lat, lon, days=3)
            summary = weather.summarize(rows, 3)
            rain = summary.get("rainfall_sum")
            temp_max = summary.get("temp_max")
            rain_prob = summary.get("rainfall_probability")
            source = ", ".join(summary.get("sources") or [])
        except Exception as exc:  # noqa: BLE001 - advisory must survive no network
            logger.warning("forecast unavailable for advisory: %s", exc)

    days = None
    if crop and crop.planting_date:
        days = (datetime.now(timezone.utc).date() - crop.planting_date).days

    return {
        "crop": variety.crop_name if variety else "",
        "variety": variety.variety if variety else "",
        "days_since_sowing": days,
        "typical_duration_days": (
            round((variety.duration_min_days + variety.duration_max_days) / 2) if variety else None
        ),
        "area_acres": crop.area_acres if crop else None,
        "irrigation": crop.farm.irrigation if crop and crop.farm else "",
        "village": obs.farm.village if obs.farm else "",
        "district": obs.district or "",
        "region": obs.region or "",
        "rain_next_3_days_mm": rain,
        "rain_probability_max": rain_prob,
        "temp_max_next_3_days_c": temp_max,
        "forecast_source": source,
    }


def _facts(ctx: dict[str, Any]) -> str:
    lines = []
    if ctx["crop"]:
        lines.append(f"Crop: {ctx['crop']} ({ctx['variety'] or 'variety unknown'})")
    if ctx["days_since_sowing"] is not None:
        lines.append(
            f"Days since sowing: {ctx['days_since_sowing']} "
            f"(typical duration {ctx['typical_duration_days']} days)"
        )
    if ctx["area_acres"]:
        lines.append(f"Area: {ctx['area_acres']} acres, irrigation: {ctx['irrigation'] or 'unknown'}")
    place = ", ".join(p for p in (ctx["village"], ctx["district"], ctx["region"]) if p)
    if place:
        lines.append(f"Location: {place}")
    if ctx["rain_next_3_days_mm"] is not None:
        lines.append(
            f"Forecast next 3 days ({ctx['forecast_source'] or 'weather model'}): "
            f"{ctx['rain_next_3_days_mm']} mm total rain, "
            f"max probability {ctx['rain_probability_max']}%, "
            f"max temperature {ctx['temp_max_next_3_days_c']} C"
        )
    else:
        lines.append("Forecast next 3 days: unavailable - do not invent weather numbers")
    return "\n".join(lines)


def _structure_facts(obs: FolkObservation) -> str:
    st = obs.structure
    if st is None:
        return "Confirmed sign: not available"
    indicator = INDICATOR_BY_CODE.get(st.indicator_code)
    local = (indicator or {}).get("local_names", {})
    name = local.get(obs.language) or st.indicator_name or st.indicator_code
    return "\n".join(
        [
            f"Confirmed sign: {name} ({st.indicator_code})",
            f"Organism: {st.organism or 'unknown'}",
            f"Behaviour reported: {st.behaviour or 'not recorded'}",
            f"Category: {st.category}",
            f"Traditional belief: {st.hypothesis or 'none recorded'}",
            f"Prediction this app will score: {st.prediction_statement}",
        ]
    )


def _prompt(obs: FolkObservation, ctx: dict[str, Any], language: str) -> str:
    return f"""You are an agronomy adviser for smallholder farmers in Karnataka, India.
Write EVERY value in {LANGUAGE_NAMES.get(language, language)} only ({language} language code).

Farmer's own words:
\"\"\"{obs.original_text}\"\"\"

{_structure_facts(obs)}

{_facts(ctx)}

Give a practical, detailed solution for this specific field. Return ONLY a JSON object:
{{
  "problem": "one or two sentences naming the likely problem",
  "likely_causes": ["3-5 short causes"],
  "immediate_actions": ["3-6 things to do in the next 1-3 days"],
  "treatment": ["2-5 treatment steps incl. low-cost/organic options first"],
  "prevention": ["2-4 steps for next season / to stop it repeating"],
  "watch_for": "what to check and when",
  "when_to_consult": "when to call the agriculture officer / KVK",
  "urgency": "low" | "medium" | "high",
  "confidence": 0.0-1.0
}}
Rules:
- Simple language a farmer can act on; no markdown, no numbering inside strings.
- Name active-ingredient families, never brand names, and never exact chemical doses:
  tell the farmer to confirm the dose on the label or with the extension officer.
- If the sign is a weather sign, explain what to do before and after rain.
- Do not invent rainfall, temperature, yield or reliability numbers; use only the forecast above.
"""


def _clean_list(value: Any, limit: int = 6) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    out = []
    for item in value:
        text = str(item).strip()
        if text:
            out.append(re.sub(r"^\s*(\d+[.)]|[-*•])\s*", "", text))
    return out[:limit]


def _normalise(payload: dict[str, Any], language: str, provider: str) -> dict[str, Any]:
    urgency = str(payload.get("urgency") or "medium").strip().lower()
    if urgency not in ("low", "medium", "high"):
        urgency = "medium"
    try:
        confidence = float(payload.get("confidence") or 0.6)
    except (TypeError, ValueError):
        confidence = 0.6
    return {
        "problem": str(payload.get("problem") or "").strip(),
        "likely_causes": _clean_list(payload.get("likely_causes"), 5),
        "immediate_actions": _clean_list(payload.get("immediate_actions"), 6),
        "treatment": _clean_list(payload.get("treatment"), 5),
        "prevention": _clean_list(payload.get("prevention"), 4),
        "watch_for": str(payload.get("watch_for") or "").strip(),
        "when_to_consult": str(payload.get("when_to_consult") or "").strip(),
        "urgency": urgency,
        "confidence": round(max(0.0, min(1.0, confidence)), 2),
        "provider": provider,
        "language": language,
        "language_name": LANGUAGE_NAMES.get(language, language),
        "disclaimer": DISCLAIMERS.get(language, DISCLAIMERS["en"]),
    }


def gemini_advisory(obs: FolkObservation, ctx: dict[str, Any], language: str) -> dict[str, Any]:
    body = {
        "contents": [{"role": "user", "parts": [{"text": _prompt(obs, ctx, language)}]}],
        "generationConfig": {"temperature": 0.3, "responseMimeType": "application/json"},
    }
    url = GEMINI_URL.format(model=settings.gemini_model)
    with httpx.Client(timeout=45.0) as client:
        resp = client.post(url, headers={"x-goog-api-key": settings.gemini_api_key}, json=body)
    if resp.status_code != 200:
        raise RuntimeError(f"Gemini HTTP {resp.status_code}: {resp.text[:200]}")
    candidates = resp.json().get("candidates") or []
    if not candidates:
        raise RuntimeError("Gemini returned no candidates")
    parts = candidates[0].get("content", {}).get("parts") or []
    raw = "".join(p.get("text", "") for p in parts).strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-zA-Z]*\n?|```$", "", raw).strip()
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise RuntimeError("Gemini returned an unexpected shape")
    result = _normalise(data, language, "gemini")
    if not result["problem"] or not result["immediate_actions"]:
        raise RuntimeError("Gemini advisory was incomplete")
    result["note"] = ""
    return result


NO_CROP = {"en": "crop", "kn": "ಬೆಳೆ", "hi": "फसल", "mr": "पीक"}


def offline_advisory(
    obs: FolkObservation, ctx: dict[str, Any], language: str
) -> dict[str, Any]:
    """Language-matched plan from the curated catalogue (no key configured)."""
    code = obs.structure.indicator_code if obs.structure else "unknown_sign"
    indicator = INDICATOR_BY_CODE.get(code)
    category = "pest" if indicator and indicator["category"] == "pest" else "weather"
    texts = OFFLINE.get(language) or OFFLINE["en"]
    content = texts[category]
    name = (
        (indicator or {}).get("local_names", {}).get(language)
        or (indicator or {}).get("name")
        or code
    )

    rain = ctx.get("rain_next_3_days_mm")
    if rain is None:
        rain_sentence = content["rain_unknown"]
    elif rain >= 5:
        rain_sentence = content["rain_wet"].format(rain=f"{rain:.0f}")
    else:
        rain_sentence = content["rain_dry"].format(rain=f"{rain:.0f}")

    problem = content["problem"].format(
        observation=(obs.original_text or "").strip(),
        indicator=name,
        crop=ctx.get("crop") or NO_CROP.get(language, NO_CROP["en"]),
        rain=rain_sentence,
    )

    return {
        "problem": problem,
        "likely_causes": [],
        "immediate_actions": list(content["steps"]),
        "treatment": [],
        "prevention": list(content["prevention"]),
        "watch_for": content["watch"],
        "when_to_consult": content["consult"],
        "urgency": "medium" if category == "pest" else "low",
        "confidence": 0.5,
        "provider": "offline",
        "language": language,
        "language_name": LANGUAGE_NAMES.get(language, language),
        "disclaimer": DISCLAIMERS.get(language, DISCLAIMERS["en"]),
        "note": NOTES.get(language, NOTES["en"]),
    }


def generate(
    db: Session, obs: FolkObservation, language: str | None = None
) -> dict[str, Any]:
    """Detailed solution for a confirmed observation, in its own language."""
    language = (language or obs.language or "en").strip()
    if language not in LANGUAGE_NAMES:
        language = "en"
    ctx = build_context(db, obs)

    if settings.gemini_api_key:
        try:
            result = gemini_advisory(obs, ctx, language)
            result["context"] = ctx
            return result
        except Exception as exc:  # noqa: BLE001 - never block the farmer
            logger.warning("Gemini advisory failed, using offline guide: %s", exc)

    result = offline_advisory(obs, ctx, language)
    result["context"] = ctx
    return result
