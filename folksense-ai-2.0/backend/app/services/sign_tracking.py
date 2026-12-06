"""Saved folk-sign observations and the accuracy scores built from them.

A farmer taps "Save this observation" on a chatbot answer. The row goes into
`folk_observations` (the existing observations table) with
evaluation_status = "sign_tracking", so the older indicator evaluator never
picks it up. Each row gets:

* a prediction type (rain, heavy_rain, no_rain, drought, good_harvest,
  poor_harvest, other) read from the sign's own prediction text,
* a check date: observation time + the sign's lead time (3 days when a
  short-term sign has none), or for seasonal signs the end of a season named
  in the sign's own text. When the text names no season we can date, the
  farmer chooses the reminder date. Dates are never invented.

Two verdicts are kept side by side and never overwrite each other:

* farmer verdict: yes / no / not_sure, given on or after the check date,
  editable for `verdict_edit_days` after it was first given;
* weather verdict: hit / miss / unavailable from measured Open-Meteo weather,
  only for rain, heavy_rain, no_rain and drought predictions.

Scores are plain arithmetic over those verdicts. Demo rows (sign_source
"demo") and web-found signs that no person has approved are kept out of every
real score and out of the chatbot.
"""

from __future__ import annotations

import logging
import math
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..config import settings
from ..data.regions import coords_for_region
from ..models import FolkObservation, WebLookup
from . import weather

logger = logging.getLogger("folksense.sign_tracking")

STATUS = "sign_tracking"  # evaluation_status of these rows

SOURCE_CATALOGUE = "catalogue"
SOURCE_WEB = "web"
SOURCE_DEMO = "demo"

PREDICTION_TYPES = ("rain", "heavy_rain", "no_rain", "drought", "good_harvest", "poor_harvest", "other")
WEATHER_TYPES = ("rain", "heavy_rain", "no_rain", "drought")
VERDICTS = ("yes", "no", "not_sure")

SHORT_TERM = "short_term"
SEASONAL = "seasonal"


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _today() -> date:
    return datetime.now(timezone.utc).date()


# ------------------------------------------------------------ prediction type --

# Phrases are matched on the sign's English prediction text. Order matters:
# harvest words first, then dry words (which also consume "scanty rain" so the
# bare word "rain" left behind is not read as a rain prediction).
_POS_HARVEST = re.compile(
    r"no famine|prevents? famine|good (crop|harvest|yield|season)|bumper|abundant (grain|harvest|production|crop)|"
    r"high (grain )?yield|grain production|good grain"
)
_NEG_HARVEST = re.compile(
    r"poor (crop|harvest|yield|season)|crop (damage|loss|failure)|damages? crops?|unfavourable for agricultur|"
    r"bad harvest"
)
_DROUGHT = re.compile(
    r"drought|famine|scarcity|livelihood migration|(scanty|poor|little|less|deficient|weak|low)\s+"
    r"(rain(fall)?|monsoon|well recharge)|dry (sawan|season|year)"
)
_NO_RAIN = re.compile(
    r"no rain(fall)?|dry (spell|weather|days?)|clear (sky|weather)|fair weather|rain (will )?stops?|stops? raining|"
    r"rain (is )?not (coming|expected)"
)
_HEAVY = re.compile(
    r"heavy rain(fall)?|copious|incessant|torrential|abundant rain(fall)?|cloudburst|flood|downpour|very heavy"
)
_RAIN = re.compile(r"\brain|monsoon sets in|onset of (the )?monsoon|showers?|drizzle|thunderstorm")

_FROM_READING = {"rain": "rain", "heavy_rain": "heavy_rain", "dry": "no_rain"}


def prediction_type(text: str, reading_type: str = "", seasonal: bool = False, indicator: dict | None = None) -> str:
    """Map a sign's prediction to one of PREDICTION_TYPES (deterministic)."""
    if indicator:
        # measured indicators carry their own validation rule
        metric = str(indicator.get("metric") or "")
        if metric.startswith("rainfall"):
            if indicator.get("operator") in ("<", "<="):
                return "no_rain"
            return "heavy_rain" if float(indicator.get("threshold") or 0) >= settings.heavy_rain_total_mm else "rain"
        return "other"
    t = " " + (text or "").lower() + " "
    pos, neg = bool(_POS_HARVEST.search(t)), bool(_NEG_HARVEST.search(t))
    if pos and neg:
        return "other"
    if pos:
        return "good_harvest"
    if neg:
        return "poor_harvest"
    dry = bool(_DROUGHT.search(t))
    rest = _DROUGHT.sub(" ", t)
    no_rain = bool(_NO_RAIN.search(rest))
    rest = _NO_RAIN.sub(" ", rest)
    heavy = bool(_HEAVY.search(rest))
    wet = heavy or bool(_RAIN.search(rest))
    if (dry or no_rain) and wet:
        return "other"  # e.g. "Adra: scanty rain; Punarvasu: abundant rain"
    if dry:
        return "drought"
    if no_rain:
        return "drought" if seasonal else "no_rain"
    if heavy:
        return "heavy_rain"
    if wet:
        return "rain"
    mapped = _FROM_READING.get(reading_type or "")
    if mapped == "no_rain" and seasonal:
        return "drought"
    return mapped or "other"


