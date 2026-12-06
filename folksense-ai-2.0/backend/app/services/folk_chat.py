"""FolkSense chatbot: a folk-sign interpreter (Gemini, with an offline fallback).

A farmer reports something seen in nature (or a crop problem). The message is
matched against the folk-sign catalogue (services/folk_signs.py); the weather
link and reliability are computed in code from the real forecast and stored
outcomes. Gemini only explains the matched folk readings in the farmer's
language and suggests actions. Without Gemini, the same answer is built from
the catalogue alone.

Gemini also names which weather factor drives the problem (for example rainy
days for fungal disease, hot days for heat stress). The month-by-month chart is
then COMPUTED here from ten years of measured weather at the farmer's location
(Open-Meteo archive); the model never supplies the numbers.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from ..config import settings
from ..constants import SEASON_LABELS, season_for
from ..data.folk_practices import folk_practices_text
from ..data.regions import resolve_location
from . import folk_signs, gemini, interpretation, research, weather, weather_now

logger = logging.getLogger("folksense.folk_chat")

MAX_CHARS = 1200
HISTORY_YEARS = 10
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


ChatUnavailable = gemini.GeminiUnavailable  # kept for the router


# ------------------------------------------------------ monthly risk chart --

# driver -> (label, test on one day's values). A day with missing values is skipped.
DRIVERS: dict[str, tuple[str, Any]] = {
    "rain_days": ("Rainy days (2.5 mm or more)", lambda r, hi, lo: r is not None and r >= 2.5),
    "heavy_rain": ("Heavy-rain days (20 mm or more)", lambda r, hi, lo: r is not None and r >= 20),
    "dry_days": ("Dry days (under 1 mm)", lambda r, hi, lo: r is not None and r < 1),
    "hot_days": ("Hot days (35 °C or hotter)", lambda r, hi, lo: hi is not None and hi >= 35),
    "cool_nights": ("Cool nights (15 °C or colder)", lambda r, hi, lo: lo is not None and lo <= 15),
    "warm_wet": (
        "Warm, wet days (rain and 22–32 °C)",
        lambda r, hi, lo: r is not None and hi is not None and r >= 1 and 22 <= hi <= 32,
    ),
}

_history_cache: dict[str, dict[date, dict]] = {}
_history_lock = threading.Lock()


def _history(lat: float, lon: float) -> dict[date, dict]:
    key = f"{round(lat, 1)},{round(lon, 1)}"
    with _history_lock:
        if key in _history_cache:
            return _history_cache[key]
    end_year = date.today().year - 1
    series = weather.archive_series(
        round(lat, 1), round(lon, 1), date(end_year - HISTORY_YEARS + 1, 1, 1), date(end_year, 12, 31)
    )
    with _history_lock:
        _history_cache[key] = series
    return series


def monthly_risk(farmer, driver: str) -> dict[str, Any] | None:
    if driver not in DRIVERS:
        return None
    label, test = DRIVERS[driver]
    loc = resolve_location(farmer.latitude, farmer.longitude, farmer.region, farmer.district)
    try:
        series = _history(loc["latitude"], loc["longitude"])
    except Exception as exc:  # noqa: BLE001 - chart is optional
        logger.warning("history unavailable for chart: %s", exc)
        return None
    hits = [0] * 12
    valid = [0] * 12
    for day, v in series.items():
        r, hi, lo = v.get("rainfall_mm"), v.get("temp_max_c"), v.get("temp_min_c")
        needed = (hi,) if driver == "hot_days" else (lo,) if driver == "cool_nights" else (r,)
        if any(x is None for x in needed):
            continue
        valid[day.month - 1] += 1
        if test(r, hi, lo):
            hits[day.month - 1] += 1
    if not any(valid):
        return None
    months = [
        {"month": MONTHS[i], "percent": round(100 * hits[i] / valid[i]) if valid[i] else None}
        for i in range(12)
    ]
    years = sorted({d.year for d in series})
    ranked = sorted((m for m in months if m["percent"] is not None), key=lambda m: m["percent"], reverse=True)
    return {
        "driver": driver,
        "label": label,
        "place": loc["label"],
        "years": f"{years[0]}–{years[-1]}" if years else "",
        "months": months,
        "peak_months": [m["month"] for m in ranked[:3] if m["percent"]],
        "current_month": MONTHS[date.today().month - 1],
        "source": "Open-Meteo historical weather archive",
    }


# ----------------------------------------------------------------- context --

SYSTEM_PROMPT = """You are FolkSense, a FOLK-SIGN INTERPRETER for Indian farmers.
Farmers tell you what they notice in nature: animals, birds, insects, clouds,
sky colour, wind, moon, stars, nakshatras, festivals and months, trees, or
problems on their crop. An animal or plant is NEVER the topic: it is a SIGN.
Your job is to say what traditional folk knowledge reads from that sign,
whether the farmer's real forecast agrees (only for short-term signs), and
what to do.

You may ONLY use the MATCHED SIGNS listed below. They are the only folk beliefs
you know for this message.

Decide "kind":
- "sign": matched signs exist and the farmer reports something seen, heard or
  happening (or asks about a nakshatra, month or festival saying).
- "problem": a problem on the crop itself (leaf spots, a named pest or
  disease, wilting) and no matched sign fits. Answer with folk practices.
- "unknown": nothing matched. Say plainly, in {language_name}: "I don't have a
  recorded folk sign for this". Do NOT invent a belief and do NOT say anything
  about the creature or thing itself. Ask one short question about what they
  saw.
- "fact": ONLY when the farmer explicitly asks "what is X" / "X kya hai". Give
  2 short factual sentences, then the matched folk sign about X if any.

Hard rules:
1. Never describe an animal's biology, diet, habitat, appearance or whether it
   is useful, unless kind is "fact". No encyclopedia answers. Never write
   catalogue codes (like camel_restless) in text the farmer reads.
2. Never invent a belief, saying, proverb, hit rate, percentage, rainfall
   amount or calendar date. Legends and traditional signs have NO measured
   accuracy: always call them traditional beliefs, not yet measured. A sign
   whose Reliability line gives counts (e.g. "10 of 12 ... came true") IS
   measured: quote those counts and never call it "not yet measured".
3. Proverbs: when a matched sign has a proverb, the reply MUST quote it EXACTLY
   as written, in double quotes, in its original wording (never correct, translate or
   transliterate it), then give its meaning in {language_name}.
4. Forecast: use ONLY the window named in each sign's weather link: "the next
   72 hours", or "the next 24 hours (hourly forecast)" for signs about tonight,
   immediate rain or a few hours. If the link says hourly data is not
   available, say so plainly. Use the weather link and numbers given; never
   mention a 7-day, 3-day or any other window and never state numbers that are
   not given. Seasonal signs (moon, nakshatra,
   month, festival, seasonal wind, stars): do NOT compare with the forecast;
   say it is a long-range belief. Use the period note as given; never work out
   Hindu calendar dates yourself.
