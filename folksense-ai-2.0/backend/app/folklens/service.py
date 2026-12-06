"""FolkLens service: catalogue setup, cached backtest suites, evidence cards.

Backtests are deterministic but slow (permutation tests over ~85 years of
daily rainfall), so each location's suite is computed once and stored as JSON
in data/backtest_cache/. The shipped cache makes the page work offline, like
the prototype's "Demo mode (cached only)". A location without a cache file is
computed in a background thread from its locally cached weather archive.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from pathlib import Path
from typing import Any

from . import config
from .cards import format_indicator_card_data, format_remedy_card_data
from .core.astro import astro_backend
from .db.store import (
    fetch_biotic_counts,
    fetch_indicators,
    fetch_nakshatra_dates,
    fetch_remedies,
    get_connection,
    init_db,
)

logger = logging.getLogger("folksense.folklens")

_init_lock = threading.Lock()
_initialised = False
_suite_lock = threading.Lock()
_suite_memory: dict[str, dict[str, dict[str, Any]]] = {}
_computing: set[str] = set()
_failures: dict[str, str] = {}

# The parameters a cached suite must have been run with to be reused.
_SUITE_PARAMS = {
    "rain_threshold_mm": config.RAIN_DAY_THRESHOLD_MM,
    "moon_window_days": config.MOON_PHASE_WINDOW_DAYS,
    "holdout_years": config.HOLDOUT_YEARS,
    "n_resamples": config.PERMUTATION_RESAMPLES,
    "random_seed": config.RANDOM_SEED,
}


def ensure_catalog() -> None:
    """Build the SQLite catalogue from the seed files and book extracts (once)."""
    global _initialised
    if _initialised:
        return
    with _init_lock:
        if _initialised:
            return
        from .ingest import ingest_book_extracts

        init_db()
        summary = ingest_book_extracts()
        logger.info(
            "FolkLens catalogue ready: %s book rows, %s skipped",
            summary.get("ingested_count"),
            summary.get("skipped_count"),
        )
        _initialised = True


def _fetch_sources() -> list[dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, citation, url, type, source_quality, reliability_note FROM sources ORDER BY id"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def _slug(location_name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", location_name.lower()).strip("_")


def _cache_file(location_name: str) -> Path:
    return config.BACKTEST_CACHE_DIR / f"{_slug(location_name)}.json"


def _json_default(value: Any) -> Any:
    # numpy scalars and tuples from the config log
    if hasattr(value, "item"):
        return value.item()
    if isinstance(value, tuple):
        return list(value)
    raise TypeError(f"Not JSON serialisable: {type(value)!r}")


def _read_cached_suite(location_name: str) -> dict[str, dict[str, Any]] | None:
    path = _cache_file(location_name)
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        logger.warning("Ignoring unreadable FolkLens cache %s", path.name)
        return None
    if payload.get("params") != _SUITE_PARAMS:
        logger.info("FolkLens cache %s was run with other parameters; recomputing", path.name)
        return None
    return {row["indicator_id"]: row for row in payload.get("results", [])}


def compute_location_suite(location_name: str) -> dict[str, dict[str, Any]]:
    """Run the full suite for one location and store it in the JSON cache."""
    from .core.backtest import run_backtest_suite

    coords = config.DEFAULT_LOCATIONS[location_name]
    rows = run_backtest_suite(
        location_name=location_name,
        lat=float(coords["lat"]),
        lon=float(coords["lon"]),
        region=coords.get("region"),
        data_provenance="real",
        rain_threshold_mm=config.RAIN_DAY_THRESHOLD_MM,
        moon_window_days=config.MOON_PHASE_WINDOW_DAYS,
        holdout_years=config.HOLDOUT_YEARS,
        save_to_db=False,
    )
    config.BACKTEST_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    payload = {"location": location_name, "params": _SUITE_PARAMS, "results": rows}
    text = json.dumps(payload, ensure_ascii=False, default=_json_default, indent=1)
    _cache_file(location_name).write_text(text, encoding="utf-8")
    # Round-trip through JSON so live and cached results look identical.
    return {row["indicator_id"]: row for row in json.loads(text)["results"]}


def _compute_in_background(location_name: str) -> None:
    try:
        suite = compute_location_suite(location_name)
        with _suite_lock:
            _suite_memory[location_name] = suite
            _failures.pop(location_name, None)
    except Exception as exc:  # pragma: no cover - network / data failures
        logger.exception("FolkLens backtest failed for %s", location_name)
        with _suite_lock:
            _failures[location_name] = str(exc)
    finally:
        with _suite_lock:
            _computing.discard(location_name)


def location_suite(location_name: str) -> tuple[dict[str, dict[str, Any]] | None, str]:
    """Return (suite, status) with status ready | computing | failed."""
    with _suite_lock:
        if location_name in _suite_memory:
            return _suite_memory[location_name], "ready"
    cached = _read_cached_suite(location_name)
    if cached is not None:
        with _suite_lock:
            _suite_memory[location_name] = cached
        return cached, "ready"
    with _suite_lock:
        if location_name in _failures and location_name not in _computing:
            return None, "failed"
        if location_name not in _computing:
            _computing.add(location_name)
            threading.Thread(
                target=_compute_in_background, args=(location_name,), daemon=True
            ).start()
    return None, "computing"


def _not_enough_data_fallback(indicator: dict[str, Any], location_name: str, region: str | None) -> dict[str, Any]:
    return {
        "indicator_id": indicator["id"],
        "location": location_name,
        "region": region,
        "years_tested": "unavailable",
        "n_years_possible": 0,
        "n_condition_met": 0,
        "n_hits": None,
        "hit_rate": None,
        "baseline_hit_rate": None,
        "ci_low": None,
        "ci_high": None,
        "p_value": None,
        "p_adjusted": None,
        "rain_threshold_mm": config.RAIN_DAY_THRESHOLD_MM,
        "window_used": "n/a",
        "config_json": {"status": "not enough data", "weather_source": "Cached / Unavailable"},
        "holdout_json": None,
        "period_splits_json": [],
        "data_provenance": "real",
        "is_cached": True,
        "run_at": None,
    }


def _indicator_summary(ind: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": ind["id"],
        "name": ind["name"],
        "category": ind["category"],
        "entry_kind": ind.get("entry_kind", "indicator"),
        "belief_text": ind["belief_text"],
        "region": ind.get("region"),
        "region_origin": ind["region_origin"],
        "source_type": ind.get("source_type"),
        "testable_from_archive": bool(ind.get("testable_from_archive")),
    }


def list_beliefs(query: str = "") -> list[dict[str, Any]]:
    """Search beliefs the way the prototype did (id, name, belief text, region)."""
    ensure_catalog()
    q = query.strip().lower()
    out = []
    for ind in fetch_indicators():
        if (
            not q
            or q in ind["id"].lower()
            or q in ind["name"].lower()
            or q in ind["belief_text"].lower()
            or q in (ind.get("region") or "").lower()
        ):
            out.append(_indicator_summary(ind))
    return out


def indicator_evidence(indicator_id: str, location_name: str) -> dict[str, Any] | None:
    """Evidence card for one belief at one reference location."""
    ensure_catalog()
    ind = next((i for i in fetch_indicators() if i["id"] == indicator_id), None)
    if ind is None:
        return None

    status = "ready"
    notice = None
    backtest: dict[str, Any] | None = None
    if ind.get("entry_kind") != "decision_rule" and ind.get("testable_from_archive"):
        suite, status = location_suite(location_name)
        coords = config.DEFAULT_LOCATIONS[location_name]
        if status == "ready" and suite is not None:
            res = suite.get(ind["id"])
            if res is not None:
                backtest = dict(res)
                backtest["is_cached"] = True
            else:
                backtest = _not_enough_data_fallback(ind, location_name, coords.get("region"))
        elif status == "failed":
            backtest = _not_enough_data_fallback(ind, location_name, coords.get("region"))
            notice = "Live weather run unavailable; no cached result found."

    card = format_indicator_card_data(ind, backtest)
    return {
        "status": status,
        "notice": notice,
        "location": location_name,
        "location_region": config.DEFAULT_LOCATIONS[location_name].get("region"),
        "card": card,
    }


def remedy_card(remedy_id: str) -> dict[str, Any] | None:
    ensure_catalog()
    rem = next((r for r in fetch_remedies() if r["id"] == remedy_id), None)
    if rem is None:
        return None
    return format_remedy_card_data(rem)


def list_remedies() -> list[dict[str, Any]]:
    ensure_catalog()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "region": r.get("region"),
            "source_type": r.get("source_type"),
        }
        for r in fetch_remedies()
    ]


def all_remedies() -> list[dict[str, Any]]:
    ensure_catalog()
    return fetch_remedies()


def overview() -> dict[str, Any]:
    ensure_catalog()
    indicators = fetch_indicators()
    return {
        "beliefs": len(indicators),
        "testable": sum(1 for i in indicators if i.get("testable_from_archive")),
        "remedies": len(fetch_remedies()),
        "sources": len(_fetch_sources()),
        "astro_backend": astro_backend(),
        "locations": [
            {
                "name": name,
                "region": config.DEFAULT_LOCATIONS[name].get("region"),
                "cached": _cache_file(name).exists(),
            }
            for name in config.COMPARE_LOCATION_NAMES
        ],
        "default_belief": "IND_ADRA_NEXT3",
        "params": {
            "rain_threshold_mm": config.RAIN_DAY_THRESHOLD_MM,
            "permutation_resamples": config.PERMUTATION_RESAMPLES,
            "random_seed": config.RANDOM_SEED,
            "holdout_years": config.HOLDOUT_YEARS,
            "min_condition_met": config.BASELINE_COMPARISON_YEARS_MIN,
        },
    }


def reference_tables() -> dict[str, Any]:
    ensure_catalog()
    return {
        "sources": _fetch_sources(),
        "biotic_counts": fetch_biotic_counts(),
        "nakshatra_dates": fetch_nakshatra_dates(),
        "astro_backend": astro_backend(),
    }