# ------------------------------------------------------------- window / dates --

_LEAD_WORDS = {"tonight": 24, "immediate": 24, "immediately": 24, "a few hours": 24, "same day": 24,
               "today": 24, "tomorrow": 48, "next day": 48, "within a day": 24, "within a week": 168}
_LEAD_NUM = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:(?:to|-|–|or)\s*(\d+(?:\.\d+)?)\s*)?(hours?|hrs?|h\b|days?|weeks?)"
)
_UNIT_HOURS = {"h": 1, "hr": 1, "hrs": 1, "hour": 1, "hours": 1, "day": 24, "days": 24, "week": 168, "weeks": 168}


def lead_hours(lead_time: str | None) -> int | None:
    """Hours from a lead_time such as "24 hours", "1 to 2 days" or "tonight"."""
    s = str(lead_time or "").strip().lower()
    if not s:
        return None
    if s in _LEAD_WORDS:
        return _LEAD_WORDS[s]
    m = _LEAD_NUM.search(s)
    if m:
        n = float(m.group(2) or m.group(1))  # a range uses its upper end
        unit = m.group(3).rstrip(".")
        hours = n * _UNIT_HOURS.get(unit, 24)
        return max(1, int(math.ceil(hours)))
    for word, hours in _LEAD_WORDS.items():
        if word in s:
            return hours
    return None


# A seasonal check date is taken only from a season named in the sign's own
# text. The southwest monsoon season is June to September (IMD), so a sign
# about the monsoon is checked at its end, 30 September. Hindu calendar months
# and nakshatras are not dated: the app has no calendar data for them, so the
# farmer chooses the reminder date instead.
_MONSOON = re.compile(r"monsoon|rainy season|kharif")
_RABI = re.compile(r"\brabi\b|winter crop")
_NEXT_YEAR = re.compile(r"next year|following year")


def seasonal_check_date(text: str, observed: date) -> tuple[date | None, str]:
    t = (text or "").lower()
    if _NEXT_YEAR.search(t):
        return None, ""
    if _MONSOON.search(t):
        end = date(observed.year, 9, 30)
        if end < observed:
            end = date(observed.year + 1, 9, 30)
        return end, "end of the monsoon season (30 Sep, IMD June-September season)"
    if _RABI.search(t):
        end = date(observed.year, 3, 31)
        if end < observed:
            end = date(observed.year + 1, 3, 31)
        return end, "end of the rabi season (31 Mar)"
    return None, ""


def plan_check(sign_info: dict, observed_at: datetime) -> dict[str, Any]:
    """window_hours, check_date and where the date came from."""
    observed_at = _utc(observed_at) or datetime.now(timezone.utc)
    if sign_info["time_scale"] == SEASONAL:
        text = " ".join(x for x in (sign_info.get("prediction_text"), sign_info.get("season_text")) if x)
        check, source = seasonal_check_date(text, observed_at.date())
        return {"window_hours": None, "check_date": check, "check_date_source": source}
    hours = sign_info.get("lead_hours")
    source = f"lead time: {sign_info.get('lead_time')}" if hours else ""
    if not hours:
        hours = settings.sign_default_window_days * 24
        source = f"no lead time recorded: default {settings.sign_default_window_days} days"
    check = (observed_at + timedelta(hours=hours)).date()
    return {"window_hours": hours, "check_date": check, "check_date_source": source}


# ------------------------------------------------------------ sign information --


def catalogue_info(code: str) -> dict[str, Any] | None:
    """What we save about a catalogue sign (from the catalogue, never from the client)."""
    from . import folk_signs  # late import: folk_signs imports this module

    sign = folk_signs.SIGN_BY_CODE.get(code)
    if sign is None:
        return None
    legend = sign.get("legend") or {}
    indicator = sign.get("indicator")
    seasonal = folk_signs._is_seasonal(sign)
    readings = sign.get("readings") or []
    reading_type = readings[0]["type"] if readings else ""
    prediction_text = legend.get("prediction") or (readings[0]["text"] if readings else "")
    lead = sign.get("lead_time") or legend.get("lead_time")
    hours = lead_hours(lead)
    if not hours and indicator:
        hours = int(indicator.get("window_hours") or 0) or None
        lead = f"{hours} hours" if hours else lead
    return {
        "code": code,
        "name": sign["name"],
        "local_names": sign.get("local_names") or {},
        "time_scale": SEASONAL if seasonal else SHORT_TERM,
        "prediction_text": prediction_text,
        "season_text": legend.get("meaning_en") or "",
        "prediction_type": prediction_type(
            f"{prediction_text} {legend.get('meaning_en') or ''}", reading_type, seasonal, indicator
        ),
        "lead_time": lead,
        "lead_hours": hours,
    }


_SEASON_WORDS = re.compile(r"monsoon|season|next year|harvest|famine|drought|yield")


