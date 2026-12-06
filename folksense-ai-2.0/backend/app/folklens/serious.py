"""Safety rules for the Home remedies tab (the minimum that stays).

- Serious conditions (backend/data/serious_conditions.json): a typed or chosen
  problem, or a record's "Recorded for" text, that names one gets no plant
  cards, only the "see a doctor now" box.
- Blocked plants (backend/data/health/health_safety_overrides.json): plants
  listed under risk_high or emergency_only_uses are never shown.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from pathlib import Path
from typing import Any

from ..services import health_plants, plant_names

logger = logging.getLogger("folksense.remedies.serious")

SERIOUS_FILE = health_plants.DATA_DIR.parent / "serious_conditions.json"
OVERRIDES_FILE = health_plants.DATA_DIR / health_plants.OVERRIDES_FILE
DEFAULT_MESSAGE = (
    "This needs a doctor now. Please go to your nearest health centre or hospital immediately. "
    "In an emergency call 108."
)

_lock = threading.Lock()
_cache: dict[str, Any] = {"sig": None}


def _read(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError) as exc:
        logger.warning("%s could not be read (%s)", path.name, exc.__class__.__name__)
        return {}


def _norm(text: str) -> str:
    t = str(text or "").lower().replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", t).strip()


def _data() -> dict[str, Any]:
    sig = tuple(p.stat().st_mtime_ns if p.exists() else 0 for p in (SERIOUS_FILE, OVERRIDES_FILE))
    with _lock:
        if _cache["sig"] == sig:
            return _cache
        raw = _read(SERIOUS_FILE)
        conditions = []
        for key, c in (raw.get("conditions") or {}).items():
            if isinstance(c, dict):
                terms = {_norm(t) for lg in ("en", "hi", "kn") for t in c.get(lg) or [] if str(t).strip()}
                conditions.append({"key": key, "label": str(c.get("label") or key),
                                   "extra": str(c.get("extra") or ""),
                                   "terms": sorted(terms, key=len, reverse=True)})
        ov = _read(OVERRIDES_FILE)
        blocked = set((ov.get("risk_high") or {}).keys()) | set((ov.get("emergency_only_uses") or {}).keys())
        _cache.update(sig=sig, conditions=conditions, blocked=blocked,
                      message=str(raw.get("message") or DEFAULT_MESSAGE),
                      extra_lines=dict(raw.get("extra_lines") or {}))
        return _cache


def _has(text: str, term: str) -> bool:
    if re.search(r"[^\x00-\x7f]", term):
        return term in text
    return re.search(rf"(?<![a-z0-9]){re.escape(term)}(?:s|es)?(?![a-z0-9])", text) is not None


def match(text: str) -> dict[str, Any] | None:
    """The serious condition named in text, or None."""
    low = _norm(text)
    if not low:
        return None
    for cond in _data()["conditions"]:
        for t in cond["terms"]:
            if t == "aids" and plant_names._AIDS_NOT.search(low):
                continue  # "hearing aids", "first aid(s)"
            if _has(low, t):
                return cond
    old = plant_names.doctor_only_match(low)
    if old:
        return {"key": "doctor_only", "label": old, "extra": "", "terms": [old]}
    return None


def section(problem_key: str, label: str, cond: dict[str, Any]) -> dict[str, Any]:
    """The doctor-only screen: no plant content at all."""
    d = _data()
    extra = d["extra_lines"].get(cond.get("extra") or "")
    return {
        "problem": problem_key,
        "label": label,
        "kind": "serious",
        "condition": cond.get("label"),
        "message": d["message"],
        "extra_lines": [extra] if extra else [],
        "records": [],
        "hidden_count": 0,
        "doctor_box": None,
    }


def blocked_plant(stored_name: str) -> bool:
    """True when the record names a plant marked risk_high or
    emergency_only_uses in the health safety overrides."""
    blocked = _data()["blocked"]
    if not blocked:
        return False
    for local, bot, _raw in plant_names._components(stored_name or ""):
        entry = plant_names.lookup(*(n for n in [bot, *local] if n))
        if entry and entry.get("id") in blocked:
            return True
    return False
