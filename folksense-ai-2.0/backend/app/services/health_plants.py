"""Medicinal plant catalogue for the human-health assistant.

Every backend/data/health/plants_*.json is read and upserted by id into the
health_plants table; backend/data/health/health_safety_overrides.json is then
merged on top (risk, pregnancy_caution, caution_note, emergency_only_uses,
endangered_wild). Dropping in a new plants_N.json is enough: the files are
re-read whenever their names or modification times change.

Plant file entry (fields other than id are optional):
    {"id", "names", "botanical", "parts", "uses", "cited", "name_clash_with"}
    names: {"en": "...", "hi": "...", "kn": "...", ...} or a list of names.
           A list follows the source table: Hindi name(s) first, English name
           last (["Tulsi", "Holy Basil"]); a single name is kept as the plant's
           common name without a language.
Overrides file: a list of entries, {"overrides": [...]}, {id: {...}}, or the
grouped form {"risk_high": {id: reason}, "pregnancy_caution": [ids],
"caution_note": {id: note}, "emergency_only_uses": {id: [uses]},
"endangered_wild": [ids]}.

Nothing here stores user messages or health details.
"""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from ..models import HealthPlant

logger = logging.getLogger("folksense.health_plants")

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "health"
PLANT_GLOB = "plants_*.json"
OVERRIDES_FILE = "health_safety_overrides.json"
NO_SOURCE = "plant table (source to be added)"
HIGH_RISK = {"high", "risk_high", "very high", "very_high", "toxic", "poisonous"}
ENGLISH_KEYS = ("en", "english", "en_name", "common")

_lock = threading.Lock()
_signature: tuple = ()
_cache: list[dict[str, Any]] = []
LAST_REPORT: dict[str, Any] = {}


# ------------------------------------------------------------------ normalise --


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [v.strip() for v in value.split(";") if v.strip()] if ";" in value else ([value.strip()] if value.strip() else [])
    if isinstance(value, dict):
        out: list[str] = []
        for v in value.values():
            out += _as_list(v)
        return out
    if isinstance(value, (list, tuple)):
        out = []
        for v in value:
            out += _as_list(v)
        return out
    return [str(value)]


def _names(value: Any) -> dict[str, Any]:
    """{"en": str, "local": {lang: [names]}} from a dict, list or string."""
    if isinstance(value, dict):
        english = ""
        local: dict[str, list[str]] = {}
        for key, v in value.items():
            vals = _as_list(v)
            if not vals:
                continue
            if str(key).lower() in ENGLISH_KEYS and not english:
                english = vals[0]
                if len(vals) > 1:
                    local.setdefault("en", []).extend(vals[1:])
            else:
                local.setdefault(str(key), []).extend(vals)
        return {"en": english, "local": local}
    vals = _as_list(value)
    if len(vals) >= 2:
        return {"en": vals[-1], "local": {"hi": vals[:-1]}}
    return {"en": "", "local": {"common": vals} if vals else {}}


def parse_names(value: Any) -> dict[str, Any]:
    return _names(value)


def _uses(value: Any) -> list[str]:
    """Uses as English strings; a {lang: [...]} dict keeps its English list."""
    if isinstance(value, dict):
        for key in ENGLISH_KEYS:
            if key in value:
                return _as_list(value[key])
    return _as_list(value)


def _is_high(risk: Any, row: dict) -> bool:
    return str(risk or "").strip().lower() in HIGH_RISK or bool(row.get("risk_high"))


# --------------------------------------------------------------------- files --


def _files() -> list[Path]:
    if not DATA_DIR.exists():
        return []
    return sorted(DATA_DIR.glob(PLANT_GLOB))