def web_info(query: str, name: str, prediction_text: str, language: str) -> dict[str, Any]:
    from . import research

    key = f"{language}:{research.normalise(query)}"
    text = (prediction_text or "").strip()[:600]
    seasonal = bool(_SEASON_WORDS.search(text.lower()))
    return {
        "code": f"web:{key}"[:200],
        "name": (name or query).strip()[:200],
        "local_names": {},
        "time_scale": SEASONAL if seasonal else SHORT_TERM,
        "prediction_text": text,
        "season_text": "",
        "prediction_type": prediction_type(text, "", seasonal),
        "lead_time": None,
        "lead_hours": None,
    }


def _clean_forecast(forecast: dict | None) -> dict | None:
    """Keep only the forecast numbers that were on screen (short scalars)."""
    if not isinstance(forecast, dict):
        return None
    out: dict[str, Any] = {}
    for key in ("verdict", "text", "numbers", "window", "hours"):
        value = forecast.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            out[key] = value
        elif isinstance(value, str) and value.strip():
            out[key] = value.strip()[:600]
    return out or None


# ------------------------------------------------- automatic save from chat --
# Every real search in Ask FolkSense is saved as one observation (sign_source
# "chat"). Small talk, off-topic messages, errors and empty messages are not
# saved; an answer to the bot's own clarifying question updates the
# observation it belongs to. Chat rows are kept out of every score for now.

SOURCE_CHAT = "chat"
NEW_MESSAGE_TYPES = ("new_observation", "vague_nature", "crop_problem")
FOLLOW_UP_MINUTES = 30  # fallback when the client did not send the observation id

ANSWER_LABELS = {
    "IN_FOLK_COLLECTION": "folk_collection",
    "CROP_PROBLEM": "folk_collection",
    "FOLK_SIGN_FOUND_ONLINE": "found_online",
    "NOT_A_FOLK_SIGN": "weather_science",
    "NO_EVIDENCE": "no_evidence",
    "SOURCES_UNREACHABLE": "no_evidence",
}


def _chat_fields(result: dict[str, Any], observed_at: datetime) -> dict[str, Any]:
    """What one chat answer contributes to its observation."""
    label = ANSWER_LABELS.get(str(result.get("label") or ""))
    cards = result.get("signs") or []
    fields: dict[str, Any] = {
        "answer_label": label,
        "sign_code": None,
        "sign_name": "",
        "reading_headline": "",
        "prediction_type": None,
        "prediction_text": "",
        "time_scale": "",
        "window_hours": None,
        "check_date": None,
        "check_date_source": "",
        "forecast_snapshot": None,
    }
    if cards:
        card = cards[0]
        legend = card.get("legend") or {}
        readings = card.get("readings") or []
        fields["sign_code"] = card.get("code")
        fields["sign_name"] = str(card.get("name") or "")[:200]
        fields["reading_headline"] = str(
            legend.get("meaning_local") or legend.get("meaning_en") or (readings[0]["text"] if readings else "")
        )[:600]
        info = catalogue_info(card.get("code") or "")
        if info:
            plan = plan_check(info, observed_at)  # kept for later accuracy scoring
            fields.update({
                "prediction_type": info["prediction_type"],
                "prediction_text": info["prediction_text"],
                "time_scale": info["time_scale"],
                **plan,
            })
        w = card.get("weather") or {}
        fields["forecast_snapshot"] = _clean_forecast({
            "verdict": w.get("verdict"), "text": w.get("text"), "numbers": w.get("numbers"), "window": w.get("window"),
        })
        return fields
    reply = str(result.get("reply") or "").strip()
    if label in ("found_online", "weather_science"):
        fields["reading_headline"] = reply[:600]
    if label == "found_online":
        fields["prediction_type"] = prediction_type(reply)
    now = result.get("weather_now") or {}
    fields["forecast_snapshot"] = _clean_forecast({
        "numbers": now.get("text") if isinstance(now, dict) else None,
        "text": result.get("weather_comment"),
    })
    return fields


def _follow_up_target(db: Session, farmer, observation_id: str | None) -> FolkObservation | None:
    if observation_id:
        obs = db.get(FolkObservation, observation_id)
        if obs is not None and obs.farmer_id == farmer.id and obs.sign_source == SOURCE_CHAT:
            return obs
    since = datetime.now(timezone.utc) - timedelta(minutes=FOLLOW_UP_MINUTES)
    return db.scalar(
        select(FolkObservation)
        .where(
            FolkObservation.farmer_id == farmer.id,
            FolkObservation.sign_source == SOURCE_CHAT,
            FolkObservation.observed_at >= since,
        )
        .order_by(FolkObservation.observed_at.desc())
        .limit(1)
    )


