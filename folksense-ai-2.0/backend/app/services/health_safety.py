"""Medicine, allergy and home-remedy data for the health assistant.

The assistant never suggests medicines; the person's own medicines are used
only for interaction checks. otc_info.json is no longer read.

Data: backend/data/health/health_interactions.json, home_remedies.json and
health_aid_mode.json (brand-name aliases, extra class rules, kitchen-level
plants, no-aid red flags, home rehydration). All are
team-written starter lists marked "reviewed": false; that flag is logged at
load (and printed by app.scripts.load_health_plants), never shown to farmers.
Files are re-read when they change. All decisions here are code, not model.
"""

from __future__ import annotations

import difflib
import json
import logging
import re
import threading
from pathlib import Path
from typing import Any

from . import health_plants, interpretation

logger = logging.getLogger("folksense.health_safety")

INTERACTIONS_FILE = "health_interactions.json"
REMEDIES_FILE = "home_remedies.json"
AID_FILE = "health_aid_mode.json"

# Hindi / Kannada spellings folded to the Latin names used in the data files
# (spelling only; no medical facts).
NATIVE_SPELLINGS: dict[str, str] = {
    # medicines
    "मेटफॉर्मिन": "metformin", "मेटफार्मिन": "metformin", "ಮೆಟ್‌ಫಾರ್ಮಿನ್": "metformin", "ಮೆಟ್ಫಾರ್ಮಿನ್": "metformin",
    "इंसुलिन": "insulin", "इन्सुलिन": "insulin", "ಇನ್ಸುಲಿನ್": "insulin",
    "वारफारिन": "warfarin", "वारफेरिन": "warfarin", "ವಾರ್ಫರಿನ್": "warfarin",
    "एस्पिरिन": "aspirin", "ಆಸ್ಪಿರಿನ್": "aspirin",
    "क्लोपिडोग्रेल": "clopidogrel", "ಕ್ಲೋಪಿಡೋಗ್ರೆಲ್": "clopidogrel",
    "एम्लोडिपिन": "amlodipine", "एम्लोडिपीन": "amlodipine", "ಆಮ್ಲೋಡಿಪಿನ್": "amlodipine",
    "टेल्मिसर्टन": "telmisartan", "ಟೆಲ್ಮಿಸಾರ್ಟನ್": "telmisartan",
    "लोसार्टन": "losartan", "ಲೋಸಾರ್ಟನ್": "losartan",
    "एटेनोलोल": "atenolol", "ಅಟೆನೊಲೊಲ್": "atenolol",
    "थायरोक्सिन": "thyroxine", "थायरॉक्सिन": "thyroxine", "ಥೈರಾಕ್ಸಿನ್": "thyroxine",
    "पैरासिटामोल": "paracetamol", "पेरासिटामोल": "paracetamol", "ಪ್ಯಾರಾಸಿಟಮಾಲ್": "paracetamol",
    "क्रोसिन": "crocin", "ಕ್ರೋಸಿನ್": "crocin", "डोलो": "dolo", "ಡೋಲೋ": "dolo",
    "आइबुप्रोफेन": "ibuprofen", "ಐಬುಪ್ರೊಫೆನ್": "ibuprofen", "डाइक्लोफेनाक": "diclofenac", "ಡೈಕ್ಲೋಫೆನಾಕ್": "diclofenac",
    "फ़्यूरोसेमाइड": "furosemide", "फ्यूरोसेमाइड": "furosemide", "लासिक्स": "furosemide",
    "प्रेडनिसोलोन": "prednisolone", "ಪ್ರೆಡ್ನಿಸೋಲೋನ್": "prednisolone",
    "डिगॉक्सिन": "digoxin", "ಡಿಗಾಕ್ಸಿನ್": "digoxin",
    "रिफैम्पिसिन": "rifampicin", "ರಿಫಾಂಪಿಸಿನ್": "rifampicin",
    "फेनिटोइन": "phenytoin", "ಫೆನಿಟೋಯಿನ್": "phenytoin",
    # foods and plants named as allergies
    "धनिया": "coriander", "ಕೊತ್ತಂಬರಿ": "coriander", "लहसुन": "garlic", "ಬೆಳ್ಳುಳ್ಳಿ": "garlic",
    "प्याज": "onion", "प्याज़": "onion", "ಈರುಳ್ಳಿ": "onion", "अदरक": "ginger", "ಶುಂಠಿ": "ginger",
    "हल्दी": "turmeric", "ಅರಿಶಿನ": "turmeric", "इलायची": "cardamom", "ಏಲಕ್ಕಿ": "cardamom",
    "दालचीनी": "cinnamon", "ಚಕ್ಕೆ": "cinnamon", "तुलसी": "tulsi", "ತುಳಸಿ": "tulsi",
    "पुदीना": "mint", "ಪುದೀನ": "mint", "मूंगफली": "peanut", "ಕಡಲೆಕಾಯಿ": "peanut",
    "अनानास": "pineapple", "ಅನಾನಸ್": "pineapple", "अखरोट": "walnut", "जीरा": "cumin", "ಜೀರಿಗೆ": "cumin",
    "सौंफ": "fennel", "ಸೋಂಪು": "fennel", "गाजर": "carrot", "ಕ್ಯಾರೆಟ್": "carrot", "केला": "banana",
    "ಬಾಳೆಹಣ್ಣು": "banana", "अंजीर": "fig", "ಅಂಜೂರ": "fig", "सोया": "soy", "ಸೋಯಾ": "soy",
}

