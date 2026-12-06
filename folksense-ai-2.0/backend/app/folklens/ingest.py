"""Ingest markdown book extracts from data/book_extracts/ into SQLite.

Reads one markdown file per extract with YAML-like front matter:
  page, section, entry_type (remedy|indicator), plant_or_material, part, use_category
and a paraphrase body of at most two sentences.

Guardrails:
- Never invents entries if data/book_extracts/ has no extract files (creates README & exits).
- Sets source_type = "historical_ethnography" and exact citation with page number.
- Sets evidence_label = "not_yet_tested" (historical use is not evidence of efficacy).
- Strips any dosing, preparation, or application steps and logs a warning.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from pathlib import Path
from typing import Any

from . import config
from .db.store import get_connection, init_db, upsert_source

logger = logging.getLogger("folklens.ingest_book")

BOOK_CITATION_TEMPLATE = (
    "de Braganca Pereira, A. B. (1940; transl. M. A. Couto, 2008). "
    "Ethnography of Goa, Daman and Diu. Penguin. p. {page}"
)

FORBIDDEN_FRONTMATTER_KEYS = frozenset(
    {
        "dose",
        "dosage",
        "dosing",
        "preparation",
        "prep",
        "application",
        "instructions",
        "recipe",
        "method",
    }
)

KNOWN_FRONTMATTER_KEYS = frozenset(
    {
        "page",
        "section",
        "entry_type",
        "plant_or_material",
        "part",
        "use_category",
        "region_origin",
        "serious_condition_flag",
        "has_safety_risk",
        "name_uncertain",
        "method_description",
        "method_checked",
    }
)

METHOD_DESCRIPTION_MAX_SENTENCES = 2

# Dosing/measurement guard for the optional method_description field: any digit,
# unit, or quantity strips the whole field (it is written only from printed pages).
METHOD_DESCRIPTION_QUANTITY_PATTERN = re.compile(
    r"\d"
    r"|\b(?:mg|g|ml)\b"
    r"|ounce|spoon|cup|drop|minute|hour|day",
    flags=re.IGNORECASE,
)

# Existing card rule: no "cure", "treat", or "relieves" wording anywhere on a card.
METHOD_CLAIM_PATTERN = re.compile(
    r"\b(?:cure|cures|cured|treat|treats|treated|treated|relieve|relieves|relieved)\b",
    flags=re.IGNORECASE,
)

# Patterns indicating dosing, preparation, or application steps
DOSING_PREP_PATTERN = re.compile(
    r"\b("
    r"boil|simmer|steep|brew|decoction|infusion|grind|ground|crush|crushed|pound|"
    r"mix\s+with|paste|poultice|apply|applied|rub|rubbed|massage|smear|drink|drunk|"
    r"ingest|swallow|chew|inhale|gargle|drop|drops|teaspoon|tablespoon|cup|cups|"
    r"ml|mg|grams?|gm|once\s+a\s+day|twice\s+daily|times\s+a\s+day|every\s+morning|"
    r"overnight|empty\s+stomach|external\s+application|topical\s+application"
    r")\b",
    flags=re.IGNORECASE,
)


def ensure_extracts_dir_with_readme(extracts_dir: Path) -> None:
    """Create data/book_extracts/ and its README.md if missing."""
    extracts_dir.mkdir(parents=True, exist_ok=True)
    readme = extracts_dir / "README.md"
    if not readme.exists():
        readme.write_text(
            "# Book Extracts (`data/book_extracts/`)\n\n"
            "Place one markdown file per extract with front matter:\n"
            "`page`, `section`, `entry_type` (`remedy`|`indicator`), "
            "`plant_or_material`, `part`, `use_category`, and a paraphrase "
            "of at most two sentences (no dosing, preparation, or application steps).\n",
            encoding="utf-8",
        )


def _parse_markdown_extract(path: Path) -> tuple[dict[str, str], str]:
    """Parse simple YAML-style front matter and body text from a markdown file."""
    text = path.read_text(encoding="utf-8").strip()
    if not text.startswith("---"):
        raise ValueError(f"{path.name}: missing YAML front matter starting with '---'")

    parts = text.split("---", 2)
    if len(parts) < 3:
        raise ValueError(f"{path.name}: malformed YAML front matter")

    fm_lines = parts[1].strip().splitlines()
    body = parts[2].strip()
    meta: dict[str, str] = {}
    for line in fm_lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            raise ValueError(f"{path.name}: invalid front matter line {line!r}")
        key, val = line.split(":", 1)
        meta[key.strip().lower()] = val.strip().strip('"').strip("'")
    return meta, body


def sanitize_paraphrase(
    meta: dict[str, str], body: str, source_name: str
) -> tuple[str, list[str]]:
    """Strip dosing/preparation/application fields and sentences; cap at 2 sentences."""
    warnings: list[str] = []

    for bad_key in sorted(set(meta.keys()) & FORBIDDEN_FRONTMATTER_KEYS):
        warnings.append(
            f"{source_name}: stripped forbidden front-matter key '{bad_key}' (no dosing/prep/application allowed)."
        )
        logger.warning(warnings[-1])
        meta.pop(bad_key, None)

    for unk_key in sorted(set(meta.keys()) - KNOWN_FRONTMATTER_KEYS):
        warnings.append(
            f"{source_name}: unknown front-matter key '{unk_key}' ignored."
        )
        logger.warning(warnings[-1])

    raw_sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", body.strip()) if s.strip()]
    clean_sentences: list[str] = []
    for sent in raw_sentences:
        if DOSING_PREP_PATTERN.search(sent):
            msg = (
                f"{source_name}: stripped sentence containing dosing/preparation/application language."
            )
            warnings.append(msg)
            logger.warning(msg)
            continue
        clean_sentences.append(sent)

    if len(clean_sentences) > 2:
        msg = f"{source_name}: paraphrase exceeded 2 sentences; truncated to 2 sentences."
        warnings.append(msg)
        logger.warning(msg)
        clean_sentences = clean_sentences[:2]

    paraphrase = " ".join(clean_sentences).strip()
    if not paraphrase:
        paraphrase = (
            "Historical ethnographic mention only; procedural details omitted under safety/no-dosing policy."
        )
    return paraphrase, warnings


def _parse_bool(val: str | None) -> bool:
    return str(val or "").strip().lower() in {"1", "true", "yes"}


def parse_method_description(
    raw: str | None, source_name: str
) -> tuple[str, list[str]]:
    """Validate the optional method_description front-matter field.

    Returns (description, warnings). The description is stripped to "" when it
    contains a digit, unit, or quantity (dosing/measurement guard) and is capped
    at two sentences. It is a paraphrase of the source, never written by code.
    """
    warnings: list[str] = []
    text = " ".join(str(raw or "").split())
    # Front matter values are raw lines; a "treats" substring inside another word
    # (e.g. "treatment") is matched by the pattern's word boundaries only.

    if not text:
        return "", warnings

    claim = METHOD_CLAIM_PATTERN.search(text)
    if claim:
        msg = (
            f"{source_name}: stripped method_description (contains the efficacy claim "
            f"'{claim.group(0)}'); 'cure', 'treat', and 'relieves' are not allowed."
        )
        warnings.append(msg)
        logger.warning(msg)
        return "", warnings

    if METHOD_DESCRIPTION_QUANTITY_PATTERN.search(text):
        msg = (
            f"{source_name}: stripped method_description (contains a digit, unit, "
            "or quantity); dosing and measurements are not allowed."
        )
        warnings.append(msg)
        logger.warning(msg)
        return "", warnings

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    if len(sentences) > METHOD_DESCRIPTION_MAX_SENTENCES:
        msg = (
            f"{source_name}: method_description exceeded 2 sentences; truncated to 2 sentences."
        )
        warnings.append(msg)
        logger.warning(msg)
        sentences = sentences[:METHOD_DESCRIPTION_MAX_SENTENCES]

    return " ".join(sentences).strip(), warnings


def ingest_book_extracts(
    extracts_dir: Path | str | None = None,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Ingest all markdown extracts in extracts_dir into the FolkLens SQLite DB."""
    target_dir = Path(extracts_dir) if extracts_dir else config.BOOK_EXTRACTS_DIR
    ensure_extracts_dir_with_readme(target_dir)

    extract_files = sorted(
        p for p in target_dir.glob("*.md") if p.name.lower() != "readme.md"
    )
    if not extract_files:
        logger.info("No book extract markdown files found in %s; nothing ingested.", target_dir)
        return {"ingested_count": 0, "skipped_count": 0, "warnings": [], "entries": []}

    db_file = init_db(db_path=db_path)
    conn = get_connection(db_file)
    ingested_ids: list[str] = []
    skipped_files: list[str] = []
    all_warnings: list[str] = []

    try:
        for path in extract_files:
            try:
                meta, body = _parse_markdown_extract(path)
                paraphrase, warnings = sanitize_paraphrase(meta, body, path.name)
                all_warnings.extend(warnings)

                for req in ("page", "section", "entry_type", "plant_or_material", "part", "use_category"):
                    if not meta.get(req):
                        raise ValueError(f"{path.name}: missing required front-matter field '{req}'")

                page = meta["page"]
                section = meta["section"]
                entry_type = meta["entry_type"].lower()
                if entry_type not in {"remedy", "indicator"}:
                    raise ValueError(f"{path.name}: entry_type must be 'remedy' or 'indicator'")
            except Exception as exc:
                msg = f"{path.name}: skipped ({exc})"
                all_warnings.append(msg)
                logger.warning(msg)
                skipped_files.append(path.name)
                continue

            citation = BOOK_CITATION_TEMPLATE.format(page=page)
            digest = hashlib.sha1(f"{path.name}|{page}|{meta['plant_or_material']}".encode("utf-8")).hexdigest()[:8].upper()

            if entry_type == "remedy":
                row_id = f"REM_BOOK_{digest}"
                name = f"{meta['plant_or_material']} ({meta['part']}) for {meta['use_category']}"
                has_safety_risk = _parse_bool(meta.get("has_safety_risk"))
                serious_flag = _parse_bool(meta.get("serious_condition_flag"))
                name_uncertain = _parse_bool(meta.get("name_uncertain"))
                method_description, method_warnings = parse_method_description(
                    meta.get("method_description"), path.name
                )
                all_warnings.extend(method_warnings)
                # Never auto-confirm: checked only when a description survived validation
                # and the extract explicitly marks it as checked by the archivist.
                method_checked = bool(method_description) and _parse_bool(
                    meta.get("method_checked")
                )
                safety_note = (
                    "Source flags this plant as poisonous/toxic; do not use. "
                    if has_safety_risk
                    else ""
                ) + (
                    "Serious condition in source; seek qualified medical care. "
                    if serious_flag
                    else "Historical use is not evidence of efficacy or safety; consult a qualified clinician."
                )
                sources_json = [
                    {
                        "citation": citation,
                        "url": None,
                        "source_quality": "secondary_report",
                    }
                ]
                conn.execute(
                    """
                    INSERT INTO remedies (
                        id, name, plant_or_material, part, use_category, region,
                        region_origin, evidence_label, has_safety_risk,
                        serious_condition_flag, name_uncertain,
                        method_description, method_checked,
                        evidence_summary, safety_note, source_type, sources_json
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        name = excluded.name,
                        plant_or_material = excluded.plant_or_material,
                        part = excluded.part,
                        use_category = excluded.use_category,
                        region = excluded.region,
                        region_origin = excluded.region_origin,
                        evidence_label = excluded.evidence_label,
                        has_safety_risk = excluded.has_safety_risk,
                        serious_condition_flag = excluded.serious_condition_flag,
                        name_uncertain = excluded.name_uncertain,
                        method_description = excluded.method_description,
                        method_checked = excluded.method_checked,
                        evidence_summary = excluded.evidence_summary,
                        safety_note = excluded.safety_note,
                        source_type = excluded.source_type,
                        sources_json = excluded.sources_json
                    """,
                    (
                        row_id,
                        name,
                        meta["plant_or_material"],
                        meta["part"],
                        meta["use_category"],
                        "goa_konkan",
                        f"Goa, Daman & Diu ({section})",
                        "not_yet_tested",
                        1 if has_safety_risk else 0,
                        1 if serious_flag else 0,
                        1 if name_uncertain else 0,
                        method_description or None,
                        1 if method_checked else 0,
                        f"Historical ethnographic record (not clinical efficacy evidence): {paraphrase}",
                        safety_note.strip(),
                        "historical_ethnography",
                        json.dumps(sources_json, ensure_ascii=False),
                    ),
                )
            else:
                row_id = f"IND_BOOK_{digest}"
                name = f"{meta['plant_or_material']} ({meta['use_category']})"
                rule_json = {
                    "type": "historical_ethnography_observation",
                    "section": section,
                    "page": page,
                    "plant_or_material": meta["plant_or_material"],
                    "part": meta["part"],
                }
                conn.execute(
                    """
                    INSERT INTO indicators (
                        id, name, category, entry_kind, belief_text, rule_json, region,
                        region_origin, source_citation, source_url, source_type,
                        evidence_label, testable_from_archive, notes
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        name = excluded.name,
                        belief_text = excluded.belief_text,
                        rule_json = excluded.rule_json,
                        region = excluded.region,
                        region_origin = excluded.region_origin,
                        source_citation = excluded.source_citation,
                        source_type = excluded.source_type,
                        evidence_label = excluded.evidence_label,
                        testable_from_archive = excluded.testable_from_archive,
                        notes = excluded.notes
                    """,
                    (
                        row_id,
                        name,
                        "phenology",
                        "indicator",
                        paraphrase,
                        json.dumps(rule_json, ensure_ascii=False),
                        "goa_konkan",
                        f"Goa, Daman & Diu ({section})",
                        citation,
                        None,
                        "historical_ethnography",
                        "not_yet_tested",
                        0,
                        "Historical ethnographic entry; not testable from precipitation archive alone.",
                    ),
                )

            upsert_source(
                conn,
                citation=citation,
                url=None,
                source_type="historical_ethnography",
                source_quality="secondary_report",
                reliability_note=f"Book extract ({section}, p. {page}); historical mention only.",
            )
            ingested_ids.append(row_id)

        conn.commit()
    finally:
        conn.close()

    return {
        "ingested_count": len(ingested_ids),
        "skipped_count": len(skipped_files),
        "skipped_files": skipped_files,
        "warnings": all_warnings,
        "entries": ingested_ids,
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    summary = ingest_book_extracts()
    print(
        f"Book ingestion complete: {summary['ingested_count']} rows loaded, "
        f"{summary['skipped_count']} rows skipped, "
        f"{len(summary['warnings'])} warnings."
    )
