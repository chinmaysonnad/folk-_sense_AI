"""Weather, analytics, alert and system endpoints."""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..config import settings
from ..constants import (
    CROP_STATUS_ACTIVE,
    EVAL_EVALUATED,
    EVAL_PENDING,
    SEASON_LABELS,
    SOURCE_KIND_DEMO,
    SOURCE_KIND_FARMER,
    season_for,
)
from ..data.indicators import INDICATOR_BY_CODE, METRIC_LABELS, METRIC_UNITS
from ..data.regions import resolve_location
from ..database import get_db
from ..models import (
    Account,
    AlertFeedback,
    AppMeta,
    Farm,
    FarmAlert,
    Farmer,
    FarmerCrop,
    FolkObservation,
    Outcome,
    PestRecord,
    ReliabilitySummary,
)
from ..schemas import FeedbackCreate, PestRecordCreate
from ..serializers import alert_dict, observation_dict, reliability_dict
from ..services import alerts, auth, reliability, speech, validation, weather
from ..worker import alert_cycle, evaluation_cycle, maintenance_cycle

logger = logging.getLogger("folksense.api")
router = APIRouter(tags=["insights"])


def _farmer(db: Session, farmer_id: str, account: Account) -> Farmer:
    farmer = db.get(Farmer, farmer_id)
    if farmer is None or farmer.account_id != account.id:
        raise HTTPException(status_code=404, detail="Farmer not found")
    return farmer


def _owned_alert(db: Session, account: Account, alert_id: str) -> FarmAlert:
    alert = db.get(FarmAlert, alert_id)
    owner = db.get(Farmer, alert.farmer_id) if alert is not None else None
    if alert is None or owner is None or owner.account_id != account.id:
        raise HTTPException(status_code=404, detail="Alert not found")
    return alert


def require_admin_actions() -> None:
    """Manual worker triggers are a local convenience, not a public endpoint."""
    if not settings.admin_actions_enabled:
        raise HTTPException(
            status_code=403,
            detail=(
                "Manual worker actions are disabled. The background worker still "
                "evaluates observations and refreshes alerts."
            ),
        )


def _coords_from_args(
    db: Session,
    account: Account,
    farmer_id: str | None,
    farm_id: str | None,
    lat: float | None,
    lon: float | None,
) -> tuple[float, float, str, dict]:
    if lat is not None and lon is not None:
        return lat, lon, "", resolve_location(lat, lon, None)
    if farm_id:
        farm = db.get(Farm, farm_id)
        if farm is None or farm.farmer.account_id != account.id:
            raise HTTPException(status_code=404, detail="Field not found")
        if farm.latitude is not None and farm.longitude is not None:
            loc = resolve_location(farm.latitude, farm.longitude, farm.region)
            loc["label"] = f"{farm.name or 'Field'} ({loc['latitude']:.4f}, {loc['longitude']:.4f})"
        else:
            farmer = farm.farmer
            loc = resolve_location(
                farmer.latitude, farmer.longitude, farm.region, farm.district or farmer.district
            )
        return loc["latitude"], loc["longitude"], farm.region, loc
    if farmer_id:
        farmer = _farmer(db, farmer_id, account)
        loc = resolve_location(farmer.latitude, farmer.longitude, farmer.region, farmer.district)
        return loc["latitude"], loc["longitude"], farmer.region, loc
    raise HTTPException(
        status_code=400, detail="Provide coordinates, a farm_id or a farmer_id"
    )


# ---------------------------------------------------------------- weather ---


@router.get("/api/weather/forecast")
def weather_forecast(
    days: int = Query(7, ge=1, le=16),
    farmer_id: str | None = None,
    farm_id: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    latitude, longitude, region, loc = _coords_from_args(
        db, account, farmer_id, farm_id, lat, lon
    )
    try:
        records, missing = weather.get_forecast(db, latitude, longitude, days=days)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=503,
            detail=f"Weather service unavailable: {exc}. Missing data is never treated as zero.",
        )
    summary = weather.summarize(records, days)
    if summary["forecast_days"]:
        # Keep an ensemble/model forecast visibly distinct from an official feed.
        provenance = (
            "model_forecast"
            if any("ensemble" in source for source in summary["sources"])
            else "official_forecast"
        )
    else:
        provenance = "historical_measurement"
    return {
        "location": {
            "latitude": latitude,
            "longitude": longitude,
            "region": region,
            "source": loc["source"],
            "label": loc["label"],
        },
        "days": days,
        "daily": [
            {
                "date": r.record_date.isoformat(),
                "rainfall_mm": r.rainfall_mm,
                "rainfall_probability": r.rainfall_probability,
                "temp_max_c": r.temp_max_c,
                "temp_min_c": r.temp_min_c,
                "humidity_mean": r.humidity_mean,
                "pressure_mean": r.pressure_mean,
                "is_forecast": r.is_forecast,
                "source": r.source,
            }
            for r in records
        ],
        "missing_days": [d.isoformat() for d in missing],
        "summary": summary,
        "provenance": provenance,
        "note": "Missing days are reported, not counted as zero rainfall.",
    }


