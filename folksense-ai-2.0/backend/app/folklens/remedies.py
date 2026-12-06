"""Remedies (book & folk records) search, ported from the FolkLens Streamlit page.

The Streamlit prototype rendered each problem section directly. Here the same
rules produce plain data for the web page. Every gate is kept as-is:

- search box wins over the browse dropdown; only the first matched problem is shown
- high-risk problems get the "see a health worker now" banner and collapsed groups
- cancer / tumour shows only the banner and the red-flag box, never a plant record
- a record is hidden (and counted) only when its plant is risk_high or
  emergency_only_uses in backend/data/health/health_safety_overrides.json;
  a documented hazard is shown with its safety warning, an uncertain name as is
- a typed or chosen serious condition (backend/data/serious_conditions.json,
  folklens/serious.py) gets no plant records, only "this needs a doctor now"
- the generic home-care steps (care_steps.json) are kept in the data but the
  page shows only their "see a doctor if" line, inside the one doctor box
- "Other plants" text is sanitised: no digits, cooking verbs, cure/treat/relieves,
  "as written" or "book says"
- method lines only appear when cards.format_remedy_card_data allows them
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from . import config
from .cards import format_remedy_card_data

DISCLAIMER = "Historical or folk records. Not tested treatments, not medical advice."
HIGH_RISK_BANNER = "Please see a health worker now. Plant records below are historical only."
PARTLY_SUPPORTED_NOTE = "Some published evidence exists. This is not advice to use it."

HIGH_RISK_PROBLEMS = {
    "cancer_tumour",
    "malaria",
    "cholera",
    "pneumonia",
    "syphilis",
    "haemorrhage_bleeding",
    "smallpox_measles",
}

_GROUP2_FORBIDDEN_RE = re.compile(
    r"\b("
    r"boil(?:ed|ing|s)?|crush(?:ed|ing|es)?|grind(?:ing|s)?|ground|"
    r"mix(?:ed|ing|es)?|soak(?:ed|ing|s)?|roast(?:ed|ing|s)?|"
    r"fry(?:ing)?|fried|simmer(?:ed|ing|s)?|steep(?:ed|ing|s)?|"
    r"cure[sd]?|curing|treat(?:s|ed|ing|ment)?|relieve[sd]?|relieving|"
    r"as\s+written|book\s+says"
    r")\b",
    flags=re.IGNORECASE,
)


def _load_json_safe(path: Path, notices: list[str]) -> dict[str, Any]:
    """Never crash on a missing, empty or invalid data file; note it instead."""
    note = f"This data file is not available yet ({path.name})."
    if not path.exists():
        notices.append(note)
        return {}
    try:
        raw = path.read_text(encoding="utf-8").strip()
        if not raw:
            notices.append(note)
            return {}
        data = json.loads(raw)
    except Exception:
        notices.append(note)
        return {}
    if not data or not isinstance(data, dict):
        notices.append(note)
        return {}
    return data


def format_problem_label(problem_key: str) -> str:
    return problem_key.replace("_", " ").title()


def sanitize_group2_text(text: str) -> str:
    """Strip digits, cooking verbs, 'cure', 'treat', 'relieves', 'as written', and 'book says'."""
    cleaned = re.sub(r"\d+", "", text or "")
    cleaned = _GROUP2_FORBIDDEN_RE.sub("", cleaned)
    cleaned = re.sub(r"\(\s*\)", "", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    cleaned = re.sub(r"\s+([,.;:?!])", r"\1", cleaned)
    return cleaned.strip(" ,;:-")


def _sanitize_group2_sources(sources: list[dict[str, Any]], source_type: str) -> str:
    if not sources:
        return sanitize_group2_text(source_type.replace("_", " "))
    parts = []
    for src in sources:
        cite = sanitize_group2_text(src.get("citation") or "")
        if cite:
            parts.append(cite)
    return "; ".join(parts) if parts else sanitize_group2_text(source_type.replace("_", " "))


def resolve_problem_query(
    query: str,
    synonyms_map: dict[str, list[str]],
    all_problems: list[str],
) -> tuple[list[str], bool]:
    """Match a user query to normalized problems using synonyms (no LLM).

    Returns (matched_problem_keys, matched_via_alias).
    """
    q = query.strip().lower()
    if not q:
        return [], False

    # 1. Direct match on normalized key or its human label
    direct: list[str] = []
    q_under = q.replace(" ", "_")
    for prob in all_problems:
        if q == prob.lower() or q_under == prob.lower() or q == prob.replace("_", " ").lower():
            direct.append(prob)
    if direct:
        return direct, False

    # 2. Exact alias match in symptom_synonyms.json
    exact_alias: list[str] = []
    for prob in all_problems:
        aliases = [a.lower() for a in synonyms_map.get(prob, [])]
        if q in aliases:
            exact_alias.append(prob)
    if exact_alias:
        return exact_alias, True

    # 3. Substring match on aliases or problem keys
    partial: list[str] = []
    for prob in all_problems:
        aliases = [a.lower() for a in synonyms_map.get(prob, [])]
        if any(q in alias or alias in q for alias in aliases if len(alias) >= 3):
            partial.append(prob)
    if partial:
        return partial, True

    return [], False


def _lookup_common_name(plant_or_material: str, common_names_map: dict[str, Any]) -> str | None:
    """Return curated common name for plant_or_material, or None if missing/null."""
    if not common_names_map:
        return None
    mapping = (
        common_names_map.get("common_names")
        if isinstance(common_names_map.get("common_names"), dict)
        else common_names_map
    )
    val = mapping.get(plant_or_material)
    if val is None:
        return None
    text = str(val).strip()
    return text or None


def _title(stored_name: str, common_names_map: dict[str, Any]) -> dict[str, str | None]:
    """Common name as the title with the stored name beneath, else the stored name."""
    common = _lookup_common_name(stored_name, common_names_map)
    if common and common.lower() != stored_name.lower():
        return {"title": common, "subtitle": stored_name}
    return {"title": stored_name, "subtitle": None}


def _chips(card: dict[str, Any]) -> list[dict[str, str]]:
    chips: list[dict[str, str]] = []
    if card["evidence_label"] != "not_yet_tested":
        chips.append({"label": card["evidence_label_display"], "tone": card["evidence_label"]})
    if card["serious_condition_flag"]:
        chips.append({"label": "Seek medical care", "tone": "seek_care"})
    return chips


def build_problem_section(
    problem_key: str,
    remedies_for_problem: list[dict[str, Any]],
    red_flags_map: dict[str, list[str]],
    home_care_map: dict[str, dict[str, str]],
    common_names_map: dict[str, Any] | None = None,
    display_overrides_map: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Structured problem layout (a-f) with the high-risk and cancer rules."""
    label = format_problem_label(problem_key)
    is_high_risk = problem_key in HIGH_RISK_PROBLEMS
    names = common_names_map or {}
    flags = [f for f in red_flags_map.get(problem_key, []) if f and f.strip()]

    section: dict[str, Any] = {
        "problem": problem_key,
        "label": label,
        "is_high_risk": is_high_risk,
        "high_risk_banner": HIGH_RISK_BANNER if is_high_risk else None,
        "disclaimer": DISCLAIMER,
        "record_count": len(remedies_for_problem),
        "red_flags": flags,
        "records_only_hidden": False,
        "described": [],
        "other": [],
        "hidden_count": 0,
        "home_care": None,
    }

    # Cancer / tumour special rule: show ONLY banner and red-flag box, NO plant record
    if problem_key == "cancer_tumour":
        section["records_only_hidden"] = True
        return section

    ov_raw = display_overrides_map or {}
    ov_dict = ov_raw.get("overrides") if isinstance(ov_raw.get("overrides"), dict) else ov_raw

    group1_cards: list[dict[str, Any]] = []
    group2_cards: list[tuple[dict[str, Any], bool]] = []
    hidden_count = 0
    from . import serious

    for rem in remedies_for_problem:
        # hidden ONLY when the plant is risk_high or emergency_only_uses in
        # backend/data/health/health_safety_overrides.json
        if serious.blocked_plant(str(rem.get("plant_or_material") or "")):
            hidden_count += 1
            continue
        card = format_remedy_card_data(rem)
        # an uncertain name stays visible; a documented hazard is shown with
        # its safety warning instead of being hidden
        is_override = ov_dict.get(rem["id"]) == "show_with_warning" or card["has_safety_risk"]
        if card["show_method"] and not is_override:
            group1_cards.append(card)
        else:
            group2_cards.append((card, is_override))

    for card in group1_cards:
        section["described"].append(
            {
                "id": card["id"],
                **_title(card["plant_or_material"], names),
                "chips": _chips(card),
                "partly_supported_note": PARTLY_SUPPORTED_NOTE
                if card["evidence_label"] == "partly_supported"
                else None,
                "part": card["part"],
                "region": card["region"] or "unspecified",
                "is_unreviewed_preview": card["is_unreviewed_preview"],
                "method_line": card["method_line"],
                "evidence_note": card["evidence_note"] or None,
                "caution_note": card["caution_note"] or None,
                "method_sources": card["method_sources"],
                "method_warning": card["method_warning"],
            }
        )

    for card, is_override in group2_cards:
        partly = PARTLY_SUPPORTED_NOTE if card["evidence_label"] == "partly_supported" else None
        if is_override:
            section["other"].append(
                {
                    "id": card["id"],
                    "override": True,
                    "safety_warning": card["safety_note"],
                    **_title(card["plant_or_material"], names),
                    "chips": _chips(card),
                    "partly_supported_note": partly,
                    "part": card["part"],
                    "recorded_for": card["use_category"].lower(),
                    "evidence_note": card["evidence_summary"],
                    "sources": [
                        {"citation": s.get("citation") or "", "url": s.get("url")}
                        for s in card["sources"]
                        if s.get("citation") or s.get("url")
                    ],
                    "region": card["region"] or "unspecified",
                }
            )
            continue

        stored_name = sanitize_group2_text(card["plant_or_material"])
        section["other"].append(
            {
                "id": card["id"],
                "override": False,
                **_title(stored_name, names),
                "chips": _chips(card),
                "partly_supported_note": partly,
                "part": sanitize_group2_text(card["part"]),
                "recorded_for": sanitize_group2_text(card["use_category"]),
                "source_line": _sanitize_group2_sources(card["sources"], card["source_type"]),
                "region": sanitize_group2_text(card["region"] or "unspecified"),
            }
        )

    section["hidden_count"] = hidden_count
    hc = home_care_map.get(problem_key)
    if hc and hc.get("guidance"):
        section["home_care"] = {"authority": hc.get("authority"), "guidance": hc["guidance"]}
    return section