# use words that count for the default rule (diabetes / blood pressure / cholesterol uses)
DEFAULT_RULE_USES = ("diabetes", "diabetic", "blood sugar", "blood pressure", "hypertension", "cholesterol")
DEFAULT_RULE_CLASSES = ("diabetes", "blood_pressure", "diuretic")

_lock = threading.Lock()
_sig: tuple = ()
_data: dict[str, Any] = {"interactions": {}, "remedies": {}, "aid": {}}


def _load() -> dict[str, Any]:
    global _sig, _data
    paths = [health_plants.DATA_DIR / INTERACTIONS_FILE, health_plants.DATA_DIR / REMEDIES_FILE,
             health_plants.DATA_DIR / AID_FILE]
    sig = tuple((p.name, p.stat().st_mtime_ns) if p.exists() else (p.name, 0) for p in paths)
    with _lock:
        if sig == _sig:
            return _data
        out: dict[str, Any] = {"interactions": {}, "remedies": {}, "aid": {}}
        for key, path in (("interactions", paths[0]), ("remedies", paths[1]), ("aid", paths[2])):
            if not path.exists():
                logger.warning("health data: %s is missing", path.name)
                continue
            try:
                out[key] = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                logger.warning("health data: %s could not be read (%s)", path.name, exc.__class__.__name__)
                continue
            if out[key].get("reviewed") is not True:
                logger.warning("health data: %s is marked reviewed=false: it needs a pharmacist's review", path.name)
        _data, _sig = out, sig
        return _data


def status() -> dict[str, Any]:
    """For the loader script / admin: which files are loaded and reviewed."""
    d = _load()
    return {
        INTERACTIONS_FILE: {"loaded": bool(d["interactions"]), "reviewed": d["interactions"].get("reviewed") is True},
        REMEDIES_FILE: {"loaded": bool(d["remedies"].get("remedies")), "reviewed": d["remedies"].get("reviewed") is True,
                        "translations_reviewed": d["remedies"].get("translations_reviewed") is True,
                        "remedies": [r.get("id") for r in d["remedies"].get("remedies") or []],
                        "home_care": [r.get("id") for r in d["remedies"].get("home_care") or []]},
        AID_FILE: {"loaded": bool(d["aid"]), "reviewed": d["aid"].get("reviewed") is True,
                   "aliases": len(d["aid"].get("medicine_aliases") or {})},
    }


def fold(text: str) -> str:
    low = (text or "").lower()
    for native, latin in NATIVE_SPELLINGS.items():
        if native in low:
            low = low.replace(native, f" {latin} ")
    return low


def _hit(term: str, text: str) -> bool:
    t = term.lower()
    if t.isascii():
        return re.search(rf"(?<![a-z]){re.escape(t)}(?:s|es)?(?![a-z])", text) is not None
    return interpretation._pattern_hit(t, text)


# ---------------------------------------------------------------- medicines --


