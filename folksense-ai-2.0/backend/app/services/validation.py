"""Validation Engine (deterministic).

Compares a confirmed observation's checkable prediction with measured weather
(or verified pest records) for the prediction window, records the outcome,
data source and evaluation time, and triggers a reliability recomputation.

Rules that keep the system honest:
  * a day with no weather data is missing, never zero;
  * if any day in the window is missing, the outcome is `unverifiable`, is
    excluded from hit-rate arithmetic and is retried later;
  * pest claims need a verified pest record before they are evaluated.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..constants import (
    EVAL_AWAITING_PEST,
    EVAL_EVALUATED,
    EVAL_PENDING,
    EVAL_UNVERIFIABLE,
    SOURCE_KIND_FARMER,
    VERIFICATION_AWAITING_PEST,
    VERIFICATION_UNVERIFIABLE,
    VERIFICATION_VERIFIED,
    season_for,
)
from ..data.indicators import METRIC_PEST_PRESSURE
from ..data.regions import coords_for
from ..models import FolkObservation, Outcome, PestRecord
from . import reliability, weather

logger = logging.getLogger("folksense.validation")

FARMER_VERIFIED = "farmer_verified"


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _coords(obs: FolkObservation) -> tuple[float, float]:
    if obs.latitude is not None and obs.longitude is not None:
        return float(obs.latitude), float(obs.longitude)
    farm = obs.farm
    if farm is not None and farm.latitude is not None and farm.longitude is not None:
        return float(farm.latitude), float(farm.longitude)
    return coords_for(None, None, obs.region, obs.district)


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


def _crop_key_for(obs: FolkObservation) -> str:
    crop = getattr(obs, "crop", None)
    if crop is None and obs.crop_id:
        return ""
    if crop is not None and crop.variety is not None:
        return crop.variety.crop_key
    return ""


def _verified_pest_records(
    db: Session, obs: FolkObservation, start: date, end: date
) -> list[PestRecord]:
    crop_key = _crop_key_for(obs)
    stmt = select(PestRecord).where(
        PestRecord.verified.is_(True),
        PestRecord.observed_on >= start,
        PestRecord.observed_on <= end,
    )
    candidates = db.scalars(stmt).all()
    matched: list[PestRecord] = []
    for rec in candidates:
        if rec.region and obs.region and rec.region != obs.region:
            continue
        if rec.farmer_id and rec.farmer_id != obs.farmer_id:
            # Records from other farmers are fine when the region matches.
            if rec.region != obs.region:
                continue
        if crop_key and rec.crop_key and rec.crop_key != crop_key:
            continue
        matched.append(rec)
    return matched


def evaluate_observation(
    db: Session, obs: FolkObservation, *, allow_network: bool = True
) -> Outcome | None:
    """Evaluate one confirmed observation and persist its Outcome."""
    structure = obs.structure
    if structure is None:
        return None

    start_dt = _as_utc(obs.observed_at)
    window_end = start_dt + timedelta(hours=structure.prediction_window_hours)
    start_date = start_dt.date()
    end_date = window_end.date()
    expected_days = (end_date - start_date).days + 1
    season = season_for(start_date)

    existing = db.scalar(select(Outcome).where(Outcome.observation_id == obs.id))
    outcome = existing or Outcome(observation_id=obs.id)
    outcome.indicator_code = structure.indicator_code
    outcome.metric = structure.expected_metric
    outcome.operator = structure.expected_operator
    outcome.threshold = structure.expected_threshold
    outcome.window_start = start_dt
    outcome.window_end = window_end
    outcome.region = obs.region
    outcome.season = season
    outcome.evaluated_at = datetime.now(timezone.utc)
    outcome.days_expected = expected_days

    # --- Pest claims: only verified pest records can settle them -----------
    if structure.requires_pest_verification or structure.expected_metric == METRIC_PEST_PRESSURE:
        pest_rows = _verified_pest_records(db, obs, start_date, end_date)
        outcome.days_observed = 0
        if pest_rows:
            outcome.event_occurred = True
            outcome.measured_value = float(len(pest_rows))
            outcome.verification_status = VERIFICATION_VERIFIED
            outcome.data_source = "verified_pest_records"
            names = ", ".join(sorted({p.pest_name for p in pest_rows}))[:200]
            outcome.source_detail = f"{len(pest_rows)} verified pest record(s): {names}"
            outcome.missing_reason = ""
            obs.evaluation_status = EVAL_EVALUATED
        else:
            outcome.event_occurred = None
            outcome.measured_value = None
            outcome.verification_status = VERIFICATION_AWAITING_PEST
            outcome.data_source = "verified_pest_records"
            outcome.source_detail = ""
            outcome.missing_reason = (
                "No verified pest observation or official pest record for this "
                "crop and window yet - pest claims are not scored without one."
            )
            obs.evaluation_status = EVAL_AWAITING_PEST
        db.add(outcome)
        db.commit()
        reliability.recompute_for_outcome(db, outcome, dataset=obs.source_kind)
        return outcome

    # --- Weather-based claims: need every day in the window ----------------
    lat, lon = _coords(obs)
    try:
        records, missing = weather.get_range(
            db, lat, lon, start_date, end_date, allow_network=allow_network
        )
    except Exception as exc:  # noqa: BLE001 - network failure is not zero rain
        logger.warning("weather unavailable for observation %s: %s", obs.id, exc)
        records, missing = [], [start_date + timedelta(days=i) for i in range(expected_days)]

    # Only measured observations may settle a prediction. A forecast row for the
    # same day is NOT a measurement, so it counts as missing until the archive
    # fills in - otherwise a forecast would be validated against itself.
    measured = [
        r for r in records if not r.is_forecast and r.rainfall_mm is not None
    ]
    measured_days = {r.record_date for r in measured}
    missing_measured = [
        r.record_date
        for r in records
        if r.record_date not in measured_days
    ]
    if not missing_measured:
        # Dates with no record at all (not even a cached forecast row).
        covered = {r.record_date for r in records}
        missing_measured = [
            start_date + timedelta(days=i)
            for i in range(expected_days)
            if start_date + timedelta(days=i) not in covered
        ]
    missing = sorted(set(missing_measured))

    summary = weather.summarize(measured, expected_days)
    outcome.days_observed = summary["days_observed"]

    if missing or not summary["complete"]:
        missing_labels = ", ".join(d.isoformat() for d in missing[:6])
        outcome.event_occurred = None
        outcome.measured_value = None
        outcome.verification_status = VERIFICATION_UNVERIFIABLE
        outcome.data_source = ",".join(summary["sources"]) or "open-meteo"
        outcome.source_detail = ""
        outcome.missing_reason = (
            f"Measured weather missing for {len(missing)} of {expected_days} day(s)"
            + (f" ({missing_labels})" if missing_labels else "")
            + ". Missing days are not treated as zero rainfall, and forecasts are not "
            "used as measurements; the worker retries once the archive catches up."
        )
        obs.evaluation_status = EVAL_UNVERIFIABLE
        db.add(outcome)
        db.commit()
        reliability.recompute_for_outcome(db, outcome, dataset=obs.source_kind)
        return outcome

    if structure.expected_metric == "rainfall_max_daily_mm":
        value = summary["rainfall_max_day"]
    elif structure.expected_metric == "temp_max_c":
        value = summary["temp_max"]
    elif structure.expected_metric == "temp_min_c":
        value = summary["temp_min"]
    else:
        value = summary["rainfall_sum"]

    if value is None:
        outcome.event_occurred = None
        outcome.verification_status = VERIFICATION_UNVERIFIABLE
        outcome.missing_reason = "Measured value unavailable after retrieval."
        obs.evaluation_status = EVAL_UNVERIFIABLE
        db.add(outcome)
        db.commit()
        reliability.recompute_for_outcome(db, outcome, dataset=obs.source_kind)
        return outcome

    occurred = _compare(float(value), structure.expected_operator, structure.expected_threshold)
    outcome.measured_value = round(float(value), 2)
    outcome.event_occurred = occurred
    outcome.verification_status = VERIFICATION_VERIFIED
    outcome.data_source = ",".join(summary["sources"]) or "open-meteo"
    outcome.source_detail = (
        f"Measured {outcome.metric} over {expected_days} day(s): "
        f"{outcome.measured_value} {('mm' if 'rainfall' in outcome.metric else 'C')}"
    )
    outcome.missing_reason = ""
    obs.evaluation_status = EVAL_EVALUATED
    db.add(outcome)
    db.commit()
    reliability.recompute_for_outcome(db, outcome, dataset=obs.source_kind)
    return outcome


def due_observations(db: Session, limit: int = 200) -> list[FolkObservation]:
    now = datetime.now(timezone.utc)
    rows = db.scalars(
        select(FolkObservation).where(FolkObservation.evaluation_status == EVAL_PENDING)
    ).all()
    due: list[FolkObservation] = []
    for obs in rows:
        due_at = obs.evaluation_due_at
        if due_at is None:
            due.append(obs)
            continue
        if due_at.tzinfo is None:
            due_at = due_at.replace(tzinfo=timezone.utc)
        if due_at <= now:
            due.append(obs)
        if len(due) >= limit:
            break
    return due[:limit]


def retry_unverifiable(db: Session, older_than_hours: int = 6, limit: int = 50) -> int:
    """Retry outcomes whose weather gap may have been filled by the archive."""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=older_than_hours)
    rows = db.execute(
        select(Outcome, FolkObservation)
        .join(FolkObservation, Outcome.observation_id == FolkObservation.id)
        .where(Outcome.verification_status == VERIFICATION_UNVERIFIABLE)
        .where(FolkObservation.source_kind == SOURCE_KIND_FARMER)
    ).all()
    retried = 0
    for outcome, obs in rows:
        evaluated = outcome.evaluated_at
        if evaluated.tzinfo is None:
            evaluated = evaluated.replace(tzinfo=timezone.utc)
        if evaluated > cutoff:
            continue
        obs.evaluation_status = EVAL_PENDING
        db.commit()
        evaluate_observation(db, obs)
        retried += 1
        if retried >= limit:
            break
    return retried


def apply_farmer_verification(
    db: Session, outcome: Outcome, occurred: bool, note: str = ""
) -> Outcome:
    outcome.event_occurred = occurred
    outcome.verification_status = FARMER_VERIFIED
    outcome.data_source = "farmer_field_report"
    if note:
        outcome.source_detail = note[:300]
    db.commit()
    obs = db.get(FolkObservation, outcome.observation_id)
    dataset = obs.source_kind if obs else SOURCE_KIND_FARMER
    reliability.recompute_for_outcome(db, outcome, dataset=dataset)
    return outcome


def create_pending(obs: FolkObservation) -> None:
    obs.evaluation_status = EVAL_PENDING
