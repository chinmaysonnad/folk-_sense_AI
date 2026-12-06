"""SQLite database initialization and seed loader for FolkLens."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import sqlite3
from pathlib import Path
from typing import Any

from .. import config
from ..core.astro import build_nakshatra_comparison_rows

logger = logging.getLogger("folklens.db")

DIGITS_OR_UNITS_PATTERN = re.compile(
    r"(\d|\b(?:mg|g|gm|grams?|kg|ml|l|liters?|litres?|oz|ounce|ounces|tsp|tbsp|teaspoons?|tablespoons?|cups?|drops?|pinch)\b)",
    flags=re.IGNORECASE,
)

ALLOWED_EVIDENCE_LABELS = frozenset(
    {
        "supported",
        "partly_supported",
        "not_supported",
        "not_yet_tested",
        "unsafe_or_risky",
    }
)

ALLOWED_REGIONS = frozenset(
    {
        "coastal_karnataka",
        "malnad",
        "north_interior",
        "south_interior",
        "goa_konkan",
        "national",
        "saurashtra",
        "andhra_pradesh",
        "wayanad_kerala",
    }
)

ALLOWED_SOURCE_TYPES = frozenset(
    {
        "historical_ethnography",
        "peer_reviewed",
        "news_feature",
        "opinion",
        "farmer_reported",
        "ngo_publication",
        "published_study",
        "institutional_report",
        "review_mention",
        "fact_check",
    }
)

ALLOWED_SOURCE_QUALITIES = frozenset({"primary_study", "secondary_report", "opinion"})


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Return a SQLite connection with row_factory and foreign keys enabled."""
    target = Path(db_path) if db_path is not None else config.DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _derive_source_id(citation: str, url: str | None) -> str:
    """Build a deterministic identifier for a source record."""
    raw = f"{citation.strip()}|{(url or '').strip()}"
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]
    return f"SRC_{digest}"


def infer_source_quality(source_type: str, explicit_quality: str | None = None) -> str:
    """Return validated source_quality (primary_study | secondary_report | opinion)."""
    if explicit_quality in ALLOWED_SOURCE_QUALITIES:
        return explicit_quality
    if source_type in {"peer_reviewed", "published_study", "institutional_report"}:
        return "primary_study"
    if source_type == "opinion":
        return "opinion"
    return "secondary_report"


def upsert_source(
    conn: sqlite3.Connection,
    citation: str,
    url: str | None,
    source_type: str,
    source_quality: str | None = None,
    reliability_note: str | None = None,
) -> None:
    """Insert or update a source row in the sources table."""
    src_id = _derive_source_id(citation, url)
    quality = infer_source_quality(source_type, source_quality)
    conn.execute(
        """
        INSERT INTO sources (id, citation, url, type, source_quality, reliability_note)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            citation = excluded.citation,
            url = excluded.url,
            type = excluded.type,
            source_quality = excluded.source_quality,
            reliability_note = COALESCE(excluded.reliability_note, sources.reliability_note)
        """,
        (src_id, citation, url, source_type, quality, reliability_note),
    )


