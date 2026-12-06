"""Plant names and doctor-only conditions for the Remedies page (Home remedies
and the Health assistant).

Display rule for every plant card: common English name and Hindi name first,
then the botanical name in brackets, then local names as a footnote
("Also called: ..."). A local name is never the heading. When our data has no
common English or Hindi name, the heading is the botanical name with
"common name not recorded"; nothing is guessed.

One lookup is built across all plant data: backend/data/health/plants_*.json,
backend/data/health/common_names.json (also maps old synonyms such as
Hydrocotyle asiatica -> Centella asiatica) and the names recorded with the
Home remedies entries. Plants still missing a common name are written to
backend/data/health/unnamed_plants.txt for the team to fill in.

common_names.json "doctor_only_conditions_added" joins the serious-condition
stop list of both tabs: no plant cards at all, only "see a doctor".
"""

from __future__ import annotations

import json
import logging
import re
import threading
from pathlib import Path
from typing import Any, Iterable

from . import health_plants

logger = logging.getLogger("folksense.plant_names")

COMMON_FILE = "common_names.json"
UNNAMED_FILE = "unnamed_plants.txt"
NOT_RECORDED = "common name not recorded"

DOCTOR_ONLY_MESSAGE = (
    "This needs a doctor and proper medicines. Plants are not a treatment for it. "
    "Please go to the nearest health centre or hospital; an ASHA worker can help you get there."
)

# spelling variants and plain words for the listed conditions (team-added; no new conditions)
_TERM_VARIANTS: dict[str, list[str]] = {
    "gonorrhoea": ["gonorrhea"],
    "sexually transmitted infection": ["sexually transmitted infections", "sexually transmitted disease",
                                       "sexually transmitted diseases", "venereal"],
    "tuberculosis": ["tb"],
    "genital warts": ["genital wart"],
    "hiv": ["hiv/aids"],
}
_NATIVE_TERMS: dict[str, list[str]] = {
    "syphilis": ["सिफलिस", "उपदंश", "ಸಿಫಿಲಿಸ್"],
    "gonorrhoea": ["सूजाक", "गोनोरिया", "ಗೊನೊರಿಯಾ"],
    "hiv": ["एचआईवी", "ಎಚ್‌ಐವಿ", "ಎಚ್ಐವಿ"],
    "aids": ["एड्स", "ಏಡ್ಸ್"],
    "sexually transmitted infection": ["यौन रोग", "गुप्त रोग", "ಲೈಂಗಿಕ ರೋಗ", "ಗುಪ್ತ ರೋಗ"],
    "tuberculosis": ["टीबी", "तपेदिक", "क्षय रोग", "ಟಿಬಿ", "ಕ್ಷಯ"],
    "typhoid": ["टाइफाइड", "मियादी बुखार", "ಟೈಫಾಯ್ಡ್"],
    "dengue": ["डेंगू", "ಡೆಂಗ್ಯೂ", "ಡೆಂಗಿ"],
    "pneumonia": ["निमोनिया", "ನ್ಯುಮೋನಿಯಾ", "ನ್ಯೂಮೋನಿಯಾ"],
}
# "aids" also appears in "hearing aids", "first aid(s)"
_AIDS_NOT = re.compile(r"(hearing|first|visual|teaching|walking|learning|sleep|digestive)\s+aids", re.I)

_BINOMIAL = re.compile(r"\b([A-Z][a-z]+ [a-z][a-z-]+)\b")
# species epithets end like Latin ("nucifera", "squamosa"); "Coconut oil", "Rice gruel" do not
_LATIN_EPITHET = re.compile(r" [a-z-]+(a|us|um|is|ii|ae|i|es|ex|ix|ens|ans)$")
_NOISE = re.compile(r"\s*\b(as printed|as written)\b", re.I)
_COMBINE = re.compile(r"\s+\bwith\b\s+|\s+\band\b\s+", re.I)