@router.get("/api/weather/history")
def weather_history(
    start: date,
    end: date,
    farmer_id: str | None = None,
    farm_id: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    if end < start:
        raise HTTPException(status_code=400, detail="end must be after start")
    if (end - start).days > 400:
        raise HTTPException(status_code=400, detail="Range too large (max 400 days)")
    latitude, longitude, region, loc = _coords_from_args(
        db, account, farmer_id, farm_id, lat, lon
    )
    try:
        records, missing = weather.get_range(db, latitude, longitude, start, end)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"Weather service unavailable: {exc}")
    return {
        "location": {
            "latitude": latitude,
            "longitude": longitude,
            "region": region,
            "source": loc["source"],
            "label": loc["label"],
        },
        "start": start.isoformat(),
        "end": end.isoformat(),
        "daily": [
            {
                "date": r.record_date.isoformat(),
                "rainfall_mm": r.rainfall_mm,
                "temp_max_c": r.temp_max_c,
                "temp_min_c": r.temp_min_c,
                "is_forecast": r.is_forecast,
                "source": r.source,
            }
            for r in records
        ],
        "missing_days": [d.isoformat() for d in missing],
        "summary": weather.summarize(records, (end - start).days + 1),
    }


# -------------------------------------------------------------- analytics ---


def _summaries(
    db: Session, region: str, season: str, dataset: str, refresh: bool
) -> list[dict]:
    out = []
    for code in INDICATOR_BY_CODE:
        existing = reliability.get_summary(db, code, region, season, dataset)
        if refresh or existing is None:
            existing = reliability.recompute(db, code, region, season, dataset=dataset)
        out.append(reliability_dict(existing))
    return out