def record_chat(db: Session, farmer, result: dict[str, Any], words: str, language: str,
                pending_observation_id: str | None = None) -> FolkObservation | None:
    """Save (or, for a follow-up answer, update) the observation for one chat turn."""
    words = (words or "").strip()
    if not words:
        return None
    if result.get("answers_pending"):
        obs = _follow_up_target(db, farmer, pending_observation_id)
        if obs is None:
            return None
        obs.original_text = f"{obs.original_text} · {words}"[:1000]
        fields = _chat_fields(result, _utc(obs.observed_at) or datetime.now(timezone.utc))
        if fields["answer_label"] or fields["sign_code"]:
            for key, value in fields.items():
                setattr(obs, key, value)
        db.commit()
        db.refresh(obs)
        return obs
    if result.get("message_type") not in NEW_MESSAGE_TYPES:
        return None  # small talk, off-topic
    now = datetime.now(timezone.utc)
    obs = FolkObservation(
        farmer_id=farmer.id,
        input_mode="text",  # text only; audio is never stored
        original_text=words[:1000],
        transcript="",
        original_text_en="",
        language=language,
        audio_ref=None,
        audio_retained=False,
        observed_at=now,
        latitude=farmer.latitude,
        longitude=farmer.longitude,
        district=farmer.district or "",
        region=farmer.region or "",
        source_kind="farmer",
        dataset_tag="",
        evaluation_status=STATUS,
        evaluation_due_at=None,
        sign_source=SOURCE_CHAT,
        reporter_key=farmer.id,
        **_chat_fields(result, now),
    )
    db.add(obs)
    db.commit()
    db.refresh(obs)
    return obs


# ------------------------------------------------------------------- saving --


def save(db: Session, farmer, info: dict, source: str, words: str, language: str,
         forecast: dict | None) -> tuple[FolkObservation, bool]:
    """Save one observation. The same farmer saving the same sign on the same
    day gets the existing row back (it would count once anyway)."""
    now = datetime.now(timezone.utc)
    day_start = datetime(now.year, now.month, now.day, tzinfo=timezone.utc)
    existing = db.scalar(
        select(FolkObservation).where(
            FolkObservation.farmer_id == farmer.id,
            FolkObservation.sign_code == info["code"],
            FolkObservation.evaluation_status == STATUS,
            FolkObservation.observed_at >= day_start,
            FolkObservation.sign_source != SOURCE_DEMO,
        )
    )
    if existing is not None:
        return existing, False
    plan = plan_check(info, now)
    obs = FolkObservation(
        farmer_id=farmer.id,
        input_mode="text",
        original_text=(words or "").strip()[:1000],
        transcript="",
        original_text_en="",
        language=language,
        audio_ref=None,
        audio_retained=False,
        observed_at=now,
        latitude=farmer.latitude,
        longitude=farmer.longitude,
        district=farmer.district or "",
        region=farmer.region or "",
        source_kind="farmer",
        dataset_tag="",
        evaluation_status=STATUS,
        evaluation_due_at=None,
        sign_code=info["code"],
        sign_source=source,
        sign_name=info["name"],
        prediction_type=info["prediction_type"],
        prediction_text=info["prediction_text"],
        time_scale=info["time_scale"],
        window_hours=plan["window_hours"],
        check_date=plan["check_date"],
        check_date_source=plan["check_date_source"],
        forecast_snapshot=_clean_forecast(forecast),
        reporter_key=farmer.id,
    )
    db.add(obs)
    db.commit()
    db.refresh(obs)
    return obs, True


def set_check_date(db: Session, obs: FolkObservation, when: date) -> FolkObservation:
    if obs.check_date is not None and obs.check_date_source != "chosen by the farmer":
        raise ValueError("This observation already has a check date from the sign.")
    observed = (_utc(obs.observed_at) or datetime.now(timezone.utc)).date()
    if when <= observed:
        raise ValueError("Choose a date after the day you saw the sign.")
    if when > observed + timedelta(days=550):
        raise ValueError("Choose a date within the next 18 months.")
    obs.check_date = when
    obs.check_date_source = "chosen by the farmer"
    db.commit()
    db.refresh(obs)
    return obs


def verdict_lock_at(obs: FolkObservation) -> datetime | None:
    first = _utc(obs.farmer_verdict_first_at)
    return first + timedelta(days=settings.verdict_edit_days) if first else None


def can_give_verdict(obs: FolkObservation) -> bool:
    if obs.sign_source == SOURCE_DEMO or obs.check_date is None or _today() < obs.check_date:
        return False
    lock = verdict_lock_at(obs)
    return lock is None or datetime.now(timezone.utc) <= lock


def set_farmer_verdict(db: Session, obs: FolkObservation, verdict: str) -> FolkObservation:
    if verdict not in VERDICTS:
        raise ValueError("Verdict must be yes, no or not_sure.")
    if obs.check_date is None:
        raise ValueError("Choose when you want to be reminded first.")
    if _today() < obs.check_date:
        raise ValueError(f"You can answer from {obs.check_date.isoformat()}.")
    if not can_give_verdict(obs):
        raise ValueError(f"Answers can be changed for {settings.verdict_edit_days} days only.")
    now = datetime.now(timezone.utc)
    obs.farmer_verdict = verdict
    obs.farmer_verdict_at = now
    if obs.farmer_verdict_first_at is None:
        obs.farmer_verdict_first_at = now
    # keep the older yes/no field in step for the existing screens
    obs.reported_occurred = {"yes": True, "no": False}.get(verdict)
    obs.reported_at = now
    db.commit()
    db.refresh(obs)
    return obs