_lock = threading.Lock()
_sig: tuple = ()
_state: dict[str, Any] = {"index": {}, "entries": [], "terms": []}


# --------------------------------------------------------------------- loading --


def _files() -> list[Path]:
    d = health_plants.DATA_DIR
    return sorted(d.glob(health_plants.PLANT_GLOB)) + [d / COMMON_FILE]


def _read(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        logger.warning("plant names: %s could not be read (%s)", path.name, exc.__class__.__name__)
        return None


def _as_list(v: Any) -> list[str]:
    if isinstance(v, str):
        return [x.strip() for x in re.split(r"[,;/]", v) if x.strip()]
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    return []


def _key(s: str) -> str:
    return re.sub(r"\s+", " ", _NOISE.sub("", str(s or ""))).strip().lower()


def _load() -> dict[str, Any]:
    global _sig, _state
    files = _files()
    sig = tuple((p.name, p.stat().st_mtime_ns if p.exists() else 0) for p in files)
    with _lock:
        if sig == _sig:
            return _state
        entries: list[dict[str, Any]] = []
        index: dict[str, dict[str, Any]] = {}

        def add_keys(entry: dict, keys: Iterable[str]) -> None:
            for k in keys:
                k = _key(k)
                if len(k) >= 3:
                    index.setdefault(k, entry)

        # health plant files: names {"en": .., "hi": .., other languages: local}
        for path in files[:-1]:
            data = _read(path)
            items = data.get("plants") if isinstance(data, dict) else data
            for item in items or []:
                if not isinstance(item, dict) or not item.get("id"):
                    continue
                parsed = health_plants.parse_names(item.get("names"))
                local = parsed["local"]
                entry = {
                    "id": str(item["id"]),
                    "english": parsed["en"],
                    "hindi": ", ".join(local.get("hi") or []),
                    # a single name with no language: shown as the common name
                    "common": ", ".join(local.get("common") or []),
                    "botanical": str(item.get("botanical") or "").strip(),
                    "local": [n for lg, v in local.items() if lg not in ("en", "hi", "common") for n in v],
                }
                entries.append(entry)
                add_keys(entry, [entry["id"], entry["id"].replace("_", " "), entry["botanical"], entry["english"],
                                 *(local.get("hi") or []), *(local.get("common") or []), *entry["local"]])

        # common_names.json: keyed by (old) botanical name or any known name
        common = _read(files[-1]) if files[-1].exists() else None
        terms: list[str] = []
        if isinstance(common, dict):
            for name, info in (common.get("names") or {}).items():
                if not isinstance(info, dict):
                    continue
                current = str(info.get("botanical_current") or "").strip()
                entry = index.get(_key(current)) or index.get(_key(name))
                if entry is None:
                    entry = {"id": "", "english": "", "hindi": "", "common": "", "local": [],
                             "botanical": current or (name if _BINOMIAL.fullmatch(name.strip()) else "")}
                    entries.append(entry)
                entry["english"] = entry["english"] or str(info.get("english") or "").strip()
                entry["hindi"] = entry["hindi"] or str(info.get("hindi") or "").strip()
                if current:
                    entry["botanical"] = current
                add_keys(entry, [name, current, entry["english"], *_as_list(entry["hindi"])])
            terms = [str(t).strip().lower() for t in common.get("doctor_only_conditions_added") or [] if str(t).strip()]
            if common.get("reviewed") is not True:
                logger.warning("plant names: %s is marked reviewed=false: verify with a local speaker or botanist", COMMON_FILE)
        _state = {"index": index, "entries": entries, "terms": terms}
        _sig = sig
        return _state


def lookup(*names: str) -> dict[str, Any] | None:
    index = _load()["index"]
    for n in names:
        hit = index.get(_key(n))
        if hit:
            return hit
    return None


# --------------------------------------------------------------------- display --


def describe(botanical: str = "", names: Iterable[str] = (), english: str = "", hindi: str = "") -> dict[str, Any]:
    """{"title", "botanical", "common_missing", "also_called"} for one plant."""
    names = [n for n in names if n]
    entry = lookup(botanical, *names) or {}
    eng = english or entry.get("english", "")
    hin = hindi or entry.get("hindi", "") or entry.get("common", "")
    bot = entry.get("botanical") or botanical
    shown = {_key(x) for x in [eng, bot, *_as_list(hin), *_as_list(eng)] if x}
    also: list[str] = []
    for n in [*names, *entry.get("local", [])]:
        n = _NOISE.sub("", n).strip(" ,;/")
        if n and _key(n) not in shown and _key(n) != _key(botanical) and _key(n) not in {_key(a) for a in also}:
            also.append(n[:1].upper() + n[1:])
    if eng or hin:
        title = " / ".join(x for x in (eng, hin) if x) + (f" ({bot})" if bot else "")
        missing = False
    else:
        title = bot
        missing = bool(bot)
    return {"title": title, "botanical": bot, "common_missing": missing, "also_called": also}


def describe_record(rec: dict) -> dict[str, Any]:
    """Health plant record (health_plants.to_record)."""
    local = rec.get("local_names") or {}
    others = [n for lg, vals in local.items() if lg not in ("en", "hi", "common") for n in vals]
    d = describe(rec.get("botanical") or "", others, english=rec.get("english_name") or "",
                 hindi=", ".join(local.get("hi") or []) or ", ".join(local.get("common") or []))
    if not d["title"]:  # no common name and no botanical name: last resort, flagged
        d.update(title=str(rec.get("id", "")).replace("_", " "), common_missing=True)
    return d


def _components(stored: str) -> list[tuple[list[str], str, str]]:
    """'Undri (Hydrocotyle asiatica) with pongiro (Erythrina indica)' ->
    [(local names, botanical, raw text), ...]."""
    out = []
    for comp in _COMBINE.split(stored.strip()):
        comp = comp.strip()
        if not comp:
            continue
        m = re.match(r"^(.*?)\s*\((.*)\)\s*$", comp)
        outside, inside = (m.group(1), _NOISE.sub("", m.group(2))) if m else (comp, "")
        outside = _NOISE.sub("", outside).strip()
        bot_in = _BINOMIAL.search(inside)
        if bot_in:
            rest = inside.replace(bot_in.group(1), "")
            local = _as_list(outside) + _as_list(rest)
            out.append((local, bot_in.group(1), comp))
        elif m and _BINOMIAL.fullmatch(outside) and _LATIN_EPITHET.search(outside):
            # "Annona squamosa (Sitaphal / custard apple)": botanical first, names in brackets
            out.append((_as_list(inside), outside, comp))
        else:
            out.append((_as_list(outside), "", comp))
    return out


def single_plant(stored: str) -> dict[str, Any] | None:
    """When an entry names exactly one botanical plant (possibly with a
    material, as in 'Cocos nucifera (tender coconut water) with sugar'), the
    display for that plant alone plus the other materials; else None."""
    comps = _components(stored)
    with_bot = [c for c in comps if c[1]]
    if len(with_bot) != 1:
        return None
    local, bot, raw = with_bot[0]
    d = describe(bot, local)
    d["gloss"] = gloss_names(raw)
    d["with"] = [c[2] for c in comps if not c[1]]
    return d


def gloss_names(stored: str) -> list[str]:
    """Common names the source wrote in brackets after a botanical name, as in
    'Cocos nucifera (coconut)' or 'Annona squamosa (Sitaphal / custard apple)'.
    Only for a single plant; names written before the brackets ('Undri
    (Hydrocotyle asiatica)') are local names and never returned here."""
    comps = _components(stored)
    if len(comps) != 1:
        return []
    m = re.match(r"^(.*?)\s*\((.*)\)\s*$", comps[0][2])
    if not m:
        return []
    outside = _NOISE.sub("", m.group(1)).strip()
    if not (_BINOMIAL.fullmatch(outside) and _LATIN_EPITHET.search(outside)):
        return []
    return [n for n in _as_list(_NOISE.sub("", m.group(2))) if not _BINOMIAL.fullmatch(n)]


def describe_stored(stored: str) -> dict[str, Any]:
    """Display for a Home remedies entry name (may combine two plants or be a
    material such as 'Coconut oil'). Materials keep their recorded words."""
    titles: list[str] = []
    bots: list[str] = []
    also: list[str] = []
    missing = False
    for local, bot, raw in _components(stored):
        if bot or lookup(*local):
            d = describe(bot, local)
            titles.append(d["title"] or raw)
            missing = missing or d["common_missing"]
            if d["botanical"]:
                bots.append(d["botanical"])
            also += [a for a in d["also_called"] if a not in also]
        else:
            titles.append(raw)  # not a named plant (e.g. "Coconut oil", "Rice gruel (pez)")
    return {"title": " with ".join(titles) or stored, "subtitle": None, "botanical": ", ".join(bots),
            "common_missing": missing, "also_called": also}


# --------------------------------------------------------------- doctor only --


def doctor_only_terms() -> list[str]:
    return list(_load()["terms"])


def doctor_only_match(text: str) -> str:
    """The doctor-only condition named in text, or ""."""
    low = str(text or "").lower()
    if not low.strip():
        return ""
    for term in doctor_only_terms():
        for w in [term, *_TERM_VARIANTS.get(term, [])]:
            for m in re.finditer(rf"(?<![a-z]){re.escape(w)}(?![a-z])", low):
                if w == "aids" and _AIDS_NOT.search(low[max(0, m.start() - 20):m.end()]):
                    continue
                return term
        for w in _NATIVE_TERMS.get(term, []):
            if w in low:
                return term
    return ""


def remedy_doctor_only(rem: dict) -> str:
    return doctor_only_match(" ".join(str(rem.get(k) or "") for k in ("name", "plant_or_material", "use_category")))


# ------------------------------------------------------------ unnamed report --


def write_unnamed_report(remedies: Iterable[dict] = ()) -> list[tuple[str, str, str]]:
    """Write every plant with no common English or Hindi name in our data to
    backend/data/health/unnamed_plants.txt (id, local name, botanical name)."""
    rows: list[tuple[str, str, str]] = []
    seen: set[tuple[str, str]] = set()
    st = _load()
    for e in st["entries"]:
        if e.get("id") and not (e["english"] or e["hindi"] or e.get("common")):
            key = (e["id"], e["botanical"])
            if key not in seen:
                seen.add(key)
                rows.append((e["id"], ", ".join(e["local"]), e["botanical"]))
    for rem in remedies:
        if remedy_doctor_only(rem):
            continue
        for local, bot, _raw in _components(str(rem.get("plant_or_material") or "")):
            if not bot:
                continue
            d = describe(bot, local)
            if d["common_missing"]:
                key = (str(rem.get("id") or rem.get("remedy_id") or ""), d["botanical"])
                if key not in seen:
                    seen.add(key)
                    rows.append((key[0], ", ".join(local), d["botanical"]))
    path = health_plants.DATA_DIR / UNNAMED_FILE
    lines = [
        "# Plants with no common English or Hindi name in our data. Generated; do not edit by hand.",
        f"# Add names to backend/data/health/{COMMON_FILE} (\"names\": {{\"<botanical>\": {{\"english\": ..., \"hindi\": ...}}}})",
        "# or to the plant's entry in plants_*.json. Columns: id<TAB>local name<TAB>botanical name",
    ] + ["\t".join(r) for r in sorted(rows, key=lambda r: (r[2].lower(), r[0]))]
    try:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as exc:
        logger.warning("plant names: could not write %s (%s)", UNNAMED_FILE, exc.__class__.__name__)
    return rows
