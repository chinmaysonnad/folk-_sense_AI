"""Reliability statistics and seasonal baselines.

Everything here is deterministic arithmetic over stored outcomes. The LLM never
writes a reliability number.

Baselines come from measured archive weather for the same agro-climatic zone
and season: the fraction of historical windows in which the predicted event
occurred. This is what makes "hit rate" interpretable - a 60% hit rate is not
skill if rain occurs in 60% of windows anyway.
"""

from __future__ import annotations

import logging
import math
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..constants import (
    SEASON_LABELS,
    VERIFICATION_AWAITING_PEST,
    VERIFICATION_UNVERIFIABLE,
    VERIFICATION_VERIFIED,
    confidence_label,
    season_for,
)
from ..data.indicators import INDICATOR_BY_CODE
from ..data.regions import coords_for_region
from ..models import (
    BaselineCache,
    FolkObservation,
    ObservationStructure,
    Outcome,
    ReliabilitySummary,
)
from . import weather

logger = logging.getLogger("folksense.reliability")

BASELINE_TTL_DAYS = 7


def season_bounds(season: str, year: int) -> tuple[date, date]:
    if season == "kharif":
        return date(year, 6, 1), date(year, 10, 31)
    if season == "rabi":
        return date(year, 11, 1), date(year + 1, 3, 31)
    return date(year, 4, 1), date(year, 5, 31)


def _baseline_years(season: str, today: date) -> list[int]:
    # Use completed seasons only.
    if season == "kharif":
        return [today.year - 3, today.year - 2, today.year - 1]
    if season == "rabi":
        return [today.year - 4, today.year - 3, today.year - 2]
    return [today.year - 3, today.year - 2, today.year - 1]


def _cache_get(db: Session, key: str, ttl_days: int) -> dict | None:
    row = db.scalar(select(BaselineCache).where(BaselineCache.cache_key == key))
    if not row:
        return None
    computed = row.computed_at
    if computed.tzinfo is None:
        computed = computed.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) - computed > timedelta(days=ttl_days):
        return None
    return row.payload


def _cache_put(db: Session, key: str, payload: dict) -> None:
    row = db.scalar(select(BaselineCache).where(BaselineCache.cache_key == key))
    if row:
        row.payload = payload
        row.computed_at = datetime.now(timezone.utc)
    else:
        db.add(BaselineCache(cache_key=key, payload=payload))
    db.commit()


def _series_for_year(db: Session, region: str, season: str, year: int) -> dict | None:
    key = f"season_series:{region}:{season}:{year}"
    cached = _cache_get(db, key, ttl_days=30)
    if cached is not None:
        return cached.get("days") or None
    start, end = season_bounds(season, year)
    lat, lon = coords_for_region(region)
    try:
        series = weather.archive_series(lat, lon, start, end)
    except Exception as exc:  # noqa: BLE001 - baseline simply unavailable
        logger.info("baseline archive unavailable (%s %s %s): %s", region, season, year, exc)
        return None
    payload = {
        "days": {
            d.isoformat(): values for d, values in sorted(series.items())
        },
        "start": start.isoformat(),
        "end": end.isoformat(),
    }
    _cache_put(db, key, payload)
    return payload["days"]


def _metric_value(day_values: list[dict], metric: str) -> float | None:
    rains = [d.get("rainfall_mm") for d in day_values]
    if metric in ("rainfall_sum_mm", "rainfall_max_daily_mm"):
        if any(v is None for v in rains):
            return None
        if metric == "rainfall_sum_mm":
            return round(sum(float(v) for v in rains), 2)
        return round(max(float(v) for v in rains), 2)
    if metric == "temp_max_c":
        temps = [d.get("temp_max_c") for d in day_values]
        if any(t is None for t in temps):
            return None
        return round(max(float(t) for t in temps), 2)
    if metric == "temp_min_c":
        temps = [d.get("temp_min_c") for d in day_values]
        if any(t is None for t in temps):
            return None
        return round(min(float(t) for t in temps), 2)
    return None


def _compare(value: float, operator: str, threshold: float) -> bool:
    if operator == ">=":
        return value >= threshold
    if operator == ">":
        return value > threshold
    if operator == "<=":
        return value <= threshold
    if operator == "<":
        return value < threshold
    return abs(value - threshold) < 1e-9