# ----------------------------------------------------------- weather verdict --


def _location(obs: FolkObservation) -> tuple[float, float]:
    if obs.latitude is not None and obs.longitude is not None:
        return float(obs.latitude), float(obs.longitude)
    return coords_for_region(obs.region or "")


def judge(prediction: str, rains: list[float]) -> tuple[str, dict[str, Any]]:
    """hit / miss / unavailable for one complete window of daily rain (mm)."""
    rainy = settings.rainy_day_mm
    longest = run = 0
    for mm in rains:
        run = run + 1 if mm < rainy else 0
        longest = max(longest, run)
    facts: dict[str, Any] = {
        "days": len(rains),
        "rainy_days": sum(1 for mm in rains if mm >= rainy),
        "total_mm": round(sum(rains), 1),
        "max_day_mm": round(max(rains), 1) if rains else None,
        "longest_dry_spell_days": longest,
    }
    if prediction == "rain":
        facts["rule"] = f"at least one day with {rainy:g} mm or more"
        return ("hit" if facts["rainy_days"] else "miss"), facts
    if prediction == "heavy_rain":
        facts["rule"] = (f"a day with {settings.heavy_rain_day_mm:g} mm or more, or "
                         f"{settings.heavy_rain_total_mm:g} mm or more in the window")
        ok = (facts["max_day_mm"] or 0) >= settings.heavy_rain_day_mm or facts["total_mm"] >= settings.heavy_rain_total_mm
        return ("hit" if ok else "miss"), facts
    if prediction == "no_rain":
        facts["rule"] = f"no day with {rainy:g} mm or more"
        return ("miss" if facts["rainy_days"] else "hit"), facts
    if prediction == "drought":
        need = settings.drought_dry_spell_days
        facts["rule"] = f"{need} days or more in a row below {rainy:g} mm"
        if len(rains) < need:
            facts["reason"] = "the window is shorter than the drought rule"
            return "unavailable", facts
        return ("hit" if longest >= need else "miss"), facts
    facts["reason"] = "not a rain prediction"
    return "unavailable", facts


def weather_check(db: Session, obs: FolkObservation) -> str | None:
    """Fill in the weather verdict once the window has closed. Returns it, or
    None when it is too early or data may still arrive."""
    if obs.prediction_type not in WEATHER_TYPES or obs.check_date is None:
        return None
    today = _today()
    start = (_utc(obs.observed_at) or datetime.now(timezone.utc)).date()
    end = obs.check_date
    if end >= today:
        return None  # the window is not over yet
    lat, lon = _location(obs)
    try:
        records, missing = weather.get_range(db, lat, lon, start, end)
    except Exception as exc:  # noqa: BLE001 - weather service down: retry later
        db.rollback()
        logger.info("weather check failed for %s: %s", obs.id, exc)
        records, missing = [], [start]
    if missing:
        if today <= end + timedelta(days=settings.weather_verdict_give_up_days):
            return None
        obs.weather_verdict = "unavailable"
        obs.weather_detail = {"reason": f"{len(missing)} day(s) of measured rain are missing",
                              "window": [start.isoformat(), end.isoformat()]}
    else:
        rains = [float(r.rainfall_mm) for r in records if r.rainfall_mm is not None]
        verdict, facts = judge(obs.prediction_type, rains)
        facts["window"] = [start.isoformat(), end.isoformat()]
        facts["source"] = ", ".join(sorted({r.source for r in records})) or "Open-Meteo"
        obs.weather_verdict = verdict
        obs.weather_detail = facts
    obs.weather_checked_at = datetime.now(timezone.utc)
    db.commit()
    return obs.weather_verdict


def weather_cycle(db: Session, limit: int = 50) -> dict[str, int]:
    """Worker job: weather verdicts for closed windows (real rows only)."""
    rows = db.scalars(
        select(FolkObservation)
        .where(
            FolkObservation.evaluation_status == STATUS,
            FolkObservation.sign_source != SOURCE_DEMO,
            FolkObservation.weather_verdict.is_(None),
            FolkObservation.prediction_type.in_(WEATHER_TYPES),
            FolkObservation.check_date.is_not(None),
            FolkObservation.check_date < _today(),
        )
        .limit(limit)
    ).all()
    done = 0
    for obs in rows:
        if weather_check(db, obs):
            done += 1
    return {"weather_checked": done, "candidates": len(rows)}


# ------------------------------------------------------------------- scoring --


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    """95% Wilson score interval for k successes in n trials."""
    if n <= 0:
        return None
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return round(max(0.0, centre - half) * 100, 1), round(min(1.0, centre + half) * 100, 1)


def score_block(k: int, n: int, minimum: int | None = None) -> dict[str, Any]:
    minimum = settings.score_min_verdicts if minimum is None else minimum
    scored = n >= minimum and n > 0
    return {
        "k": k,
        "n": n,
        "early": not scored,
        "percent": round(100 * k / n) if scored else None,
        "interval": wilson(k, n) if scored else None,
    }