4b. Science: each sign has a "Science" line. Explain why the sign might work
   using ONLY that line, and say how strong the support is. If the Science line
   says no evidence, say: "No scientific evidence found for this sign. It is a
   traditional belief only." (in {language_name}). If it says not researched or
   unreachable, say the science could not be checked. NEVER explain the science
   from your own knowledge.
4b2. "Source paper" lines are an author's claim from a published paper, not
   tested science. If you mention one, say "the source paper explains (not
   independently verified): ..." using only that text. Never present it as
   science and never add reasoning of your own.
4c. End the reply with the BOTTOM LINE given below (in {language_name}, same
   meaning, same numbers).
5. Conflicts: if a matched sign has a conflict note, say clearly that the
   traditional sayings disagree, quote BOTH proverbs, and ask the farmer for
   their region or what they have seen locally. Never pick one side.
6. Related signs listed together (same creature) should all be mentioned
   briefly, e.g. every sparrow saying. A sign marked "RECORDED IN SEVERAL
   SOURCES" is ONE sign: describe it once and say it is recorded in several
   sources; never repeat it per source.
6b. A sign marked "RECORDED OBSERVATION" comes from a study table and has no
   proverb: do not quote one and do not say the wording is missing.
7. If the farmer states a cause ("I think it's pests"), treat it as context:
   when a sign has both a weather and a pest reading, explain both and say
   which one their detail points to.
8. "reply": in {language_name}, 2-5 short warm sentences, no markdown.
9. "actions": for kind "sign" return []; the app adds ONE computed step. Put
   that ACTION, translated into {language_name} with the same meaning, in
   "action". For kind "problem": 3-4 steps. Never give pesticide or medicine
   doses; mention the Krishi Vigyan Kendra only for pests, diseases or
   chemicals. Human health: see a doctor (emergency 108).
9b. Crops: only the farmer's crops listed below exist. Never name or assume any
   other crop (e.g. paddy). If crops are "not recorded", give no crop advice.
10. "follow_up": ONE short question in {language_name}. If a REQUIRED follow-up
    is given below, use it (translated). Otherwise ask only when it helps.
11. "sign_codes": codes of the matched signs you used.
12. For kind "problem" only: "folk" = 2-3 practices ONLY from the practices list
    ({{"name", "how", "evidence": "studied" or "traditional" as listed}}),
    "prevention" = 3-4 short measures. Otherwise leave both empty.
13. "driver": weather factor for the monthly chart, one of warm_wet, rain_days,
    heavy_rain, dry_days, hot_days, cool_nights, or "" when it does not fit
    (always "" for seasonal signs).
14. "topic": 2-5 words in {language_name}.

Today: {today}.
Farmer: zone {region}; district {district}; village {village}; season {season_label}; crops: {crops}.
Weather data now: {forecast}
BOTTOM LINE: {bottom_line}
ACTION: {action}

MATCHED SIGNS for this message (the ONLY folk beliefs you may use):
{matched}
REQUIRED follow-up: {required_follow_up}
ANSWERING A FOLLOW-UP: {answering}

FOLK PRACTICES (only for kind "problem"):
{practices}

Return ONLY JSON:
{{"kind": string, "reply": string, "topic": string, "sign_codes": [string],
  "actions": [string], "action": string, "follow_up": string,
  "folk": [{{"name": string, "how": string, "evidence": string}}],
  "prevention": [string], "driver": string}}