def seasonal_baseline(db: Session, indicator_code: str, region: str, season: str) -> dict:
    """Climatological event frequency for this zone/season (cached)."""
    indicator = INDICATOR_BY_CODE.get(indicator_code)
    if indicator is None:
        return {"rate": None, "sample": 0, "description": "Unknown indicator - no baseline."}
    if indicator["metric"] == "verified_pest_pressure":
        return {
            "rate": None,
            "sample": 0,
            "description": "Pest claims are validated against verified pest records, not climatology.",
        }

    cache_key = f"baseline:{indicator_code}:{region}:{season}"
    cached = _cache_get(db, cache_key, ttl_days=BASELINE_TTL_DAYS)
    if cached is not None:
        return cached

    window_days = max(1, math.ceil(indicator["window_hours"] / 24))
    hits = 0
    total = 0
    years_used: list[int] = []
    for year in _baseline_years(season, date.today()):
        days = _series_for_year(db, region, season, year)
        if not days:
            continue
        years_used.append(year)
        keys = sorted(days.keys())
        for i in range(0, len(keys) - window_days + 1):
            chunk = [days[keys[j]] for j in range(i, i + window_days)]
            value = _metric_value(chunk, indicator["metric"])
            if value is None:
                continue
            total += 1
            if _compare(value, indicator["operator"], indicator["threshold"]):
                hits += 1

    rate = round(hits / total, 4) if total else None
    payload = {
        "rate": rate,
        "sample": total,
        "years": years_used,
        "window_days": window_days,
        "threshold": indicator["threshold"],
        "operator": indicator["operator"],
        "metric": indicator["metric"],
        "description": (
            f"{SEASON_LABELS.get(season, season)} in {region}: "
            f"{hits}/{total} historical {window_days}-day windows met the rule "
            f"({indicator['operator']} {indicator['threshold']})"
            if total
            else "No usable historical weather for this zone and season yet."
        ),
    }
    _cache_put(db, cache_key, payload)
    return payload


def recompute(
    db: Session,
    indicator_code: str,
    region: str,
    season: str,
    dataset: str = "farmer",
) -> ReliabilitySummary:
    rows = db.execute(
        select(Outcome, FolkObservation)
        .join(FolkObservation, Outcome.observation_id == FolkObservation.id)
        .where(
            Outcome.indicator_code == indicator_code,
            Outcome.region == region,
            Outcome.season == season,
            FolkObservation.source_kind == dataset,
        )
    ).all()

    correct = 0
    false_alarms = 0
    unverifiable = 0
    awaiting_pest = 0
    for outcome, _obs in rows:
        status = outcome.verification_status
        if status == VERIFICATION_UNVERIFIABLE:
            unverifiable += 1
        elif status == VERIFICATION_AWAITING_PEST:
            awaiting_pest += 1
        elif outcome.event_occurred is True:
            correct += 1
        elif outcome.event_occurred is False:
            false_alarms += 1

    sample = correct + false_alarms
    hit_rate = round(correct / sample, 4) if sample else None
    baseline = seasonal_baseline(db, indicator_code, region, season)
    baseline_rate = baseline.get("rate")
    skill = (
        round(hit_rate - baseline_rate, 4)
        if hit_rate is not None and baseline_rate is not None
        else None
    )

    summary = db.scalar(
        select(ReliabilitySummary).where(
            ReliabilitySummary.indicator_code == indicator_code,
            ReliabilitySummary.region == region,
            ReliabilitySummary.season == season,
            ReliabilitySummary.dataset == dataset,
        )
    )
    if summary is None:
        summary = ReliabilitySummary(
            indicator_code=indicator_code,
            region=region,
            season=season,
            dataset=dataset,
        )
        db.add(summary)

    summary.sample_size = sample
    summary.correct_predictions = correct
    summary.false_alarms = false_alarms
    summary.unverifiable_count = unverifiable
    summary.awaiting_pest_count = awaiting_pest
    summary.hit_rate = hit_rate
    summary.baseline_rate = baseline_rate
    summary.baseline_sample = int(baseline.get("sample") or 0)
    summary.baseline_window = str(baseline.get("description") or "")[:120]
    summary.skill_score = skill
    summary.confidence_label = confidence_label(sample, settings.min_sample_for_support)
    summary.computed_at = datetime.now(timezone.utc)
    db.commit()
    return summary


def recompute_for_outcome(db: Session, outcome: Outcome, dataset: str) -> ReliabilitySummary:
    return recompute(
        db,
        outcome.indicator_code,
        outcome.region,
        outcome.season,
        dataset=dataset,
    )


def ensure_region_stats(db: Session, region: str, season: str, dataset: str) -> None:
    for code in INDICATOR_BY_CODE:
        recompute(db, code, region, season, dataset=dataset)


def get_summary(
    db: Session, indicator_code: str, region: str, season: str, dataset: str
) -> ReliabilitySummary | None:
    return db.scalar(
        select(ReliabilitySummary).where(
            ReliabilitySummary.indicator_code == indicator_code,
            ReliabilitySummary.region == region,
            ReliabilitySummary.season == season,
            ReliabilitySummary.dataset == dataset,
        )
    )


def season_for_datetime(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return season_for(dt.date())


__all__ = [
    "recompute",
    "recompute_for_outcome",
    "seasonal_baseline",
    "ensure_region_stats",
    "get_summary",
    "season_for_datetime",
    "season_bounds",
    "VERIFICATION_VERIFIED",
]

# Referenced by routers for labelling.
OBSERVATION_STRUCTURE_MODEL = ObservationStructure