def _approved_web_codes(db: Session) -> set[str]:
    keys = db.scalars(select(WebLookup.query_key).where(WebLookup.status == "approved")).all()
    return {f"web:{k}"[:200] for k in keys}


def _rows(db: Session, dataset: str, zone: str = "", scale: str = "", code: str = "") -> list[FolkObservation]:
    stmt = select(FolkObservation).where(
        FolkObservation.evaluation_status == STATUS, FolkObservation.sign_code.is_not(None)
    )
    if dataset == "demo":
        stmt = stmt.where(FolkObservation.sign_source == SOURCE_DEMO)
    else:
        approved = _approved_web_codes(db)
        conds = [FolkObservation.sign_source == SOURCE_CATALOGUE]
        if approved:
            conds.append((FolkObservation.sign_source == SOURCE_WEB) & FolkObservation.sign_code.in_(approved))
        stmt = stmt.where(or_(*conds))
    if zone:
        stmt = stmt.where(FolkObservation.region == zone)
    if scale in (SHORT_TERM, SEASONAL):
        stmt = stmt.where(FolkObservation.time_scale == scale)
    if code:
        stmt = stmt.where(FolkObservation.sign_code == code)
    return list(db.scalars(stmt).all())


def _dedupe(rows: list[FolkObservation]) -> list[dict[str, Any]]:
    """One entry per (reporter, sign, day): the same farmer reporting the same
    sign on the same day counts once. The latest farmer verdict wins; a
    weather hit/miss wins over "unavailable"."""
    groups: dict[tuple, list[FolkObservation]] = defaultdict(list)
    for r in rows:
        day = (_utc(r.observed_at) or datetime.now(timezone.utc)).date()
        groups[(r.reporter_key or r.farmer_id, r.sign_code, day)].append(r)
    out = []
    for (_reporter, code, _day), items in groups.items():
        with_verdict = [i for i in items if i.farmer_verdict]
        latest = max(with_verdict, key=lambda i: _utc(i.farmer_verdict_at) or datetime.min.replace(tzinfo=timezone.utc)) \
            if with_verdict else None
        weather_v = next((i.weather_verdict for i in items if i.weather_verdict in ("hit", "miss")), None) \
            or next((i.weather_verdict for i in items if i.weather_verdict), None)
        stamps = [t for i in items for t in (_utc(i.farmer_verdict_at), _utc(i.weather_checked_at), _utc(i.created_at)) if t]
        first = items[0]
        out.append({
            "code": code,
            "name": first.sign_name,
            "zone": first.region or "",
            "time_scale": first.time_scale or "",
            "prediction_type": first.prediction_type,
            "farmer": latest.farmer_verdict if latest else None,
            "weather": weather_v,
            "updated": max(stamps) if stamps else None,
        })
    return out


def _tally(entries: list[dict[str, Any]], minimum: int | None = None) -> dict[str, Any]:
    yes = sum(1 for e in entries if e["farmer"] == "yes")
    no = sum(1 for e in entries if e["farmer"] == "no")
    hits = sum(1 for e in entries if e["weather"] == "hit")
    misses = sum(1 for e in entries if e["weather"] == "miss")
    return {
        "farmer": {**score_block(yes, yes + no, minimum),
                   "not_sure": sum(1 for e in entries if e["farmer"] == "not_sure")},
        "weather": {**score_block(hits, hits + misses, minimum),
                    "unavailable": sum(1 for e in entries if e["weather"] == "unavailable"),
                    "applies": any(e["prediction_type"] in WEATHER_TYPES for e in entries)},
    }


def _display_name(code: str, fallback: str) -> str:
    from . import folk_signs

    sign = folk_signs.SIGN_BY_CODE.get(code)
    return sign["name"] if sign else fallback


def reliability_table(db: Session, dataset: str = "real", zone: str = "", scale: str = "") -> dict[str, Any]:
    entries = _dedupe(_rows(db, dataset, zone, scale))
    by_code: dict[str, list[dict]] = defaultdict(list)
    for e in entries:
        by_code[e["code"]].append(e)
    signs = []
    for code, items in by_code.items():
        tally = _tally(items)
        zones = []
        per_zone: dict[str, list[dict]] = defaultdict(list)
        for e in items:
            if e["zone"]:
                per_zone[e["zone"]].append(e)
        for z, z_items in sorted(per_zone.items()):
            zt = _tally(z_items, settings.zone_min_verdicts)
            if not zt["farmer"]["early"] or not zt["weather"]["early"]:
                zones.append({"zone": z, **zt})
        updated = max((e["updated"] for e in items if e["updated"]), default=None)
        signs.append({
            "code": code,
            "name": _display_name(code, items[0]["name"]),
            "source": "web" if code.startswith("web:") else "catalogue",
            "time_scale": items[0]["time_scale"],
            "prediction_type": items[0]["prediction_type"],
            "reports": len(items),
            **tally,
            "zones": zones,
            "last_updated": updated.isoformat() if updated else None,
        })
    signs.sort(key=lambda s: (-s["reports"], s["name"]))
    scored = [s["farmer"]["percent"] for s in signs if s["farmer"]["percent"] is not None]
    weather_scored = [s["weather"]["percent"] for s in signs if s["weather"]["percent"] is not None]
    return {
        "dataset": dataset,
        "signs": signs,
        "overall": {
            "farmer_percent": round(sum(scored) / len(scored)) if scored else None,
            "farmer_signs": len(scored),
            "weather_percent": round(sum(weather_scored) / len(weather_scored)) if weather_scored else None,
            "weather_signs": len(weather_scored),
            "signs_total": len(signs),
        },
    }