def load_remedy_context(remedies: list[dict[str, Any]]) -> dict[str, Any]:
    """Load the six data files and map problems to remedy rows."""
    notices: list[str] = []
    prob_data = _load_json_safe(config.PROBLEM_CATEGORIES_PATH, notices)
    syn_data = _load_json_safe(config.SYMPTOM_SYNONYMS_PATH, notices)
    red_flags_data = _load_json_safe(config.RED_FLAGS_PATH, notices)
    home_care_data = _load_json_safe(config.HOME_CARE_PATH, notices)
    # common_names.json is optional: the prototype falls back to stored names.
    common_names_data = _load_json_safe(config.COMMON_NAMES_PATH, [])
    display_overrides_data = _load_json_safe(config.DISPLAY_OVERRIDES_PATH, notices)

    synonyms_map: dict[str, list[str]] = syn_data.get("problems") or {}
    remedy_by_id = {r["id"]: r for r in remedies}
    problem_to_remedies: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for mapping in prob_data.get("mappings") or []:
        rem = remedy_by_id.get(mapping.get("remedy_id", ""))
        if rem is None:
            continue
        for prob in mapping.get("problems") or []:
            problem_to_remedies[prob].append(rem)

    all_problems = sorted(set(synonyms_map.keys()) | set(problem_to_remedies.keys()))
    regions = sorted({r["region"] for r in remedies if r.get("region")})
    return {
        "notices": notices,
        "synonyms_map": synonyms_map,
        "red_flags_map": red_flags_data.get("red_flags") or {},
        "home_care_map": home_care_data.get("home_care") or {},
        "common_names_map": common_names_data,
        "display_overrides_map": display_overrides_data,
        "problem_to_remedies": problem_to_remedies,
        "all_problems": all_problems,
        "regions": regions,
    }