def _file_signature() -> tuple:
    paths = _files() + ([DATA_DIR / OVERRIDES_FILE] if (DATA_DIR / OVERRIDES_FILE).exists() else [])
    return tuple((p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in paths)


def _read_json(path: Path, warnings: list[str]) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        warnings.append(f"{path.name}: could not read ({exc.__class__.__name__})")
        return None


def _overrides(warnings: list[str]) -> dict[str, dict]:
    path = DATA_DIR / OVERRIDES_FILE
    if not path.exists():
        return {}
    data = _read_json(path, warnings)
    rows: list = []
    grouped_keys = ("risk_high", "pregnancy_caution", "caution_note", "emergency_only_uses", "endangered_wild")
    if isinstance(data, dict) and any(k in data for k in grouped_keys) and not isinstance(data.get("overrides"), list):
        merged: dict[str, dict] = {}
        for pid, reason in (data.get("risk_high") or {}).items():
            merged.setdefault(pid, {"id": pid}).update(risk="high", risk_reason=str(reason or ""))
        for pid in data.get("pregnancy_caution") or []:
            merged.setdefault(pid, {"id": pid})["pregnancy_caution"] = True
        for pid, note in (data.get("caution_note") or {}).items():
            merged.setdefault(pid, {"id": pid})["caution_note"] = str(note or "")
        for pid, uses in (data.get("emergency_only_uses") or {}).items():
            merged.setdefault(pid, {"id": pid})["emergency_only_uses"] = list(uses or [])
        for pid in data.get("endangered_wild") or []:
            merged.setdefault(pid, {"id": pid})["endangered_wild"] = True
        if data.get("reviewed") is not True:
            warnings.append(f"{OVERRIDES_FILE} is marked reviewed=false: it needs a qualified reviewer")
        return merged
    if isinstance(data, dict) and isinstance(data.get("overrides"), list):
        rows = data["overrides"]
    elif isinstance(data, list):
        rows = data
    elif isinstance(data, dict):
        rows = [{"id": k, **v} for k, v in data.items() if isinstance(v, dict)]
    return {str(r["id"]): r for r in rows if isinstance(r, dict) and r.get("id")}


def load_into_db(db: Session) -> dict[str, Any]:
    """Upsert every plants_*.json entry, merge the safety overrides, commit."""
    warnings: list[str] = []
    entries: dict[str, dict] = {}
    for path in _files():
        data = _read_json(path, warnings)
        rows = data.get("plants") if isinstance(data, dict) else data
        if not isinstance(rows, list):
            warnings.append(f"{path.name}: expected a list of plants")
            continue
        for row in rows:
            if not isinstance(row, dict) or not str(row.get("id") or "").strip():
                warnings.append(f"{path.name}: an entry without an id was skipped")
                continue
            pid = str(row["id"]).strip()
            if pid in entries:
                warnings.append(f"{path.name} {pid}: replaces the entry from {entries[pid]['source_file']}")
            entries[pid] = {**row, "id": pid, "source_file": path.name}

    overrides = _overrides(warnings)
    for oid in overrides:
        if oid not in entries:
            warnings.append(f"{OVERRIDES_FILE}: '{oid}' has no matching plant")

    for pid, row in entries.items():
        ov = overrides.get(pid, {})
        merged = {**row, **{k: v for k, v in ov.items() if k != "id"}}
        record = db.get(HealthPlant, pid) or HealthPlant(id=pid)
        record.names = _names(merged.get("names"))
        record.botanical = str(merged.get("botanical") or "").strip()
        record.parts = _as_list(merged.get("parts"))
        record.uses = _uses(merged.get("uses"))
        record.cited = str(merged.get("cited") or "").strip()
        record.name_clash_with = _as_list(merged.get("name_clash_with"))
        record.risk = "high" if _is_high(merged.get("risk"), merged) else str(merged.get("risk") or "").strip().lower()
        record.pregnancy_caution = bool(merged.get("pregnancy_caution"))
        record.caution_note = str(merged.get("caution_note") or "").strip()
        record.emergency_only_uses = _as_list(merged.get("emergency_only_uses"))
        record.endangered_wild = bool(merged.get("endangered_wild"))
        record.source_file = row["source_file"]
        db.add(record)
    db.commit()
    for w in warnings:
        logger.warning("health plants: %s", w)
    report = {"files": [p.name for p in _files()], "plants": len(entries), "overrides": len(overrides), "warnings": warnings}
    LAST_REPORT.clear()
    LAST_REPORT.update(report)
    return report


def ensure_loaded(db: Session) -> list[dict[str, Any]]:
    """The catalogue, re-loading from the files when they changed."""
    global _signature, _cache
    with _lock:
        sig = _file_signature()
        if sig != _signature or not _cache:
            if sig:
                try:
                    load_into_db(db)
                except Exception as exc:  # noqa: BLE001 - keep serving the last good catalogue
                    db.rollback()
                    logger.warning("health plants: load failed (%s)", exc.__class__.__name__)
            _cache = [to_record(p) for p in db.query(HealthPlant).all()]
            _signature = sig
        return list(_cache)


# ------------------------------------------------------------------ records --


def to_record(p: HealthPlant) -> dict[str, Any]:
    names = p.names or {}
    local = names.get("local") or {}
    emergency = {u.lower() for u in (p.emergency_only_uses or [])}
    return {
        "id": p.id,
        "english_name": names.get("en") or "",
        "local_names": local,
        "all_names": [n for n in [names.get("en") or ""] + [x for v in local.values() for x in v] if n],
        "botanical": p.botanical or "",
        "parts": list(p.parts or []),
        # emergency-only uses are never offered as a remedy
        "uses": [u for u in (p.uses or []) if u.lower() not in emergency],
        "source": p.cited or NO_SOURCE,
        "name_clash_with": list(p.name_clash_with or []),
        "risk_high": (p.risk or "") == "high",
        "risk": p.risk or "",
        "pregnancy_caution": bool(p.pregnancy_caution),
        "caution_note": p.caution_note or "",
        "endangered_wild": bool(p.endangered_wild),
    }


def display_name(rec: dict[str, Any], language: str = "en") -> str:
    local = rec["local_names"].get(language) or []
    if language != "en" and local:
        return local[0]
    return rec["english_name"] or (rec["all_names"][0] if rec["all_names"] else rec["botanical"] or rec["id"])