# ------------------------------------------------------------ chatbot line --

CHAT_TEXT: dict[str, dict[str, str]] = {
    "farmer": {
        "en": "Farmers confirmed this sign {pct}% of the time ({k} of {n} reports).",
        "hi": "किसानों ने इस संकेत को {pct}% बार सही बताया ({n} में से {k} रिपोर्ट)।",
        "kn": "ರೈತರು ಈ ಸಂಕೇತವನ್ನು {pct}% ಬಾರಿ ನಿಜವೆಂದು ದೃಢಪಡಿಸಿದ್ದಾರೆ ({n} ವರದಿಗಳಲ್ಲಿ {k}).",
        "mr": "शेतकऱ्यांनी हा संकेत {pct}% वेळा खरा ठरल्याचं सांगितलं ({n} पैकी {k} अहवाल).",
    },
    "weather": {
        "en": " Our weather check agreed {pct}% of the time ({k} of {n} checks).",
        "hi": " हमारी मौसम जाँच {pct}% बार सहमत रही ({n} में से {k} जाँच)।",
        "kn": " ನಮ್ಮ ಹವಾಮಾನ ಪರಿಶೀಲನೆ {pct}% ಬಾರಿ ಒಪ್ಪಿತು ({n} ಪರಿಶೀಲನೆಗಳಲ್ಲಿ {k}).",
        "mr": " आमची हवामान तपासणी {pct}% वेळा सहमत ठरली ({n} पैकी {k} तपासण्या).",
    },
    "few": {
        "en": "{x} farmers have reported on this so far, too few to score.",
        "hi": "अब तक {x} किसानों ने इस पर रिपोर्ट दी है, अंक देने के लिए बहुत कम।",
        "kn": "ಇಲ್ಲಿಯವರೆಗೆ {x} ರೈತರು ಇದರ ಬಗ್ಗೆ ವರದಿ ಮಾಡಿದ್ದಾರೆ, ಅಂಕ ನೀಡಲು ತುಂಬಾ ಕಡಿಮೆ.",
        "mr": "आतापर्यंत {x} शेतकऱ्यांनी यावर अहवाल दिला आहे, गुण देण्यासाठी खूप कमी.",
    },
}


def _chat(key: str, language: str, **kw: Any) -> str:
    texts = CHAT_TEXT[key]
    return (texts.get(language) or texts["en"]).format(**kw)


def chat_reliability(db: Session, code: str, language: str = "en") -> dict[str, Any] | None:
    """The chatbot's reliability line from REAL farmer verdicts only (never demo).
    None when nobody has reported on this sign yet."""
    try:
        entries = _dedupe(_rows(db, "real", code=code))
    except Exception as exc:  # noqa: BLE001 - the chat must still answer
        db.rollback()
        logger.info("sign score lookup failed: %s", exc)
        return None
    tally = _tally(entries)
    farmer, wx = tally["farmer"], tally["weather"]
    reported = farmer["n"] + farmer["not_sure"]
    if reported == 0:
        return None
    if farmer["percent"] is None:
        return {"measured": False, "scored": False, "reports": reported, "text": _chat("few", language, x=reported)}
    text = _chat("farmer", language, pct=farmer["percent"], k=farmer["k"], n=farmer["n"])
    if wx["percent"] is not None:
        text += _chat("weather", language, pct=wx["percent"], k=wx["k"], n=wx["n"])
    return {
        "measured": True,
        "scored": True,
        "dataset": "farmer_verdicts",
        "farmer": farmer,
        "weather": wx,
        "text": text,
    }


# --------------------------------------------------------------- serialising --