def search_remedies(
    remedies: list[dict[str, Any]],
    query: str = "",
    problem: str | None = None,
    region: str = "All",
) -> dict[str, Any]:
    """The Remedies page flow: search box first, then the browse dropdown."""
    ctx = load_remedy_context(remedies)
    raw_q = (query or "").strip()
    sel_prob = (problem or "").strip()
    out: dict[str, Any] = {
        "disclaimer": DISCLAIMER,
        "notices": list(ctx["notices"]),
        "info": None,
        "warning": None,
        "prompt": None,
        "available_problems": None,
        "sections": [],
    }

    if raw_q and sel_prob:
        out["notices"].append("Both search box and browse dropdown are set; using search box.")

    # serious condition typed or chosen: no plants, only the doctor box
    from . import serious

    cond = serious.match(raw_q) if raw_q else (
        serious.match(sel_prob.replace("_", " ")) if sel_prob else None
    )
    if cond:
        key = sel_prob if (sel_prob and not raw_q) else "serious"
        label = format_problem_label(sel_prob) if key == sel_prob else cond["label"]
        out["sections"].append(serious.section(key, label, cond))
        return out

    if raw_q:
        matched, via_alias = resolve_problem_query(raw_q, ctx["synonyms_map"], ctx["all_problems"])
        if not matched:
            out["warning"] = "No record found. Not enough data."
            out["available_problems"] = [format_problem_label(p) for p in ctx["all_problems"]]
            return out
        if via_alias:
            related = ", ".join(format_problem_label(p) for p in matched)
            out["info"] = f"No record for {raw_q} itself. Showing records for related symptoms: {related}"
        targets = matched[:1]
    elif sel_prob:
        targets = [sel_prob]
    else:
        out["prompt"] = "Search a symptom or choose a problem from the dropdown to view records."
        return out

    care_data = _load_json_safe(config.CARE_STEPS_PATH, [])
    for prob in targets:
        items = ctx["problem_to_remedies"].get(prob, [])
        if region and region != "All":
            items = [r for r in items if r.get("region") == region]
        section = build_problem_section(
            prob,
            items,
            ctx["red_flags_map"],
            ctx["home_care_map"],
            common_names_map=ctx["common_names_map"],
            display_overrides_map=ctx["display_overrides_map"],
        )
        section["care"] = care_for_problem(prob, care_data)
        out["sections"].append(section)
    return out