@router.get("/api/analytics/reliability")
def reliability_dashboard(
    farmer_id: str | None = None,
    region: str | None = None,
    season: str | None = None,
    refresh: bool = False,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    if farmer_id:
        region = _farmer(db, farmer_id, account).region
    if not region:
        raise HTTPException(status_code=400, detail="Provide farmer_id or region")
    season = season or season_for(date.today())

    farmer_stats = _summaries(db, region, season, SOURCE_KIND_FARMER, refresh)
    demo_stats = _summaries(db, region, season, SOURCE_KIND_DEMO, refresh)

    def usable(rows: list[dict]) -> list[dict]:
        return sorted(
            [r for r in rows if r["sample_size"] > 0],
            key=lambda r: (-(r["skill_score"] if r["skill_score"] is not None else -9), -r["sample_size"]),
        )

    demo_available = any(r["sample_size"] > 0 for r in demo_stats)
    baseline_source = next(
        (r["baseline_window"] for r in demo_stats + farmer_stats if r["baseline_window"]),
        "",
    )
    return {
        "region": region,
        "season": season,
        "season_label": SEASON_LABELS.get(season, season),
        "min_sample": settings.min_sample_for_support,
        "datasets": {
            "farmer": {
                "label": "Your recorded observations",
                "rows": farmer_stats,
                "with_data": usable(farmer_stats),
            },
            "demo_historical": {
                "label": "Historical demo set (clearly labelled)",
                "rows": demo_stats,
                "with_data": usable(demo_stats),
                "available": demo_available,
            },
        },
        "baseline_source": baseline_source or "Seasonal baseline computed from Open-Meteo archive weather",
        "caveats": [
            "Hit rate alone is not skill: compare it with the seasonal baseline for the same zone.",
            "Indicators are never called reliable on a small sample; sample size is shown everywhere.",
            "Missing weather data is excluded from the statistics, not counted as a miss.",
            "Pest claims count only against verified pest observations or official records.",
            "Official forecasts, measurements, farmer reports and AI interpretations stay separate.",
        ],
    }


@router.get("/api/analytics/indicators/{code}")
def indicator_detail(
    code: str,
    farmer_id: str | None = None,
    region: str | None = None,
    season: str | None = None,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    if code not in INDICATOR_BY_CODE:
        raise HTTPException(status_code=404, detail="Unknown indicator")
    if farmer_id:
        region = _farmer(db, farmer_id, account).region
    if not region:
        raise HTTPException(status_code=400, detail="Provide farmer_id or region")
    season = season or season_for(date.today())

    farmer_summary = reliability.recompute(db, code, region, season, dataset=SOURCE_KIND_FARMER)
    demo_summary = reliability.recompute(db, code, region, season, dataset=SOURCE_KIND_DEMO)
    baseline = reliability.seasonal_baseline(db, code, region, season)

    recent = db.execute(
        select(FolkObservation, Outcome)
        .join(Outcome, Outcome.observation_id == FolkObservation.id)
        .where(
            FolkObservation.farmer_id == farmer_id if farmer_id else True,
            Outcome.indicator_code == code,
            Outcome.region == region,
        )
        .order_by(FolkObservation.observed_at.desc())
        .limit(15)
    ).all()

    indicator = INDICATOR_BY_CODE[code]
    return {
        "indicator": {
            "code": code,
            "name": indicator["name"],
            "local_names": indicator["local_names"],
            "category": indicator["category"],
            "organism": indicator["organism"],
            "hypothesis": indicator["hypothesis"],
            "prediction_statement": indicator["prediction_statement"],
            "window_hours": indicator["window_hours"],
            "rule": {
                "metric": indicator["metric"],
                "metric_label": METRIC_LABELS.get(indicator["metric"], indicator["metric"]),
                "unit": METRIC_UNITS.get(indicator["metric"], ""),
                "operator": indicator["operator"],
                "threshold": indicator["threshold"],
            },
            "requires_pest_verification": indicator["requires_pest_verification"],
        },
        "region": region,
        "season": season,
        "farmer": reliability_dict(farmer_summary),
        "demo_historical": reliability_dict(demo_summary),
        "baseline": baseline,
        "recent_outcomes": [
            observation_dict(obs) for obs, _outcome in recent
        ],
    }


@router.get("/api/analytics/overview")
def overview(
    farmer_id: str,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    farmer = _farmer(db, farmer_id, account)
    crops = db.scalars(
        select(FarmerCrop)
        .options(selectinload(FarmerCrop.variety))
        .where(
            FarmerCrop.farmer_id == farmer.id, FarmerCrop.status == CROP_STATUS_ACTIVE
        )
    ).all()
    obs = db.scalars(
        select(FolkObservation).where(FolkObservation.farmer_id == farmer.id)
    ).all()
    farmer_obs = [o for o in obs if o.source_kind == SOURCE_KIND_FARMER]
    demo_obs = [o for o in obs if o.source_kind == SOURCE_KIND_DEMO]
    alert_rows = db.scalars(
        select(FarmAlert).where(FarmAlert.farmer_id == farmer.id)
    ).all()
    season = season_for(date.today())
    stats = db.scalars(
        select(ReliabilitySummary).where(
            ReliabilitySummary.region == farmer.region,
            ReliabilitySummary.season == season,
            ReliabilitySummary.dataset == SOURCE_KIND_FARMER,
            ReliabilitySummary.sample_size > 0,
        )
    ).all()
    total_correct = sum(s.correct_predictions for s in stats)
    total_scored = sum(s.sample_size for s in stats)
    return {
        "farmer_id": farmer.id,
        "region": farmer.region,
        "season": season,
        "active_crops": len(crops),
        "pending_observations": sum(
            1 for o in farmer_obs if o.evaluation_status == EVAL_PENDING
        ),
        "evaluated_observations": sum(
            1 for o in farmer_obs if o.evaluation_status == EVAL_EVALUATED
        ),
        "farmer_observations": len(farmer_obs),
        "demo_observations": len(demo_obs),
        "alerts_total": len(alert_rows),
        "alerts_unread": sum(1 for a in alert_rows if a.viewed_at is None),
        "overall_hit_rate": round(total_correct / total_scored, 4) if total_scored else None,
        "scored_observations": total_scored,
        "has_demo_dataset": len(demo_obs) > 0,
    }


# ----------------------------------------------------------------- alerts ---


@router.get("/api/farm/alerts")
def list_alerts(
    farmer_id: str = Query(...),
    refresh: bool = False,
    severity: str | None = None,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    farmer = _farmer(db, farmer_id, account)
    if refresh:
        alerts.refresh_alerts_for_farmer(db, farmer)
    stmt = (
        select(FarmAlert)
        .options(selectinload(FarmAlert.feedback))
        .where(FarmAlert.farmer_id == farmer.id)
        .order_by(FarmAlert.created_at.desc())
        .limit(100)
    )
    if severity:
        stmt = stmt.where(FarmAlert.severity == severity)
    rows = db.scalars(stmt).all()
    crops = {
        c.id: c
        for c in db.scalars(
            select(FarmerCrop)
            .options(selectinload(FarmerCrop.variety))
            .where(FarmerCrop.farmer_id == farmer.id)
        ).all()
    }
    payload = []
    for alert in rows:
        data = alert_dict(alert)
        crop = crops.get(alert.crop_id or "")
        data["crop_name"] = crop.variety.crop_name if crop and crop.variety else ""
        data["crop_variety"] = crop.variety.variety if crop and crop.variety else ""
        payload.append(data)
    return {
        "alerts": payload,
        "unread": sum(1 for a in rows if a.viewed_at is None),
        "by_severity": {
            "high": sum(1 for a in rows if a.severity == "high"),
            "medium": sum(1 for a in rows if a.severity == "medium"),
            "low": sum(1 for a in rows if a.severity == "low"),
        },
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "legend": {
            "official_forecast": "Official weather forecast (primary source for weather alerts)",
            "model_forecast": "Model/ensemble forecast (primary source, with spread)",
            "historical_measurement": "Measured historical records",
            "folk_evidence": "Folk indicator evidence (supporting context only)",
        },
    }


@router.post("/api/farm/alerts/refresh")
def refresh_alerts(
    farmer_id: str = Query(...),
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    farmer = _farmer(db, farmer_id, account)
    created = alerts.refresh_alerts_for_farmer(db, farmer)
    return {
        "refreshed": len(created),
        "alert_ids": [a.id for a in created],
        "ran_at": datetime.now(timezone.utc).isoformat(),
    }


@router.post("/api/farm/alerts/{alert_id}/view")
def mark_viewed(
    alert_id: str,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    alert = _owned_alert(db, account, alert_id)
    if alert.viewed_at is None:
        alert.viewed_at = datetime.now(timezone.utc)
        db.commit()
    return {"alert": alert_dict(alert)}


@router.post("/api/farm/alerts/{alert_id}/feedback", status_code=201)
def alert_feedback(
    alert_id: str,
    payload: FeedbackCreate,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    alert = _owned_alert(db, account, alert_id)
    feedback = AlertFeedback(
        alert_id=alert.id,
        farmer_id=alert.farmer_id,
        useful=payload.useful,
        field_report=payload.field_report,
        verified_outcome=payload.verified_outcome,
    )
    db.add(feedback)
    db.commit()
    db.refresh(feedback)

    verified_note = ""
    obs_id = getattr(payload, "observation_id", None)
    if obs_id and payload.verified_outcome in ("event_occurred", "no_event"):
        obs = db.get(FolkObservation, obs_id)
        if obs and obs.outcome:
            validation.apply_farmer_verification(
                db,
                obs.outcome,
                occurred=payload.verified_outcome == "event_occurred",
                note=payload.field_report or "Verified by farmer from alert feedback",
            )
            verified_note = "Linked observation outcome updated from your report."

    db.refresh(alert)
    return {
        "feedback": {
            "id": feedback.id,
            "useful": feedback.useful,
            "field_report": feedback.field_report,
            "verified_outcome": feedback.verified_outcome,
            "created_at": feedback.created_at.isoformat(),
        },
        "alert": alert_dict(alert),
        "note": verified_note or "Feedback stored as a new record.",
    }


# ----------------------------------------------------------------- pests ----


@router.post("/api/pests", status_code=201)
def create_pest_record(
    payload: PestRecordCreate,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    region = ""
    if payload.farmer_id:
        region = _farmer(db, payload.farmer_id, account).region
    elif payload.farm_id:
        farm = db.get(Farm, payload.farm_id)
        if farm is None or farm.farmer.account_id != account.id:
            raise HTTPException(status_code=404, detail="Field not found")
        region = farm.region
    record = PestRecord(
        farmer_id=payload.farmer_id,
        farm_id=payload.farm_id,
        crop_key=payload.crop_key,
        pest_name=payload.pest_name,
        severity=payload.severity,
        region=region,
        observed_on=payload.observed_on,
        verified=payload.verified,
        source=payload.source,
        verification_note=payload.verification_note,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return {
        "pest_record": {
            "id": record.id,
            "pest_name": record.pest_name,
            "severity": record.severity,
            "crop_key": record.crop_key,
            "region": record.region,
            "observed_on": record.observed_on.isoformat(),
            "verified": record.verified,
            "source": record.source,
        },
        "note": (
            "Pest claims are only scored against verified records like this one."
            if record.verified
            else "Unverified record stored; it will not be used to score pest claims."
        ),
    }


@router.get("/api/pests")
def list_pest_records(
    farmer_id: str | None = None,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(PestRecord).order_by(PestRecord.observed_on.desc()).limit(100)
    if farmer_id:
        # Only this farmer's own records and the verified records for their zone.
        region = _farmer(db, farmer_id, account).region
        stmt = stmt.where(PestRecord.region == region)
    rows = db.scalars(stmt).all()
    return {
        "pest_records": [
            {
                "id": r.id,
                "pest_name": r.pest_name,
                "severity": r.severity,
                "crop_key": r.crop_key,
                "region": r.region,
                "observed_on": r.observed_on.isoformat(),
                "verified": r.verified,
                "source": r.source,
                "verification_note": r.verification_note,
            }
            for r in rows
        ]
    }


# ----------------------------------------------------------------- system ---


@router.get("/api/health")
def health(db: Session = Depends(get_db)) -> dict:
    try:
        db.execute(select(1))
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "database": "ok" if db_ok else "error",
        "app": settings.app_name,
        "ai_provider": settings.ai_provider,
        "speech_provider": "configured" if speech.provider_configured() else "browser/typed",
    }


@router.get("/api/system/status")
def system_status(db: Session = Depends(get_db)) -> dict:
    def count(model) -> int:
        return len(db.scalars(select(model.id)).all())

    meta_rows = db.scalars(select(AppMeta)).all()
    meta = {row.key: row.value for row in meta_rows}
    last_eval = meta.get("last_evaluation_run")
    last_alert = meta.get("last_alert_run")
    return {
        "app": settings.app_name,
        "database": "postgresql" if settings.is_postgres else "sqlite",
        "counts": {
            "farmers": count(Farmer),
            "farms": count(Farm),
            "crops": count(FarmerCrop),
            "observations": count(FolkObservation),
            "outcomes": count(Outcome),
            "alerts": count(FarmAlert),
            "pest_records": count(PestRecord),
        },
        "providers": {
            "ai_interpretation": settings.ai_provider,
            "speech": "openai" if speech.provider_configured() else "browser/typed",
            "weather": {
                "forecast": settings.open_meteo_forecast_url,
                "ensemble_fallback": settings.open_meteo_ensemble_url,
                "archive": settings.open_meteo_archive_url,
            },
        },
        "worker": {
            "enabled": settings.worker_enabled,
            "evaluation_interval_minutes": settings.evaluation_interval_minutes,
            "alert_interval_minutes": settings.alert_interval_minutes,
            "last_evaluation_run": last_eval,
            "last_alert_run": last_alert,
            "last_maintenance_run": meta.get("last_maintenance_run"),
        },
        "demo_dataset": {
            "loaded_at": meta.get("demo_dataset_loaded_at"),
            "tag": meta.get("demo_dataset_loaded_at") and "demo_v1",
        },
        "safeguards": {
            "min_sample_for_support": settings.min_sample_for_support,
            "missing_weather_is_not_zero": True,
            "farmer_confirmation_required": True,
        },
    }


@router.post("/api/admin/run-evaluation", dependencies=[Depends(require_admin_actions)])
def run_evaluation(db: Session = Depends(get_db)) -> dict:
    return evaluation_cycle(db)


@router.post("/api/admin/run-alerts", dependencies=[Depends(require_admin_actions)])
def run_alerts(db: Session = Depends(get_db)) -> dict:
    return alert_cycle(db)


@router.post("/api/admin/run-maintenance", dependencies=[Depends(require_admin_actions)])
def run_maintenance(db: Session = Depends(get_db)) -> dict:
    return maintenance_cycle(db)


@router.post(
    "/api/admin/evaluate/{observation_id}",
    dependencies=[Depends(require_admin_actions)],
)
def admin_evaluate(observation_id: str, db: Session = Depends(get_db)) -> dict:
    obs = db.scalar(
        select(FolkObservation)
        .options(selectinload(FolkObservation.structure))
        .where(FolkObservation.id == observation_id)
    )
    if obs is None:
        raise HTTPException(status_code=404, detail="Observation not found")
    validation.evaluate_observation(db, obs)
    db.refresh(obs)
    return {"observation": observation_dict(obs)}