def _norm(text: str) -> str:
    """Lower-case, punctuation to spaces, single spaces ("Pan-D." -> "pan d")."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", fold(text))).strip()


def _lexicon() -> dict[str, tuple[str, str]]:
    """Every known medicine word -> (class, generic name). Class words from
    health_interactions.json, brand aliases and their generic names from
    health_aid_mode.json."""
    d = _load()
    lex: dict[str, tuple[str, str]] = {}
    for cls, words in (d["interactions"].get("medicine_classes") or {}).items():
        for w in words:
            lex.setdefault(_norm(w), (cls, w.lower()))
    for alias, info in (d["aid"].get("medicine_aliases") or {}).items():
        if not isinstance(info, dict) or not info.get("class"):
            continue
        generic = str(info.get("generic") or "").lower()
        lex[_norm(alias)] = (info["class"], generic)
        for g in re.split(r"\s*\+\s*", generic):
            if g.strip():
                lex.setdefault(_norm(g), (info["class"], g.strip()))
    return lex


def recognise_medicines(names: list[str]) -> tuple[list[str], list[str], list[dict[str, str]]]:
    """(classes found, names we could not place, recognised items).
    Each recognised item: {"name": as typed, "generic", "class"}. Brand names,
    generic names and close misspellings (fuzzy, cutoff 0.85) all count."""
    lex = _lexicon()
    words_by_len = sorted(lex, key=len, reverse=True)
    found: list[str] = []
    unknown: list[str] = []
    recognised: list[dict[str, str]] = []
    for raw in names:
        text = _norm(raw)
        if not text:
            continue
        hits: list[str] = []
        for w in words_by_len:
            if re.search(rf"(?<![a-z0-9]){re.escape(w)}(?:s|es)?(?![a-z0-9])", text) and not any(w in h for h in hits):
                hits.append(w)
        if not hits:
            # whole name first (catches "pand", "pan-d 40"), then each long word
            candidates = [text.replace(" ", "")] + re.findall(r"[a-z]{5,}", text)
            squashed = {w.replace(" ", ""): w for w in lex}
            for c in candidates:
                close = difflib.get_close_matches(c, list(squashed), n=1, cutoff=0.85)
                if close:
                    hits.append(squashed[close[0]])
                    break
        if not hits:
            unknown.append(raw.strip()[:60])
            continue
        for w in hits:
            cls, generic = lex[w]
            found.append(cls)
            recognised.append({"name": raw.strip()[:60], "generic": generic, "class": cls})
    return list(dict.fromkeys(found)), unknown, recognised


def classify_medicines(names: list[str]) -> tuple[list[str], list[str]]:
    """(medicine classes found, names we could not place)."""
    classes, unknown, _ = recognise_medicines(names)
    return classes, unknown


def hard_stop(classes: list[str]) -> list[str]:
    stops = set(_load()["interactions"].get("hard_stop_classes") or [])
    return [c for c in classes if c in stops]


def _plant_keys(rec: dict) -> set[str]:
    keys = {rec["id"].lower(), rec["id"].lower().replace("_", " ")}
    keys |= {n.lower() for n in rec["all_names"]}
    if rec["botanical"]:
        keys.add(rec["botanical"].lower())
    return keys


def herb_conflicts(rec: dict, classes: list[str]) -> list[str]:
    """Medicine classes this plant should not be suggested with."""
    if not classes:
        return []
    table: dict[str, list[str]] = _load()["interactions"].get("herb_vs_class") or {}
    keys = _plant_keys(rec)
    bad: list[str] = []
    for herb, herb_classes in table.items():
        h = herb.lower()
        if h in keys or h.replace("_", " ") in keys:
            bad += [c for c in herb_classes if c in classes]
    for cls, rule in (_load()["aid"].get("extra_class_rules") or {}).items():
        if cls in classes and isinstance(rule, dict):
            if any(h.lower() in keys or h.lower().replace("_", " ") in keys for h in rule.get("herb_exclusions") or []):
                bad.append(cls)
    uses = " ".join(rec["uses"]).lower()
    if any(u in uses for u in DEFAULT_RULE_USES):
        bad += [c for c in DEFAULT_RULE_CLASSES if c in classes]
    return list(dict.fromkeys(bad))


# ---------------------------------------------------------------- allergies --


def allergy_match(rec: dict, allergy_text: str) -> str:
    """The allergy word that rules this plant out, or ""."""
    text = fold(allergy_text)
    if not text.strip():
        return ""
    groups: dict[str, dict] = _load()["interactions"].get("allergy_groups") or {}
    keys = _plant_keys(rec)
    for group in groups.values():
        kws = [k for k in group.get("keywords") or [] if _hit(k, text)]
        if kws and any(p.lower() in keys or p.lower().replace("_", " ") in keys for p in group.get("plants") or []):
            return kws[0]
    # the person names the plant itself
    for k in keys:
        if len(k) >= 3 and _hit(k, text):
            return k
    return ""


# ------------------------------------------------------------ home remedies --


def home_remedies() -> list[dict[str, Any]]:
    """Household preparations from home_remedies.json, as written."""
    return [r for r in _load()["remedies"].get("remedies") or []
            if isinstance(r, dict) and r.get("id") and r.get("plant_id") and r.get("how_en")]


def home_care_items() -> list[dict[str, Any]]:
    return [r for r in _load()["remedies"].get("home_care") or [] if isinstance(r, dict) and r.get("how_en")]


def remedy_for_plant(rec: dict) -> dict[str, Any] | None:
    keys = _plant_keys(rec)
    for r in home_remedies():
        pid = str(r["plant_id"]).lower()
        if pid in keys or pid.replace("_", " ") in keys:
            return r
    return None


def unmatched_plant_keys(catalogue_keys: set[str]) -> list[str]:
    """Plant keys used in herb_vs_class / allergy_groups that match no catalogue plant (loader check)."""
    inter = _load()["interactions"]
    used = list(inter.get("herb_vs_class") or {})
    aid = _load()["aid"]
    used += list(aid.get("kitchen_level_plants") or [])
    for rule in (aid.get("extra_class_rules") or {}).values():
        used += (rule or {}).get("herb_exclusions") or []
    for group in (inter.get("allergy_groups") or {}).values():
        used += group.get("plants") or []
    return sorted({k for k in used if k.lower() not in catalogue_keys and k.lower().replace("_", " ") not in catalogue_keys})


# ----------------------------------------------------------- no-aid mode --


def is_kitchen_plant(rec: dict) -> bool:
    keys = _plant_keys(rec)
    return any(k.lower() in keys or k.lower().replace("_", " ") in keys
               for k in _load()["aid"].get("kitchen_level_plants") or [])


def aid_red_flags() -> dict[str, Any]:
    return _load()["aid"].get("no_aid_red_flags") or {}


def home_rehydration() -> dict[str, Any]:
    r = _load()["aid"].get("home_rehydration") or {}
    return r if r.get("text") else {}