def hidden_doctor_only(remedies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Entries recorded for a doctor-only condition (common_names.json). Kept
    for backend/app/scripts/load_health_plants.py, which reports them."""
    from ..services import plant_names

    return [{"id": r.get("id"), "plant_or_material": r.get("plant_or_material"), "use_category": r.get("use_category"),
             "condition": plant_names.remedy_doctor_only(r)} for r in remedies if plant_names.remedy_doctor_only(r)]


def care_for_problem(problem_key: str, care_data: dict[str, Any]) -> dict[str, Any]:
    """Self-care steps for everyday problems; serious problems get a doctor-only note.

    High-risk problems never get self-care steps, whatever the data file says.
    """
    doctor_only = (care_data.get("doctor_only") or {}).get(problem_key)
    care = (care_data.get("care") or {}).get(problem_key)
    if problem_key in HIGH_RISK_PROBLEMS or doctor_only or not care:
        return {
            "kind": "doctor_only",
            "message": doctor_only
            or "There are no safe home steps for this problem. Please see a doctor or visit the nearest health centre.",
        }
    return {
        "kind": "self_care",
        "authority": care.get("authority"),
        "steps": list(care.get("steps") or []),
        "remedies": [
            {"name": r.get("name", ""), "how": r.get("how", "")} for r in care.get("remedies") or []
        ],
        "doctor_if": care.get("doctor_if"),
    }