OUTCOME: dict[str, dict[str, str]] = {
    "rain": {"en": "rain", "hi": "बारिश", "kn": "ಮಳೆ", "mr": "पाऊस"},
    "heavy_rain": {"en": "heavy rain", "hi": "भारी बारिश", "kn": "ಭಾರೀ ಮಳೆ", "mr": "मुसळधार पाऊस"},
    "no_rain": {"en": "dry weather (no rain)", "hi": "सूखा मौसम (बारिश नहीं)", "kn": "ಒಣ ಹವೆ (ಮಳೆ ಇಲ್ಲ)",
                "mr": "कोरडं हवामान (पाऊस नाही)"},
    "drought": {"en": "a drought", "hi": "सूखा", "kn": "ಬರ", "mr": "दुष्काळ"},
    "good_harvest": {"en": "a good harvest", "hi": "अच्छी फसल", "kn": "ಉತ್ತಮ ಬೆಳೆ", "mr": "चांगलं पीक"},
    "poor_harvest": {"en": "a poor harvest", "hi": "कमज़ोर फसल", "kn": "ಕಳಪೆ ಬೆಳೆ", "mr": "कमी पीक"},
}
QUESTION: dict[str, str] = {
    "en": "You saw {sign} on {date}. Did {outcome} follow?",
    "hi": "आपने {date} को {sign} देखा था। क्या उसके बाद {outcome} हुआ?",
    "kn": "ನೀವು {date} ರಂದು {sign} ನೋಡಿದ್ದಿರಿ. ಅದರ ನಂತರ {outcome} ಆಯಿತೇ?",
    "mr": "तुम्ही {date} रोजी {sign} पाहिलं होतं. त्यानंतर {outcome} झालं का?",
}
QUESTION_OTHER: dict[str, str] = {
    "en": "You saw {sign} on {date}. Did what it foretold come true?",
    "hi": "आपने {date} को {sign} देखा था। क्या इसका बताया हुआ सच हुआ?",
    "kn": "ನೀವು {date} ರಂದು {sign} ನೋಡಿದ್ದಿರಿ. ಅದು ಸೂಚಿಸಿದ್ದು ನಿಜವಾಯಿತೇ?",
    "mr": "तुम्ही {date} रोजी {sign} पाहिलं होतं. त्याने सांगितलेलं खरं ठरलं का?",
}


def _sign_label(obs: FolkObservation, language: str) -> str:
    if language != "en" and obs.sign_code and not obs.sign_code.startswith("web:"):
        info = catalogue_info(obs.sign_code)
        local = (info or {}).get("local_names", {}).get(language)
        if not local and language == "mr":
            local = (info or {}).get("local_names", {}).get("hi")
        if local:
            return local
    return obs.sign_name or obs.sign_code or ""


def question(obs: FolkObservation, language: str = "en") -> str:
    observed = _utc(obs.observed_at) or datetime.now(timezone.utc)
    day = f"{observed.day} {observed.strftime('%b')}"
    outcome = OUTCOME.get(obs.prediction_type or "")
    sign = _sign_label(obs, language)
    if outcome:
        template = QUESTION.get(language) or QUESTION["en"]
        return template.format(sign=sign, date=day, outcome=outcome.get(language) or outcome["en"])
    template = QUESTION_OTHER.get(language) or QUESTION_OTHER["en"]
    return template.format(sign=sign, date=day)


def status_of(obs: FolkObservation) -> str:
    return {"yes": "came_true", "no": "did_not_happen", "not_sure": "not_sure"}.get(obs.farmer_verdict or "", "waiting")


def observation_dict(obs: FolkObservation, language: str = "en") -> dict[str, Any]:
    lock = verdict_lock_at(obs)
    today = _today()
    return {
        "id": obs.id,
        "sign_code": obs.sign_code,
        "sign_name": obs.sign_name,
        "sign_source": obs.sign_source,
        "words": obs.original_text,
        "language": obs.language,
        "observed_at": (_utc(obs.observed_at) or datetime.now(timezone.utc)).isoformat(),
        "zone": obs.region or "",
        "prediction_type": obs.prediction_type,
        "prediction_text": obs.prediction_text,
        "time_scale": obs.time_scale,
        "window_hours": obs.window_hours,
        "check_date": obs.check_date.isoformat() if obs.check_date else None,
        "check_date_source": obs.check_date_source,
        "needs_check_date": obs.check_date is None,
        "forecast": obs.forecast_snapshot,
        "status": status_of(obs),
        "farmer_verdict": obs.farmer_verdict,
        "farmer_verdict_at": _utc(obs.farmer_verdict_at).isoformat() if obs.farmer_verdict_at else None,
        "editable_until": lock.isoformat() if lock else None,
        "can_answer": can_give_verdict(obs),
        "due": bool(obs.check_date and obs.check_date <= today and not obs.farmer_verdict and can_give_verdict(obs)),
        "weather_applies": obs.prediction_type in WEATHER_TYPES,
        "weather_verdict": obs.weather_verdict,
        "weather_detail": obs.weather_detail,
        "counts_in_scores": obs.sign_source == SOURCE_CATALOGUE,
        "question": question(obs, language),
        "answer_label": obs.answer_label,
        "reading_headline": obs.reading_headline or "",
    }


def farmer_observations(db: Session, farmer_id: str, limit: int = 300) -> list[FolkObservation]:
    """The signed-in farmer's own real observations, newest first. Demo rows never."""
    return list(db.scalars(
        select(FolkObservation)
        .where(
            FolkObservation.farmer_id == farmer_id,
            FolkObservation.evaluation_status == STATUS,
            FolkObservation.sign_source != SOURCE_DEMO,
            FolkObservation.source_kind == "farmer",
        )
        .order_by(FolkObservation.observed_at.desc())
        .limit(limit)
    ).all())