def init_db(
    db_path: Path | str | None = None,
    schema_path: Path | str | None = None,
    indicators_path: Path | str | None = None,
    remedies_path: Path | str | None = None,
    biotic_counts_path: Path | str | None = None,
    nakshatra_dates_path: Path | str | None = None,
    nakshatra_reference_year: int = 2026,
    reset: bool = False,
) -> Path:
    """Initialize SQLite schema and load seed indicators, remedies, counts, and sources."""
    target = Path(db_path) if db_path is not None else config.DB_PATH
    if reset and target.exists():
        target.unlink()

    schema_file = Path(schema_path) if schema_path else config.SCHEMA_PATH
    ind_file = Path(indicators_path) if indicators_path else config.SEED_INDICATORS_PATH
    rem_file = Path(remedies_path) if remedies_path else config.SEED_REMEDIES_PATH
    bio_file = Path(biotic_counts_path) if biotic_counts_path else config.SEED_BIOTIC_COUNTS_PATH
    nak_file = (
        Path(nakshatra_dates_path) if nakshatra_dates_path else config.SEED_NAKSHATRA_DATES_PATH
    )

    schema_sql = schema_file.read_text(encoding="utf-8")
    indicators = json.loads(ind_file.read_text(encoding="utf-8"))
    remedies = json.loads(rem_file.read_text(encoding="utf-8"))
    biotic_counts = json.loads(bio_file.read_text(encoding="utf-8")) if bio_file.exists() else []
    nak_seed = json.loads(nak_file.read_text(encoding="utf-8")) if nak_file.exists() else []

    conn = get_connection(target)
    try:
        conn.executescript(schema_sql)
        # Lightweight migration for existing DBs lacking newer remedies columns
        rem_cols = {r[1] for r in conn.execute("PRAGMA table_info(remedies)").fetchall()}
        if "serious_condition_flag" not in rem_cols:
            conn.execute(
                "ALTER TABLE remedies ADD COLUMN serious_condition_flag INTEGER NOT NULL DEFAULT 0"
            )
        if "name_uncertain" not in rem_cols:
            conn.execute(
                "ALTER TABLE remedies ADD COLUMN name_uncertain INTEGER NOT NULL DEFAULT 0"
            )
        if "method_description" not in rem_cols:
            conn.execute("ALTER TABLE remedies ADD COLUMN method_description TEXT")
        if "evidence_note" not in rem_cols:
            conn.execute("ALTER TABLE remedies ADD COLUMN evidence_note TEXT")
        if "caution_note" not in rem_cols:
            conn.execute("ALTER TABLE remedies ADD COLUMN caution_note TEXT")
        if "method_sources" not in rem_cols:
            conn.execute("ALTER TABLE remedies ADD COLUMN method_sources TEXT")
        if "method_checked" not in rem_cols:
            conn.execute(
                "ALTER TABLE remedies ADD COLUMN method_checked INTEGER NOT NULL DEFAULT 0"
            )
        if "method_description" not in rem_cols:
            conn.execute("ALTER TABLE remedies ADD COLUMN method_description TEXT")
        if "method_checked" not in rem_cols:
            conn.execute(
                "ALTER TABLE remedies ADD COLUMN method_checked INTEGER NOT NULL DEFAULT 0"
            )

        for row in indicators:
            citation = (row.get("source_citation") or "").strip()
            url = row.get("source_url")
            source_type = row.get("source_type") or "farmer_reported"
            evidence_label = row.get("evidence_label") or "not_yet_tested"
            region = row.get("region")
            entry_kind = row.get("entry_kind") or "indicator"

            # Hard Rule 2: No source -> not_yet_tested and farmer_reported
            if not citation:
                citation = "Farmer-reported (no published source)"
                source_type = "farmer_reported"
                evidence_label = "not_yet_tested"

            if evidence_label not in ALLOWED_EVIDENCE_LABELS:
                raise ValueError(f"Invalid evidence_label {evidence_label!r} for {row['id']}")
            if source_type not in ALLOWED_SOURCE_TYPES:
                raise ValueError(f"Invalid source_type {source_type!r} for {row['id']}")
            if region is not None and region not in ALLOWED_REGIONS:
                raise ValueError(f"Invalid region {region!r} for {row['id']}")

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
                    category = excluded.category,
                    entry_kind = excluded.entry_kind,
                    belief_text = excluded.belief_text,
                    rule_json = excluded.rule_json,
                    region = excluded.region,
                    region_origin = excluded.region_origin,
                    source_citation = excluded.source_citation,
                    source_url = excluded.source_url,
                    source_type = excluded.source_type,
                    testable_from_archive = excluded.testable_from_archive,
                    notes = excluded.notes
                """,
                (
                    row["id"],
                    row["name"],
                    row["category"],
                    entry_kind,
                    row["belief_text"],
                    json.dumps(row["rule_json"], ensure_ascii=False),
                    region,
                    row["region_origin"],
                    citation,
                    url,
                    source_type,
                    evidence_label,
                    1 if row["testable_from_archive"] else 0,
                    row.get("notes"),
                ),
            )
            upsert_source(
                conn,
                citation=citation,
                url=url,
                source_type=source_type,
                source_quality=row.get("source_quality"),
                reliability_note=row.get("notes"),
            )

        for row in remedies:
            sources = row.get("sources_json") or []
            source_type = row.get("source_type") or "farmer_reported"
            evidence_label = row.get("evidence_label") or "not_yet_tested"
            region = row.get("region")

            # Hard Rule 2: No source -> not_yet_tested and farmer_reported
            if not sources:
                source_type = "farmer_reported"
                evidence_label = "not_yet_tested"

            if evidence_label not in ALLOWED_EVIDENCE_LABELS:
                raise ValueError(f"Invalid evidence_label {evidence_label!r} for {row['id']}")
            if source_type not in ALLOWED_SOURCE_TYPES:
                raise ValueError(f"Invalid source_type {source_type!r} for {row['id']}")
            if region is not None and region not in ALLOWED_REGIONS:
                raise ValueError(f"Invalid region {region!r} for {row['id']}")

            conn.execute(
                """
                INSERT INTO remedies (
                    id, name, plant_or_material, part, use_category, region,
                    region_origin, evidence_label, has_safety_risk,
                    serious_condition_flag, name_uncertain,
                    evidence_summary, safety_note, source_type, sources_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    evidence_summary = excluded.evidence_summary,
                    safety_note = excluded.safety_note,
                    source_type = excluded.source_type,
                    sources_json = excluded.sources_json
                """,
                (
                    row["id"],
                    row["name"],
                    row["plant_or_material"],
                    row["part"],
                    row["use_category"],
                    region,
                    row["region_origin"],
                    evidence_label,
                    1 if row.get("has_safety_risk") else 0,
                    1 if row.get("serious_condition_flag") else 0,
                    1 if row.get("name_uncertain") else 0,
                    row["evidence_summary"],
                    row["safety_note"],
                    source_type,
                    json.dumps(sources, ensure_ascii=False),
                ),
            )
            for src in sources:
                upsert_source(
                    conn,
                    citation=src["citation"],
                    url=src.get("url"),
                    source_type=source_type,
                    source_quality=src.get("source_quality") or row.get("source_quality"),
                    reliability_note=row["evidence_summary"],
                )

        for row in biotic_counts:
            conn.execute(
                """
                INSERT INTO biotic_indicator_counts (
                    id, taxon_group, indicator_count, region,
                    source_citation, source_url, source_type, notes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    taxon_group = excluded.taxon_group,
                    indicator_count = excluded.indicator_count,
                    region = excluded.region,
                    source_citation = excluded.source_citation,
                    source_url = excluded.source_url,
                    source_type = excluded.source_type,
                    notes = excluded.notes
                """,
                (
                    row["id"],
                    row["taxon_group"],
                    int(row["indicator_count"]),
                    row.get("region"),
                    row["source_citation"],
                    row.get("source_url"),
                    row["source_type"],
                    row.get("notes"),
                ),
            )
            upsert_source(
                conn,
                citation=row["source_citation"],
                url=row.get("source_url"),
                source_type=row["source_type"],
                source_quality=row.get("source_quality"),
                reliability_note=row.get("notes"),
            )

        if nak_seed:
            nak_rows = build_nakshatra_comparison_rows(nak_seed, year=nakshatra_reference_year)
            for row in nak_rows:
                conn.execute(
                    """
                    INSERT INTO nakshatra_dates (
                        id, nakshatra_name, source_name, source_quality,
                        approx_start_date, approx_end_date,
                        computed_start_date, computed_end_date, diff_start_days, diff_end_days,
                        flag_over_2_days, astro_backend, reference_year, notes
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        nakshatra_name = excluded.nakshatra_name,
                        source_name = excluded.source_name,
                        source_quality = excluded.source_quality,
                        approx_start_date = excluded.approx_start_date,
                        approx_end_date = excluded.approx_end_date,
                        computed_start_date = excluded.computed_start_date,
                        computed_end_date = excluded.computed_end_date,
                        diff_start_days = excluded.diff_start_days,
                        diff_end_days = excluded.diff_end_days,
                        flag_over_2_days = excluded.flag_over_2_days,
                        astro_backend = excluded.astro_backend,
                        reference_year = excluded.reference_year,
                        notes = excluded.notes
                    """,
                    (
                        row["id"],
                        row["nakshatra_name"],
                        row["source_name"],
                        row["source_quality"],
                        row["approx_start_date"],
                        row["approx_end_date"],
                        row["computed_start_date"],
                        row["computed_end_date"],
                        row["diff_start_days"],
                        row["diff_end_days"],
                        1 if row["flag_over_2_days"] else 0,
                        row["astro_backend"],
                        row["reference_year"],
                        row["notes"],
                    ),
                )

        conn.commit()
    finally:
        conn.close()

    load_method_descriptions(db_path=target)
    return target


def fetch_indicators(db_path: Path | str | None = None) -> list[dict[str, Any]]:
    """Return all indicator and decision_rule rows ordered by id."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT * FROM indicators ORDER BY id").fetchall()
        result: list[dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            item["rule_json"] = json.loads(item["rule_json"])
            item["testable_from_archive"] = bool(item["testable_from_archive"])
            result.append(item)
        return result
    finally:
        conn.close()


def fetch_remedies(db_path: Path | str | None = None) -> list[dict[str, Any]]:
    """Return all remedy rows ordered by id."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT * FROM remedies ORDER BY id").fetchall()
        result: list[dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            item["sources_json"] = json.loads(item["sources_json"])
            item["has_safety_risk"] = bool(item["has_safety_risk"])
            item["serious_condition_flag"] = bool(item.get("serious_condition_flag", 0))
            item["name_uncertain"] = bool(item.get("name_uncertain", 0))
            item["method_checked"] = bool(item.get("method_checked", 0))
            item["method_description"] = item.get("method_description") or ""
            item["evidence_note"] = item.get("evidence_note") or ""
            item["caution_note"] = item.get("caution_note") or ""
            raw_ms = item.get("method_sources")
            item["method_sources"] = json.loads(raw_ms) if raw_ms else []
            result.append(item)
        return result
    finally:
        conn.close()


def fetch_backtest_results(
    db_path: Path | str | None = None,
    indicator_id: str | None = None,
) -> list[dict[str, Any]]:
    """Return stored backtest results, newest first."""
    conn = get_connection(db_path)
    try:
        if indicator_id:
            rows = conn.execute(
                "SELECT * FROM backtest_results WHERE indicator_id = ? ORDER BY id DESC",
                (indicator_id,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM backtest_results ORDER BY id DESC").fetchall()
        result: list[dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            item["config_json"] = json.loads(item["config_json"])
            item["holdout_json"] = json.loads(item["holdout_json"]) if item["holdout_json"] else None
            item["period_splits_json"] = (
                json.loads(item["period_splits_json"]) if item["period_splits_json"] else None
            )
            result.append(item)
        return result
    finally:
        conn.close()


def fetch_biotic_counts(db_path: Path | str | None = None) -> list[dict[str, Any]]:
    """Return biotic indicator count summary rows."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT * FROM biotic_indicator_counts ORDER BY id").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def fetch_nakshatra_dates(db_path: Path | str | None = None) -> list[dict[str, Any]]:
    """Return nakshatra approximate vs computed date comparison rows."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT * FROM nakshatra_dates ORDER BY computed_start_date").fetchall()
        result: list[dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            item["flag_over_2_days"] = bool(item["flag_over_2_days"])
            result.append(item)
        return result
    finally:
        conn.close()


def load_method_descriptions(
    method_path: Path | str | None = None,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Load data/method_descriptions.json and attach to matching remedy rows.

    Matches by plant_or_material and use_category_contains.
    Rejects any description containing digits or measurement units and logs a warning.
    Never edits the description text.
    """
    target_json = Path(method_path) if method_path else config.METHOD_DESCRIPTIONS_PATH
    if not target_json.exists():
        return {"loaded": 0, "rejected": 0, "warnings": []}

    entries = json.loads(target_json.read_text(encoding="utf-8"))
    conn = get_connection(db_path)
    loaded = 0
    rejected = 0
    warnings: list[str] = []
    try:
        rems = [dict(r) for r in conn.execute("SELECT id, plant_or_material, use_category FROM remedies").fetchall()]
        for entry in entries:
            plant_key = (entry.get("plant_or_material") or "").strip().lower()
            use_sub = (entry.get("use_category_contains") or "").strip().lower()
            desc = entry.get("method_description") or ""

            if DIGITS_OR_UNITS_PATTERN.search(desc):
                msg = (
                    f"Rejected method_description for {plant_key!r} ({use_sub!r}): "
                    "contains digits or units."
                )
                logger.warning(msg)
                warnings.append(msg)
                rejected += 1
                continue

            matched = [
                r
                for r in rems
                if plant_key in (r["plant_or_material"] or "").lower()
                and use_sub in (r["use_category"] or "").lower()
            ]
            for r in matched:
                conn.execute(
                    """
                    UPDATE remedies
                    SET method_description = ?,
                        evidence_note = ?,
                        caution_note = ?,
                        method_sources = ?,
                        method_checked = ?
                    WHERE id = ?
                    """,
                    (
                        desc,
                        entry.get("evidence_note"),
                        entry.get("caution_note"),
                        json.dumps(entry.get("method_sources") or [], ensure_ascii=False),
                        1 if entry.get("method_checked") else 0,
                        r["id"],
                    ),
                )
                loaded += 1
        conn.commit()
    finally:
        conn.close()

    return {"loaded": loaded, "rejected": rejected, "warnings": warnings}


if __name__ == "__main__":
    db_file = init_db(reset=True)
    print(f"Initialized FolkLens database at: {db_file}")