"""


SCIENCE_INSTRUCTION = {
    "strong": "SCIENCE SUPPORT = STRONG. Say science strongly supports this sign and explain why in one sentence "
              "from the note below. Do NOT say there is no evidence.",
    "partial": "SCIENCE SUPPORT = PARTIAL. Say science gives only partial support (a weak sign on its own) and "
               "explain why in one sentence from the note below. Do NOT say there is no evidence.",
    "none": 'SCIENCE SUPPORT = NONE. Say exactly: "No scientific evidence found for this sign. It is a traditional '
            'belief only."',
    "unknown": "SCIENCE SUPPORT = NOT CHECKED. Say the science could not be checked yet. Do not explain it yourself.",
}
NO_EVIDENCE_CLAIM = re.compile(r"[^.]*\b(no scientific (evidence|basis|proof)|not supported by science)\b[^.]*\.\s*", re.I)


def _matched_text(cards: list[dict], follow_ups: dict[str, str]) -> str:
    if not cards:
        return "(none - nothing in our catalogue matches this message)"
    out = []
    for c in cards:
        readings = " | ".join(f"[{r['type']}] {r['text']}" for r in c["readings"])
        lines = [f"- {c['code']}: {c['name']}" + (f" ({c['local_name']})" if c["local_name"] else "")]
        legend = c.get("legend")
        if legend:
            if legend.get("record_type") == "observation":
                lines.append("  RECORDED OBSERVATION (from a study table; no proverb).")
            elif legend.get("proverb_text"):
                lines.append(f'  Proverb (quote exactly): "{legend["proverb_text"]}"')
            else:
                lines.append("  Proverb: NOT RECORDED. Do not quote or invent one; say the original wording is not recorded yet.")
            lines.append(f"  Meaning: {legend['meaning_en']}")
            lines.append(f"  Time scale: {legend['time_scale']}; source: {legend['source']}; {legend['status']}")
        else:
            lines.append(f"  Readings: {readings}")
        sci = c.get("science") or {}
        lines.append("  " + SCIENCE_INSTRUCTION.get(sci.get("support", "unknown"), SCIENCE_INSTRUCTION["unknown"]))
        if sci.get("note") and sci.get("support") in ("strong", "partial", "unknown"):
            lines.append(f"  Science note ({sci.get('label', '')}): {sci['note']}")
        paper = c.get("source_paper")
        if paper and paper.get("explanation"):
            lines.append(f"  Source paper ({paper.get('cited_work') or 'cited work not named'}; NOT tested science, "
                         f"not independently verified): {paper['explanation']}")
        elif paper and paper.get("cited_work"):
            lines.append(f"  Recorded in: {paper['cited_work']}")
        group = c.get("group")
        if group:
            lines.append(f"  RECORDED IN SEVERAL SOURCES ({group['count']}): present as ONE sign. Other records: "
                         + "; ".join(f"{a['name']}: {a['meaning']}" for a in group["also"]))
        lines.append(f"  Weather link: {c['weather']['text']}")
        lines.append(f"  Reliability: {c['reliability']['text']}")
        if c.get("period_note"):
            lines.append(f"  Period note: {c['period_note']}")
        if c.get("conflict_note"):
            kind = c.get("conflict_kind") or "contradiction"
            if kind == "unconfirmed":
                lines.append(f"  UNCONFIRMED DETAIL: {c['conflict_note']} Say this detail is unconfirmed and ask the farmer to check with an elder.")
            elif kind == "missing_text":
                lines.append("  NOTE: the original proverb wording is not recorded yet.")
            elif kind == "ask_which":
                lines.append("  NOTE: similar signs of this creature are read differently; the farmer's words "
                             "already say which one this is, so answer for this one only.")
            else:
                lines.append(f"  CONFLICT: {c['conflict_note']}")
        if c.get("related"):
            lines.append("  Related signs: " + ", ".join(r["name"] for r in c["related"]))
        if follow_ups.get(c["code"]):
            lines.append(f"  Suggested follow-up: {follow_ups[c['code']]}")
        out.append("\n".join(lines))
    return "\n".join(out)


def _ask_gemini(messages: list[dict], language: str, farmer, context: dict) -> dict[str, Any]:
    if not settings.gemini_api_key:
        raise ChatUnavailable("no key")
    system = SYSTEM_PROMPT.format(
        language_name=interpretation.LANGUAGE_NAMES.get(language, "English"),
        today=context["today"],
        region=farmer.region or "unknown",
        district=farmer.district or "unknown",
        village=farmer.village or "unknown",
        season_label=SEASON_LABELS.get(context["season"], context["season"]),
        crops=context["crops"] or "not recorded",
        forecast=context["forecast"],
        matched=context["matched"],
        required_follow_up=context["required_follow_up"] or "(none)",
        answering=context.get("answering") or "(no)",
        bottom_line=context.get("bottom_line") or "(none)",
        action=context.get("action") or "(none)",
        practices=folk_practices_text(),
    )
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [
            {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["text"]}]}
            for m in messages
        ],
        "generationConfig": {"temperature": 0.3, "responseMimeType": "application/json"},
    }
    raw = gemini._text(gemini.post(body))
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-zA-Z]*\n?|```$", "", raw).strip()
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {"reply": raw[:1500]}
    except json.JSONDecodeError:
        return {"reply": raw[:1500], "kind": "unknown"}


def _str_list(value: Any, limit: int = 6) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(v).strip()[:300] for v in value if str(v).strip()][:limit]


def _crops(db: Session, farmer) -> list[str]:
    try:
        from ..models import FarmerCrop  # local import: optional context only

        rows = (
            db.query(FarmerCrop)
            .filter(FarmerCrop.farmer_id == farmer.id, FarmerCrop.status == "active")
            .limit(8)
            .all()
        )
        return sorted({r.variety.crop_name for r in rows if r.variety})
    except Exception:  # noqa: BLE001
        return []


PEST_WORDS = re.compile(r"pest|insect|worm|grub|caterpillar|कीड़|कीट|इल्ली|कीडे|ಕೀಟ|ಹುಳು", re.I)
FACT_QUESTION = re.compile(r"^\s*(what\s+is|what's|what\s+are|who\s+is)\b|क्या\s+(है|होता|होती)|ಎಂದರೇನು|म्हणजे\s+काय", re.I)
def _card_sentence(c: dict) -> str:
    legend = c.get("legend")
    if legend:
        if legend.get("record_type") == "observation":
            text = f'{c["name"]}. Recorded observation: {legend["meaning_en"]}'
        elif legend.get("proverb_text"):
            text = f'{c["name"]}. Saying: "{legend["proverb_text"]}" Meaning: {legend["meaning_en"]}'
        else:
            text = f'{c["name"]}. The original wording of this saying is not recorded yet. Meaning: {legend["meaning_en"]}'
        if c.get("conflict_kind") == "unconfirmed":
            text += f" This detail is unconfirmed: {c['conflict_note']} Please check with an elder in your village."
    else:
        text = f"{c['name']}: " + " ".join(r["text"] for r in c["readings"])
    if c.get("group"):
        text += f" {c['group']['label']}."
    sci = c.get("science") or {}
    if sci.get("note"):
        text += f" Why it might work: {sci['note']}"
    paper = c.get("source_paper")
    if paper and paper.get("explanation"):
        text += f" Explanation given in the source paper (not independently verified): {paper['explanation']}"
    if c["weather"]["verdict"] == "seasonal":
        text += " This is a long-range (seasonal) belief, not compared with the next-72-hour forecast."
    elif c["weather"]["verdict"] not in ("not_applicable",):
        text += f" {c['weather']['text']}"
    return text


def _offline_answer(text: str, cards: list[dict], required_follow_up: str) -> dict[str, Any]:
    """Catalogue-only answer (English) when Gemini is not available."""
    if not cards:
        return {
            "kind": "unknown",
            "reply": "I don't have a recorded folk sign for this.",
            "topic": "No recorded folk sign",
            "actions": [],
            "follow_up": "Can you tell me which animal, bird, insect, cloud, star or tree you noticed, and what it was doing?",
            "sign_codes": [],
        }
    conflict = next(
        (c for c in cards if c.get("conflict_note") and (c.get("conflict_kind") or "contradiction") == "contradiction"),
        None,
    )
    parts = []
    if conflict:
        parts.append(f"The traditional sayings disagree here: {conflict['conflict_note']}")
    parts += [_card_sentence(c) for c in cards[:4]]
    parts.append("These are traditional beliefs; only signs marked 'Measured' have accuracy data.")
    reply = " ".join(parts)
    if FACT_QUESTION.search(text):
        reply = "I interpret folk signs rather than describe animals. " + reply

    short_rain = any(
        r["type"] in ("rain", "heavy_rain") and c["weather"]["verdict"] != "seasonal"
        for c in cards for r in c["readings"]
    )
    return {
        "kind": "sign",
        "reply": reply,
        "topic": cards[0]["name"],
        "actions": [],
        "follow_up": required_follow_up or (
            "Which of these matches what you saw?" if len(cards) > 1
            else "In past years, what happened in your area after this?" if cards[0]["weather"]["verdict"] == "seasonal"
            else "Did you see this more than once today?"
        ),
        "sign_codes": [x["code"] for x in cards],
        "driver": "rain_days" if short_rain else "",
    }


LABEL_TEXT = {
    "IN_FOLK_COLLECTION": "In our folk collection",
    "FOLK_SIGN_FOUND_ONLINE": "Found online, not verified by our local data",
    "NOT_A_FOLK_SIGN": "Weather science, not a recognised folk sign",
    "NO_EVIDENCE": "No reliable source found",
    "SOURCES_UNREACHABLE": "Sources could not be reached",
}


def _weather_comment(snap: dict | None) -> str:
    outlook = weather_now.rain_outlook(snap)
    return {
        "rain_likely": "Your weather data shows rain is likely in the next 72 hours.",
        "rain_unlikely": "Your weather data shows rain is unlikely in the next 72 hours.",
        "uncertain": "Your weather data does not give a clear signal for rain in the next 72 hours.",
    }.get(outlook, "Live weather data is unavailable, so I cannot compare.")


def _weather_actions(snap: dict | None) -> list[str]:
    outlook = weather_now.rain_outlook(snap)
    if outlook == "rain_likely":
        return ["Hold off spraying and fertiliser until the rain passes, and clear field drains."]
    if outlook == "rain_unlikely":
        return ["Plan irrigation for the next few days; do not wait for rain."]
    return ["Check the forecast again tomorrow before spraying or irrigating."]


def _web_answer(res: dict, snap: dict | None, language: str) -> dict[str, Any]:
    label = res["label"]
    weather_comment = res.get("weather_comment") or _weather_comment(snap)
    if res.get("quotes_only"):
        # keyless search: short source excerpts only (English), no summarising model
        if label == "FOLK_SIGN_FOUND_ONLINE":
            reply = ("This is not in our folk collection, but some web sources describe a traditional belief "
                     "about it (found online, not verified by our local data). Excerpts: " + res["meaning"])
        elif label == "NOT_A_FOLK_SIGN":
            reply = ("This is not in our folk collection, and the sources I found do not describe it as a folk "
                     "weather sign. What they say: " + res["science"])
        else:
            reply = ("This is not in our folk collection, and I could not find a reliable source that links it "
                     "to weather or crops.")
        if language != "en":
            reply += " (Web excerpts are shown in English.)"
    else:
        if label == "FOLK_SIGN_FOUND_ONLINE":
            reply = res["meaning"] + (f" {res['science']}" if res.get("science") else "")
        elif label == "NOT_A_FOLK_SIGN":
            reply = res["science"] or "This is not a recognised folk sign."
        else:
            reply = ("This is not in our folk collection, and I could not find a reliable source that links it "
                     "to weather or crops.")
    return {
        "reply": reply.strip(),
        "weather_comment": weather_comment,
        "actions": res.get("actions") or _weather_actions(snap),
        "follow_up": res.get("follow_up", ""),
    }


# --------------------------------------------------- message classification --
# Every message is classified before matching:
#   new_observation  matched on its OWN text only (never on earlier turns)
#   follow_up_answer only when the previous bot turn left a pending clarifying
#                    question; it refines that pending sign
#   small_talk / off_topic  a short friendly redirect, no card
# Offline (no Gemini) the same types come from the simple rules below.

ANSWER_WORDS = re.compile(
    r"\b(morning|evening|sunrise|sunset|night|dawn|dusk|noon|yes|no|haan|nahi|subah|shaam)\b|"
    r"सुबह|शाम|रात|हाँ|हां|नहीं|ಬೆಳಿಗ್ಗೆ|ಸಂಜೆ|ರಾತ್ರಿ|ಹೌದು|ಇಲ್ಲ|सकाळ|संध्याकाळ|होय|नाही",
    re.I,
)
SMALL_TALK = re.compile(
    r"^\s*(hi+|hello|hey|namaste|namaskar|thanks?|thank you|thx|ok(ay)?|bye|good (morning|night)|"
    r"i love (you|u)|love (you|u)|dhanyavad|shukriya)\b|धन्यवाद|शुक्रिया|नमस्ते|ಧನ್ಯವಾದ|ನಮಸ್ಕಾರ|नमस्कार",
    re.I,
)
VAGUE_WORDS = re.compile(
    r"\b(wind|breeze|weather|cloud|clouds|cloudy|sky|air|climate)\b|हवा|मौसम|बादल|आसमान|ಗಾಳಿ|ಹವಾಮಾನ|ಮೋಡ|ಆಕಾಶ|वारा|हवामान|ढग|आकाश",
    re.I,
)
WIND_WORDS = re.compile(r"\b(wind|winds|breeze|hawa)\b|हवा|ಗಾಳಿ|वारा", re.I)
VAGUE_QUESTION = {
    "en": "What exactly did you notice? For clouds or sky: the shape, colour and time of day.",
    "hi": "आपने ठीक-ठीक क्या देखा? बादल या आसमान हो तो उसका आकार, रंग और समय बताइए।",
    "kn": "ನೀವು ನಿಖರವಾಗಿ ಏನು ಗಮನಿಸಿದಿರಿ? ಮೋಡ ಅಥವಾ ಆಕಾಶವಾದರೆ ಅದರ ಆಕಾರ, ಬಣ್ಣ ಮತ್ತು ಸಮಯ ಹೇಳಿ.",
    "mr": "तुम्ही नेमकं काय पाहिलं? ढग किंवा आकाश असेल तर आकार, रंग आणि वेळ सांगा.",
}
COMPASS_NAMES = {
    "en": {"N": "north", "NE": "north-east", "E": "east", "SE": "south-east", "S": "south", "SW": "south-west",
           "W": "west", "NW": "north-west"},
    "hi": {"N": "उत्तर", "NE": "उत्तर-पूर्व", "E": "पूर्व", "SE": "दक्षिण-पूर्व", "S": "दक्षिण", "SW": "दक्षिण-पश्चिम",
           "W": "पश्चिम", "NW": "उत्तर-पश्चिम"},
    "kn": {"N": "ಉತ್ತರ", "NE": "ಈಶಾನ್ಯ", "E": "ಪೂರ್ವ", "SE": "ಆಗ್ನೇಯ", "S": "ದಕ್ಷಿಣ", "SW": "ನೈಋತ್ಯ",
           "W": "ಪಶ್ಚಿಮ", "NW": "ವಾಯವ್ಯ"},
    "mr": {"N": "उत्तर", "NE": "ईशान्य", "E": "पूर्व", "SE": "आग्नेय", "S": "दक्षिण", "SW": "नैऋत्य",
           "W": "पश्चिम", "NW": "वायव्य"},
}
WIND_QUESTION = {
    "en": ("Our data shows wind from the {dir} at {speed} km/h. Is that what you feel? "
           "Tell me which direction it comes from and whether it is strong or gentle."),
    "hi": "हमारे आँकड़ों में हवा {dir} दिशा से {speed} किमी/घंटा चल रही है। क्या आपको भी ऐसा लग रहा है? बताइए हवा किस दिशा से आ रही है और तेज़ है या धीमी।",
    "kn": "ನಮ್ಮ ಮಾಹಿತಿಯಲ್ಲಿ ಗಾಳಿ {dir} ದಿಕ್ಕಿನಿಂದ ಗಂಟೆಗೆ {speed} ಕಿ.ಮೀ. ವೇಗದಲ್ಲಿ ಬೀಸುತ್ತಿದೆ. ನಿಮಗೂ ಹಾಗೆಯೇ ಅನಿಸುತ್ತಿದೆಯೇ? ಗಾಳಿ ಯಾವ ದಿಕ್ಕಿನಿಂದ ಬರುತ್ತಿದೆ, ಜೋರಾಗಿದೆಯೇ ಮೆಲ್ಲಗಿದೆಯೇ ಹೇಳಿ.",
    "mr": "आमच्या माहितीनुसार वारा {dir} दिशेकडून ताशी {speed} किमी वेगाने वाहत आहे. तुम्हालाही तसंच जाणवतंय का? वारा कोणत्या दिशेने येतो आणि जोरात आहे की हळू ते सांगा.",
}
WIND_QUESTION_NO_DATA = {
    "en": "Which direction is the wind coming from, and is it strong or gentle?",
    "hi": "हवा किस दिशा से आ रही है, और तेज़ है या धीमी?",
    "kn": "ಗಾಳಿ ಯಾವ ದಿಕ್ಕಿನಿಂದ ಬರುತ್ತಿದೆ, ಜೋರಾಗಿದೆಯೇ ಮೆಲ್ಲಗಿದೆಯೇ?",
    "mr": "वारा कोणत्या दिशेने येतो आणि जोरात आहे की हळू?",
}
REDIRECT = {
    "en": "Thank you! I'm here for signs from nature and your crops. Tell me what you noticed: birds, animals, insects, clouds, wind or trees.",
    "hi": "धन्यवाद! मैं प्रकृति के संकेतों और आपकी फसल के लिए हूँ। बताइए आपने क्या देखा: पक्षी, जानवर, कीड़े, बादल, हवा या पेड़।",
    "kn": "ಧನ್ಯವಾದ! ನಾನು ಪ್ರಕೃತಿಯ ಸಂಕೇತಗಳು ಮತ್ತು ನಿಮ್ಮ ಬೆಳೆಗಾಗಿ ಇದ್ದೇನೆ. ನೀವು ಏನು ಗಮನಿಸಿದಿರಿ ಹೇಳಿ: ಹಕ್ಕಿ, ಪ್ರಾಣಿ, ಕೀಟ, ಮೋಡ, ಗಾಳಿ ಅಥವಾ ಮರ.",
    "mr": "धन्यवाद! मी निसर्गातील संकेत आणि तुमच्या पिकासाठी आहे. तुम्ही काय पाहिलं ते सांगा: पक्षी, प्राणी, कीटक, ढग, वारा किंवा झाडं.",
}
VAGUE_INTRO = {
    "en": "Tell me a little more so I can match it to a folk sign.",
    "hi": "थोड़ा और बताइए ताकि मैं इसे किसी लोक संकेत से मिला सकूँ।",
    "kn": "ಇದನ್ನು ಜನಪದ ಸಂಕೇತಕ್ಕೆ ಹೊಂದಿಸಲು ಸ್ವಲ್ಪ ಹೆಚ್ಚು ಹೇಳಿ.",
    "mr": "थोडं अधिक सांगा, म्हणजे मी ते लोकसंकेताशी जुळवू शकेन.",
}
TYPE_ALIASES = {"nature_sign": "new_observation", "other": "off_topic"}
LAST_TURNS = 6  # the last 3 exchanges, for language and tone only


def _wind_question(snap: dict | None, language: str) -> str:
    lang = language if language in WIND_QUESTION else "en"
    if snap and snap.get("wind_from") and snap.get("wind_speed_kmh") is not None:
        return WIND_QUESTION[lang].format(
            dir=COMPASS_NAMES[lang].get(snap["wind_from"], snap["wind_from"]), speed=f"{snap['wind_speed_kmh']:.0f}"
        )
    return WIND_QUESTION_NO_DATA[lang]


def _chat_only(base: dict, reply: str, follow_up: str = "", pending: dict | None = None,
               provider: str = "") -> dict[str, Any]:
    """No card, no forecast, no reliability block."""
    return {
        **base, "tier": "chat", "label": "", "label_text": "", "kind": "chat", "reply": reply, "topic": "",
        "actions": [], "follow_up": follow_up, "pending": pending, "provider": provider, "footer": "",
        "signs": [], "related": [],
    }


NO_ENTRY = {
    "en": "I have no recorded folk reading for that yet, so I can't say what it means.",
    "hi": "इसके लिए मेरे पास अभी कोई दर्ज लोक-संकेत नहीं है, इसलिए मैं इसका अर्थ नहीं बता सकता।",
    "kn": "ಇದಕ್ಕೆ ನನ್ನ ಬಳಿ ಇನ್ನೂ ದಾಖಲಾದ ಜಾನಪದ ಸೂಚನೆ ಇಲ್ಲ, ಹಾಗಾಗಿ ಅದರ ಅರ್ಥ ಹೇಳಲಾರೆ.",
    "mr": "यासाठी माझ्याकडे अजून नोंदलेला लोकसंकेत नाही, म्हणून त्याचा अर्थ सांगू शकत नाही.",
}
ON_HOLD = {
    "en": "The folk sign we have about this is on hold while its source is checked, so I can't give a reading for it yet.",
    "hi": "इस बारे में हमारा लोक-संकेत अभी रोका गया है, क्योंकि उसके स्रोत की जाँच चल रही है। इसलिए अभी मैं इसका अर्थ नहीं बता सकता।",
    "kn": "ಇದರ ಬಗ್ಗೆ ನಮ್ಮ ಜಾನಪದ ಸೂಚನೆಯ ಮೂಲವನ್ನು ಪರಿಶೀಲಿಸಲಾಗುತ್ತಿದೆ, ಹಾಗಾಗಿ ಈಗ ಅದರ ಅರ್ಥ ಹೇಳಲಾರೆ.",
    "mr": "याबद्दलचा आमचा लोकसंकेत त्याच्या स्रोताची तपासणी होईपर्यंत थांबवला आहे, म्हणून आत्ता त्याचा अर्थ सांगू शकत नाही.",
}
PAIR_INTRO = {
    "en": "Folk knowledge reads this sign in different ways depending on one detail.",
    "hi": "लोक-ज्ञान इस संकेत को एक बात के आधार पर अलग-अलग पढ़ता है।",
    "kn": "ಜಾನಪದ ಜ್ಞಾನ ಈ ಸೂಚನೆಯನ್ನು ಒಂದು ವಿವರದ ಮೇಲೆ ಬೇರೆ ಬೇರೆಯಾಗಿ ಓದುತ್ತದೆ.",
    "mr": "लोकज्ञान हा संकेत एका तपशिलावरून वेगवेगळ्या प्रकारे वाचतं.",
}
NOT_WHICH = {
    "en": "Sorry, I could not tell which one you mean.",
    "hi": "माफ़ कीजिए, मैं समझ नहीं पाया कि आपका मतलब किससे है।",
    "kn": "ಕ್ಷಮಿಸಿ, ನೀವು ಯಾವುದನ್ನು ಉದ್ದೇಶಿಸಿದ್ದೀರಿ ಎಂದು ನನಗೆ ತಿಳಿಯಲಿಲ್ಲ.",
    "mr": "माफ करा, तुम्हाला कोणतं म्हणायचं आहे ते मला कळलं नाही.",
}
UNREACHABLE = {
    "en": "This sign is not in our folk collection, and I could not reach any web sources right now, so I can't say what it means. Here is what your weather data says.",
    "hi": "यह संकेत हमारे लोक-संग्रह में नहीं है, और अभी मैं किसी वेब स्रोत तक नहीं पहुँच सका, इसलिए इसका अर्थ नहीं बता सकता। आपके मौसम के आँकड़े यह बताते हैं।",
    "kn": "ಈ ಸಂಕೇತ ನಮ್ಮ ಜಾನಪದ ಸಂಗ್ರಹದಲ್ಲಿ ಇಲ್ಲ, ಮತ್ತು ಈಗ ಯಾವುದೇ ವೆಬ್ ಮೂಲ ತಲುಪಲಾಗಲಿಲ್ಲ, ಹಾಗಾಗಿ ಅದರ ಅರ್ಥ ಹೇಳಲಾರೆ. ನಿಮ್ಮ ಹವಾಮಾನ ಮಾಹಿತಿ ಹೇಳುವುದು ಇದು.",
    "mr": "हा संकेत आमच्या लोकसंग्रहात नाही, आणि आत्ता कोणत्याही वेब स्रोतापर्यंत पोहोचता आलं नाही, म्हणून त्याचा अर्थ सांगू शकत नाही. तुमची हवामान माहिती हे सांगते.",
}

LOCALISE_PROMPT = """Translate each value of the JSON object below from English into {language_name}.
Rules:
- Keep every number, percentage, unit (km/h, mm, °C) and date exactly as written, in the same digits.
- Keep place names, plant and animal names, and source or paper titles as they are.
- Never translate text inside quotation marks: it is a folk proverb in its original wording.
- Plain, simple words a farmer uses. Do not add or drop any information.
Return ONLY JSON with exactly the same keys.

{items}"""

_DIGITS = re.compile(r"\d+(?:[.,]\d+)?")


def localise(out: dict[str, Any], language: str) -> dict[str, Any]:
    """Card texts (science note, weather, period and conflict notes, the
    source-paper explanation, the meaning when our data has none in this
    language) and the footer, in the person's language. Gemini translates;
    a translation that drops or changes a number is not used. Proverbs are
    never translated. Offline, the English text stays."""
    if language == "en" or language not in interpretation.LANGUAGE_NAMES or not gemini.available():
        return out
    texts: dict[str, str] = {}
    slots: list[tuple[dict, str, str]] = []  # (object, field, text id)

    def add(obj: dict | None, field: str) -> None:
        if not obj:
            return
        value = str(obj.get(field) or "").strip()
        if not value:
            return
        tid = next((k for k, v in texts.items() if v == value), None)
        if tid is None:
            tid = f"t{len(texts)}"
            texts[tid] = value[:1200]
        slots.append((obj, field, tid))

    for card in out.get("signs") or []:
        add(card.get("science"), "note")
        add(card.get("weather"), "text")
        add(card.get("weather"), "numbers")
        add(card, "period_note")
        add(card, "conflict_note")
        add(card.get("source_paper"), "explanation")
        legend = card.get("legend")
        source = (folk_signs.SIGN_BY_CODE.get(card.get("code")) or {}).get("legend") or {}
        if legend and not source.get(f"meaning_{language}"):
            legend["_meaning_src"] = legend.get("meaning_en", "")
            add(legend, "_meaning_src")
    add(out.get("weather_now"), "text")
    add(out, "weather_comment")
    add(out, "footer")
    if not texts:
        return out
    try:
        data = gemini.json_call(
            LOCALISE_PROMPT.format(language_name=interpretation.LANGUAGE_NAMES[language],
                                   items=json.dumps(texts, ensure_ascii=False)),
            [{"role": "user", "parts": [{"text": "Translate now."}]}], temperature=0.0, timeout=25.0,
        )
    except Exception as exc:  # noqa: BLE001
        logger.info("card localisation failed: %s", exc.__class__.__name__)
        data = None
    done: dict[str, str] = {}
    for tid, src in texts.items():
        tr = str((data or {}).get(tid) or "").strip() if isinstance(data, dict) else ""
        if tr and sorted(_DIGITS.findall(src)) == sorted(_DIGITS.findall(tr)):
            done[tid] = tr[:1500]
    for obj, field, tid in slots:
        if tid in done:
            if field == "_meaning_src":
                obj["meaning_local"] = done[tid]
            else:
                obj[field] = done[tid]
    for card in out.get("signs") or []:
        if card.get("legend"):
            card["legend"].pop("_meaning_src", None)
    return out


def _base_for(found: dict, mtype: str | None, answers_pending: bool = False) -> dict[str, Any]:
    return {
        "related": [{"code": s["code"], "name": s["name"]} for s in found.get("chips", [])],
        "match_method": found["method"],
        "message_type": mtype,
        # True when this message answered the bot's own clarifying question
        # (e.g. "evening"): the saved observation is updated, not duplicated
        "answers_pending": answers_pending,
        "signs": [],
        "signs_repeat": False,
        "folk": [],
        "prevention": [],
        "chart": None,
        "sources": [],
        "weather_now": None,
        "bottom_line": "",
        "pending": None,
        "notice": "",
    }


def chat(db: Session, farmer, messages: list[dict], language: str, pending: dict | None = None) -> dict[str, Any]:
    clean = [
        {"role": "assistant" if m.get("role") == "assistant" else "user", "text": str(m.get("text") or "")[:MAX_CHARS]}
        for m in messages[-LAST_TURNS:]
        if str(m.get("text") or "").strip()
    ]
    if not clean or clean[-1]["role"] != "user":
        raise ValueError("Send a message first")
    last = clean[-1]["text"]
    pending = pending if pending and (pending.get("question") or "").strip() else None
    prev_question = pending["question"] if pending else ""

    found = folk_signs.find_signs(last, language, prev_question)
    mtype = TYPE_ALIASES.get(found.get("message_type"), found.get("message_type"))
    pair = folk_signs.PAIR_BY_KEY.get((pending or {}).get("pair") or "")
    lowered = last.lower()
    if pair and folk_signs._cue_hits(pair, lowered):
        mtype = "follow_up_answer"  # "it was hooting" answers our owl question
    if mtype is None:  # offline: simple rules instead of the classifier
        if SMALL_TALK.search(last):
            mtype = "small_talk"
        elif pending and not found["signs"] and len(last.split()) <= 4 and (
            ANSWER_WORDS.search(last) or folk_signs.DIRECTION.search(last.lower())
        ):
            mtype = "follow_up_answer"
        elif not found["signs"] and len(last.split()) <= 5 and VAGUE_WORDS.search(last):
            mtype = "vague_nature"
        else:
            mtype = "new_observation"
    if mtype == "follow_up_answer" and not pending:
        mtype = "off_topic"  # nothing was asked, so it cannot be an answer
    follow_up_turn = mtype == "follow_up_answer"  # stays True even when re-matched below

    answering = False
    pair_answer = None
    if mtype == "follow_up_answer" and pair:
        if folk_signs._cue_hits(pair, lowered):
            pair_answer = folk_signs.resolve_pairs(last, [], force_key=pair["key"])
            found = {"signs": pair_answer["signs"], "chips": pair_answer["chips"], "method": found["method"],
                     "message_type": mtype}
            mtype = "new_observation"  # the sign is shown for the first time
        elif not pending.get("sign_codes"):
            # the answer did not say which one: ask again, never pick
            return _chat_only(_base_for(found, mtype, True), NOT_WHICH.get(language, NOT_WHICH["en"]),
                              pending["question"], pending, found["method"])
    if mtype == "follow_up_answer":
        codes = [c for c in pending.get("sign_codes") or [] if c in folk_signs.SIGN_BY_CODE]
        if codes:
            found = {"signs": [folk_signs.SIGN_BY_CODE[c] for c in codes], "chips": [],
                     "method": found["method"], "message_type": mtype}
            answering = True
        elif pending.get("topic"):
            # e.g. pending wind question + "north-west": match the two together as a new observation
            found = folk_signs.find_signs(f"{pending['topic']} {last}", language)
            mtype = "new_observation"
    # sign pairs (owl sounds, fox vs jackal, snake, weaver nest): the farmer's own
    # words decide; when they do not, ask instead of picking one
    pairs = pair_answer or folk_signs.resolve_pairs(last, found["signs"]) if not answering else None
    pair_ask = None
    if pairs:
        chips = {c["code"]: c for c in list(pairs["chips"]) + list(found.get("chips", []))}
        found = {**found, "signs": pairs["signs"], "chips": list(chips.values())}
        pair_ask = pairs["ask"]
        if pair_answer and pair_ask and pair_ask["soft"]:
            pair_ask = None  # the farmer just told us which animal; do not ask again
    matched = found["signs"]
    base = _base_for(found, mtype, follow_up_turn)
    if not matched and folk_signs.excluded_match(last):
        # an entry on hold ("DO NOT USE" note): no reading from the collection and
        # no web research that could bring the same claim back
        return _chat_only(base, ON_HOLD.get(language, ON_HOLD["en"]), provider=found["method"])
    if pairs and pairs["missing"] and not matched:
        return _chat_only(base, NO_ENTRY.get(language, NO_ENTRY["en"]), provider=found["method"])
    if pair_ask and not pair_ask["soft"] and not matched:
        question = pair_ask["question"]
        return _chat_only(base, PAIR_INTRO.get(language, PAIR_INTRO["en"]), question,
                          {"question": question, "sign_codes": [], "topic": "", "pair": pair_ask["key"]},
                          found["method"])

    if not matched and mtype in ("small_talk", "off_topic", "follow_up_answer"):
        if mtype == "small_talk":
            reply = found.get("clarify") or REDIRECT.get(language, REDIRECT["en"])
        elif mtype == "off_topic":
            reply = NO_ENTRY.get(language, NO_ENTRY["en"])  # e.g. "palash fruit seeds": nothing recorded we may use
        else:
            reply = REDIRECT.get(language, REDIRECT["en"])
        return _chat_only(base, reply, provider=found["method"])

    snap = weather_now.snapshot(db, farmer)
    if not matched and mtype == "vague_nature":
        if WIND_WORDS.search(last):
            question = _wind_question(snap, language)
            topic = "wind"
        else:
            question = found.get("clarify") or VAGUE_QUESTION.get(language, VAGUE_QUESTION["en"])
            topic = last
        return _chat_only(base, VAGUE_INTRO.get(language, VAGUE_INTRO["en"]), question,
                          {"question": question, "sign_codes": [], "topic": topic}, found["method"])

    today = date.today()
    season = season_for(today)
    weather_text = weather_now.describe(snap)

    # ---------------------------------------------- Tier 1: folk collection --
    if matched or mtype == "crop_problem":
        crops = _crops(db, farmer)
        # the same sign recorded in several sources becomes ONE card
        groups = folk_signs.group_signs(matched, last)
        primaries = [g[0] for g in groups]
        lookups = research.science_for(db, primaries) if primaries else {}
        cards = []
        for primary, others in groups:
            card = folk_signs.sign_card(db, primary, farmer, season, snap, language, lookups.get(primary["code"]))
            card["group"] = folk_signs.group_block(others)
            cards.append(card)
        follow_ups = {s["code"]: s.get("follow_up", "") for s in primaries}
        required = "" if answering else (pair_ask["question"] if pair_ask else folk_signs.follow_up_for(primaries, last))
        pest_question = bool(PEST_WORDS.search(last))
        action = folk_signs.one_action(cards, snap, crops, pest_question)
        line = folk_signs.bottom_line(cards, snap)
        context = {
            "today": f"{today.day} {today.strftime('%B %Y')}",
            "season": season,
            "crops": ", ".join(crops),
            "forecast": weather_text,
            "matched": _matched_text(cards, follow_ups),
            "required_follow_up": required,
            "bottom_line": line,
            "action": action,
            "answering": (
                f"The farmer is answering your previous question ({prev_question}) with: \"{last}\". The answer must "
                "change your reply: answer for that case. If the matched saying does not distinguish it (e.g. "
                "morning vs evening), say plainly that the saying does not separate them. If the science note says "
                "something about that case (e.g. a red EVENING sky), say what it says. Do not ask that question again; keep the reply to 2-4 sentences."
            ) if answering else "",
        }
        provider = "gemini"
        try:
            data = _ask_gemini(clean, language, farmer, context)
        except ChatUnavailable as exc:
            provider = "offline"
            base["notice"] = (
                "Offline answer from our folk-sign collection (no Gemini key)."
                if str(exc) == "no key" else f"Offline answer from our folk-sign collection. {exc}"
            )
            if cards and answering:
                sci = (cards[0].get("science") or {}).get("note")
                data = {"kind": "sign", "reply": (
                    f"Thank you. The saying we have for {cards[0]['name'].split(':')[0]} does not make that "
                    "distinction." + (f" Why it might work: {sci}" if sci else "") + f" {line}"
                ).strip()}
            elif cards:
                data = _offline_answer(last, cards, required)
                data["reply"] = f"{data['reply']} {line}".strip()
            else:
                data = {"kind": "problem", "reply": "I can't reach the AI right now to advise on this crop problem. "
                        "Please try again in a minute, or see the Remedies page.", "actions": [], "follow_up": ""}
        kind = "problem" if not cards else str(data.get("kind") or "sign")
        if kind not in ("sign", "problem", "fact"):
            kind = "sign"
        if cards and kind == "problem":
            kind = "sign"  # a recorded sign always shows
        folk = []
        if kind == "problem":
            for item in data.get("folk") or []:
                if isinstance(item, dict) and str(item.get("name") or "").strip():
                    folk.append({
                        "name": str(item["name"]).strip()[:160],
                        "how": str(item.get("how") or "").strip()[:300],
                        "evidence": "studied" if item.get("evidence") == "studied" else "traditional",
                    })
        reply = str(data.get("reply") or "").strip()
        if provider == "gemini" and cards and language == "en":
            # a sign with real scientific support must never be called "no evidence"
            if all((c.get("science") or {}).get("support") in ("strong", "partial") for c in cards):
                reply = NO_EVIDENCE_CLAIM.sub("", reply).strip()
            # honesty notes must not depend on the model remembering them
            low = reply.lower()
            if any(c.get("legend") and not c["legend"].get("proverb_text") and c["legend"].get("record_type") != "observation"
                   for c in cards) and "not recorded" not in low:
                reply += " The original wording of this saying is not recorded yet."
            if any(c.get("group") for c in cards) and "several sources" not in low:
                reply += " This sign is recorded in several sources."
            if any(c.get("conflict_kind") == "unconfirmed" for c in cards) and not re.search(r"unconfirmed|not (yet |fully )?confirmed", low):
                reply += " Part of this saying's meaning is unconfirmed; please check with an elder in your village."
        if kind == "problem":
            actions = _str_list(data.get("actions"), 4)
        else:
            translated = str(data.get("action") or "").strip() if language != "en" else ""
            actions = [translated or action] if action else []
        model_follow_up = str(data.get("follow_up") or "").strip()[:300]
        if answering:
            follow_up = ""
        elif required:
            # the code decides the question; Gemini only translates it
            follow_up = model_follow_up if language != "en" and provider == "gemini" and model_follow_up else required
        else:
            follow_up = model_follow_up
        all_seasonal = bool(cards) and all(c["weather"]["verdict"] == "seasonal" for c in cards)
        driver = "" if all_seasonal or kind != "problem" else str(data.get("driver") or "").strip()
        return localise({
            **base,
            "tier": "folk",
            "label": "IN_FOLK_COLLECTION" if cards else "CROP_PROBLEM",
            "label_text": LABEL_TEXT["IN_FOLK_COLLECTION"] if cards else "Crop problem: folk practices",
            "kind": kind,
            "reply": reply,
            "topic": str(data.get("topic") or "").strip()[:80],
            "signs": cards,
            # a reply to our own question: the app shows the sign compactly, not the full card again
            "signs_repeat": answering,
            "related": [c for c in base["related"] if c["code"] not in {x["code"] for x in cards}],
            "actions": actions,
            "follow_up": follow_up,
            # only a code-built clarifying question is "pending"; it is tied to these signs
            "pending": {"question": follow_up, "sign_codes": [c["code"] for c in cards], "topic": "",
                        "pair": pair_ask["key"] if pair_ask else ""}
            if required and follow_up else None,
            "bottom_line": line,
            "weather_now": {**(snap or {}), "text": weather_text} if snap else {"text": weather_text},
            "folk": folk[:3],
            "prevention": _str_list(data.get("prevention"), 4) if kind == "problem" else [],
            "chart": monthly_risk(farmer, driver) if driver else None,
            "provider": provider,
            "footer": "Folk reading from our collection; science from reviewed notes or web sources (marked); "
            "weather from Open-Meteo for the "
            + " and ".join(dict.fromkeys(c["weather"].get("window") or weather_now.WINDOW for c in cards
                                         if c["weather"]["verdict"] != "seasonal") or [weather_now.WINDOW])
            + (" (written with Gemini)." if provider == "gemini" else "."),
        }, language)

    # -------------------------------------------- Tier 2 / 3: not in catalogue --
    base["weather_now"] = {**(snap or {}), "text": weather_text} if snap else {"text": weather_text}
    try:
        res = research.research(db, last, language, weather_text)
    except research.ResearchFailed as exc:
        logger.info("research failed: %s", exc)
        return localise({
            **base,
            "tier": "weather",
            "label": "SOURCES_UNREACHABLE",
            "label_text": LABEL_TEXT["SOURCES_UNREACHABLE"],
            "kind": "unknown",
            "reply": UNREACHABLE.get(language, UNREACHABLE["en"]),
            "topic": "",
            "weather_comment": _weather_comment(snap),
            "actions": _weather_actions(snap) if snap else [],
            "follow_up": "",
            "provider": "weather_data",
            "footer": (
                "Answer from your weather data only (Open-Meteo, next 72 hours"
                + (", last saved reading" if snap and snap.get("stale") else "")
                + "); web sources could not be reached."
                if snap else "Live weather and web sources could not be reached, so I have nothing to compare yet."
            ),
        }, language)
    answer = _web_answer(res, snap, language)
    return localise({
        **base,
        "tier": "web",
        "label": res["label"],
        "label_text": LABEL_TEXT[res["label"]],
        "kind": "web",
        "reply": answer["reply"],
        "topic": "",
        "weather_comment": answer["weather_comment"],
        "actions": answer["actions"][:1],
        "follow_up": answer["follow_up"],
        "sources": res.get("sources", []),
        "provider": res.get("provider", ""),
        "cached": res.get("cached", False),
        "footer": {
            "gemini_google_search": "Answer from web sources found by Google Search via Gemini, plus your weather data "
            "(Open-Meteo, next 72 hours). Not verified by our local data.",
            "duckduckgo_gemini": "Answer from web pages found by DuckDuckGo search and summarised by Gemini, plus your "
            "weather data (Open-Meteo, next 72 hours). Not verified by our local data.",
        }.get(res.get("provider", ""), "Answer from web search excerpts (DuckDuckGo) plus your weather data "
              "(Open-Meteo, next 72 hours). Not verified by our local data."),
    }, language)
