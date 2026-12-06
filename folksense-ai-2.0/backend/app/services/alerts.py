"""Alert Engine + Unified Farm Intelligence.

Combines, per active crop: estimated stage and harvest window, the official
forecast for the field, verified pest records and validated folk-indicator
evidence. An alert is created only when a configured rule is met, and the
official/model forecast is always labelled separately from folk evidence.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..constants import (
    ALERT_DRY_SPELL,
    ALERT_FLOWERING_RAIN,
    ALERT_FLOWERING_WATCH,
    ALERT_HARVEST_RAIN,
    ALERT_HARVEST_WATCH,
    ALERT_HEAT_STRESS,
    ALERT_PEST_WATCH,
    ALERT_STAGE_ACTION,
    SEVERITY_HIGH,
    SEVERITY_LOW,
    SEVERITY_MEDIUM,
    SOURCE_FOLK_EVIDENCE,
    SOURCE_HISTORICAL_MEASUREMENT,
    SOURCE_MODEL_FORECAST,
    SOURCE_OFFICIAL_FORECAST,
    CROP_STATUS_ACTIVE,
)
from ..data.indicators import INDICATOR_BY_CODE
from ..data.regions import coords_for
from ..models import Farmer, FarmerCrop, FarmAlert, PestRecord, ReliabilitySummary, WeatherRecord
from . import crop_lifecycle, reliability, weather

logger = logging.getLogger("folksense.alerts")

RAIN_HARVEST_MM = 10.0
RAIN_FLOWERING_MM = 15.0
HEAT_THRESHOLD_C = 36.0
DRY_SPELL_MM = 1.0
PEST_LOOKBACK_DAYS = 14


def _midnight(d: date) -> datetime:
    return datetime.combine(d, time(0, 0), tzinfo=timezone.utc)


def _stage_flags(stage_name: str) -> dict[str, bool]:
    n = (stage_name or "").lower()
    return {
        "flowering": any(k in n for k in ("flower", "blossom", "silking", "tasselling", "inflorescence", "shooting")),
        "grain_fill": any(k in n for k in ("grain", "fruit", "pod", "boll", "berry", "nut", "bunch")),
        "harvest": any(
            k in n
            for k in ("harvest", "maturity", "picking", "ripening", "dent", "ripening and harvest")
        ),
    }


def _folk_evidence(db: Session, farmer: Farmer, crop_key: str) -> list[dict]:
    """Validated local folk indicators for this zone/season (context only)."""
    season = reliability.season_for_datetime(datetime.now(timezone.utc))
    rows = db.scalars(
        select(ReliabilitySummary).where(
            ReliabilitySummary.region == farmer.region,
            ReliabilitySummary.season == season,
            ReliabilitySummary.dataset == "farmer",
        )
    ).all()
    if not rows:
        # Only season-scoped evidence matters; fall back to the latest computed.
        rows = db.scalars(
            select(ReliabilitySummary).where(
                ReliabilitySummary.region == farmer.region,
                ReliabilitySummary.dataset == "farmer",
            )
        ).all()

    evidence: list[dict] = []
    for row in rows:
        indicator = INDICATOR_BY_CODE.get(row.indicator_code)
        if indicator is None or indicator["category"] != "weather":
            continue
        usable = (
            row.sample_size >= settings.min_sample_for_support
            and row.hit_rate is not None
            and row.baseline_rate is not None
            and (row.skill_score or 0) > 0
        )
        evidence.append(
            {
                "indicator_code": row.indicator_code,
                "indicator_name": indicator["name"],
                "local_names": indicator["local_names"],
                "sample_size": row.sample_size,
                "hit_rate": row.hit_rate,
                "baseline_rate": row.baseline_rate,
                "skill_score": row.skill_score,
                "confidence_label": row.confidence_label,
                "season": row.season,
                "region": row.region,
                "usable_as_context": usable,
                "status": "supporting_context_only",
                "claim": indicator["prediction_statement"],
                "note": (
                    "Validated local indicator - supporting context only, never a "
                    "substitute for the official forecast."
                    if usable
                    else "Insufficient or unskilled evidence - shown for transparency only."
                ),
            }
        )
    evidence.sort(key=lambda e: (-(e["skill_score"] or -9), -e["sample_size"]))
    return evidence[:4]


def _forecast_context(
    db: Session, farmer: Farmer, farm, *, days: int = 6
) -> dict:
    # Field GPS first, then the farmer's saved GPS, then their district.
    if farm is not None and farm.latitude is not None and farm.longitude is not None:
        lat, lon = float(farm.latitude), float(farm.longitude)
    else:
        lat, lon = coords_for(
            farmer.latitude,
            farmer.longitude,
            farmer.region,
            (farm.district if farm else "") or farmer.district,
        )
    try:
        records, missing = weather.get_forecast(db, lat, lon, days=days)
    except Exception as exc:  # noqa: BLE001
        logger.warning("forecast unavailable for farm %s: %s", getattr(farm, "id", None), exc)
        return {
            "available": False,
            "records": [],
            "missing_days": [],
            "rain_3d": None,
            "rain_5d": None,
            "temp_max_3d": None,
            "probability_3d": None,
            "source": None,
            "error": str(exc)[:200],
        }

    rows = [r for r in records]
    first3 = rows[:3]
    first5 = rows[:5]
    rain3 = (
        round(sum(float(r.rainfall_mm) for r in first3), 2)
        if len(first3) == 3 and all(r.rainfall_mm is not None for r in first3)
        else None
    )
    rain5 = (
        round(sum(float(r.rainfall_mm) for r in first5), 2)
        if len(first5) == 5 and all(r.rainfall_mm is not None for r in first5)
        else None
    )
    temps = [r.temp_max_c for r in first3 if r.temp_max_c is not None]
    probs = [r.rainfall_probability for r in first3 if r.rainfall_probability is not None]
    probs5 = [r.rainfall_probability for r in first5 if r.rainfall_probability is not None]
    sources = sorted({r.source for r in rows})
    return {
        "available": bool(rows),
        "records": [
            {
                "date": r.record_date.isoformat(),
                "rainfall_mm": r.rainfall_mm,
                "rainfall_probability": r.rainfall_probability,
                "temp_max_c": r.temp_max_c,
                "temp_min_c": r.temp_min_c,
                "is_forecast": r.is_forecast,
                "source": r.source,
            }
            for r in rows
        ],
        "missing_days": [d.isoformat() for d in missing],
        "rain_3d": rain3,
        "rain_5d": rain5,
        "temp_max_3d": round(max(temps), 1) if temps else None,
        "probability_3d": round(max(probs), 1) if probs else None,
        "probability_5d": round(max(probs5), 1) if probs5 else None,
        "source": sources[0] if sources else None,
        "sources": sources,
    }


def _forecast_source_label(context: dict) -> str:
    src = (context.get("source") or "").lower()
    if "ensemble" in src:
        return SOURCE_MODEL_FORECAST
    return SOURCE_OFFICIAL_FORECAST


def _uncertainty_label(context: dict) -> str:
    source = _forecast_source_label(context)
    lead = "next 3 days"
    if source == SOURCE_MODEL_FORECAST:
        return f"Model-based forecast (ensemble), {lead}. Forecast values change with each model run."
    return f"Official forecast feed, {lead}. Forecast values change with each model run."


def _upsert_alert(db: Session, spec: dict) -> FarmAlert:
    window_start = spec["window_start"]
    existing = db.scalar(
        select(FarmAlert).where(
            FarmAlert.crop_id == spec["crop_id"],
            FarmAlert.alert_type == spec["alert_type"],
            FarmAlert.window_start == window_start,
        )
    )
    if existing:
        existing.severity = spec["severity"]
        existing.title = spec["title"]
        existing.reason = spec["reason"]
        existing.primary_source = spec["primary_source"]
        existing.secondary_sources = spec["secondary_sources"]
        existing.window_end = spec["window_end"]
        existing.uncertainty_label = spec["uncertainty_label"]
        existing.evidence = spec["evidence"]
        existing.updated_at = datetime.now(timezone.utc)
        db.commit()
        return existing
    alert = FarmAlert(**spec)
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


def _pest_context(db: Session, farmer: Farmer, crop_key: str) -> list[dict]:
    since = date.today() - timedelta(days=PEST_LOOKBACK_DAYS)
    rows = db.scalars(
        select(PestRecord).where(
            PestRecord.verified.is_(True),
            PestRecord.observed_on >= since,
            PestRecord.observed_on <= date.today(),
        )
    ).all()
    out = []
    for rec in rows:
        if rec.region and farmer.region and rec.region != farmer.region:
            continue
        if crop_key and rec.crop_key and rec.crop_key != crop_key:
            continue
        out.append(
            {
                "pest_name": rec.pest_name,
                "severity": rec.severity,
                "observed_on": rec.observed_on.isoformat(),
                "source": rec.source,
                "verified": rec.verified,
                "region": rec.region,
            }
        )
    return out[:3]


def build_crop_alerts(
    db: Session, farmer: Farmer, crop: FarmerCrop, *, allow_network: bool = True
) -> list[FarmAlert]:
    variety = crop.variety
    if variety is None:
        return []
    timeline = crop_lifecycle.build_timeline(crop, variety)
    stage = timeline.get("current_stage") or {}
    stage_name = stage.get("name", "")
    flags = _stage_flags(stage_name)
    near_harvest = timeline["nearing_harvest"] or timeline["harvest_window"]["in_window"] or timeline["past_harvest"]
    context = _forecast_context(db, farmer, crop.farm)
    folk = _folk_evidence(db, farmer, variety.crop_key)
    pests = _pest_context(db, farmer, variety.crop_key)
    forecast_source = _forecast_source_label(context)

    secondary: list[dict] = []
    for item in folk:
        entry = dict(item)
        entry["source"] = SOURCE_FOLK_EVIDENCE
        secondary.append(entry)

    today = date.today()
    window_start = _midnight(today)
    specs: list[dict] = []
    base_evidence = {
        "crop_key": variety.crop_key,
        "crop_name": variety.crop_name,
        "variety": variety.variety,
        "field": crop.farm.name if crop.farm else "",
        "stage": stage_name,
        "stage_note": stage.get("sensitivity_note", ""),
        "stage_window": {
            "start": stage.get("start_date"),
            "end": stage.get("end_date"),
        },
        "harvest_window": timeline["harvest_window"],
        "days_since_sowing": timeline["days_since_sowing"],
        "forecast": {
            "rain_3d_mm": context.get("rain_3d"),
            "rain_5d_mm": context.get("rain_5d"),
            "temp_max_3d_c": context.get("temp_max_3d"),
            "rain_probability_3d": context.get("probability_3d"),
            "rain_probability_5d": context.get("probability_5d"),
            "daily": context.get("records", [])[:5],
            "missing_days": context.get("missing_days", []),
            "source": context.get("source"),
        },
        "folk_evidence": secondary,
        "verified_pest_records": pests,
        "usable_forecast": context.get("available") and not context.get("missing_days"),
    }

    # 1. Rain during the harvest window / at maturity ---------------------
    if (
        (near_harvest or flags["harvest"])
        and context.get("rain_3d") is not None
        and context["rain_3d"] >= RAIN_HARVEST_MM
    ):
        specs.append(
            {
                "farmer_id": farmer.id,
                "crop_id": crop.id,
                "farm_id": crop.farm_id,
                "alert_type": ALERT_HARVEST_RAIN,
                "severity": SEVERITY_HIGH,
                "title": f"Rain forecast during harvest window - {variety.crop_name}",
                "reason": (
                    f"{context['rain_3d']:.1f} mm rain is forecast over the next 3 days while "
                    f"this {variety.variety} crop is at '{stage_name}' with an estimated harvest "
                    f"window of {timeline['harvest_window']['start']} to "
                    f"{timeline['harvest_window']['end']}. Consider advancing harvest, covering "
                    f"produce and protecting drying grain."
                ),
                "primary_source": forecast_source,
                "secondary_sources": secondary,
                "window_start": window_start,
                "window_end": _midnight(today + timedelta(days=3)),
                "uncertainty_label": _uncertainty_label(context),
                "evidence": base_evidence,
            }
        )

    # 1b. Watch: meaningful rain probability during the harvest window ----
    if (
        (near_harvest or flags["harvest"])
        and context.get("probability_5d") is not None
        and context["probability_5d"] >= 50
        and (context.get("rain_5d") or 0) >= 1
        and (context.get("rain_3d") or 0) < RAIN_HARVEST_MM
    ):
        specs.append(
            {
                "farmer_id": farmer.id,
                "crop_id": crop.id,
                "farm_id": crop.farm_id,
                "alert_type": ALERT_HARVEST_WATCH,
                "severity": SEVERITY_MEDIUM,
                "title": f"Harvest-period rain watch - {variety.crop_name}",
                "reason": (
                    f"There is a {context['probability_5d']:.0f}% chance of rain in the next 5 days "
                    f"({(context.get('rain_5d') or 0):.1f} mm expected) while the crop is in its "
                    f"harvest window. Amounts are currently small, so this is a watch rather than a "
                    f"high-severity warning: keep drying space ready and check the forecast again "
                    f"before cutting."
                ),
                "primary_source": forecast_source,
                "secondary_sources": secondary,
                "window_start": window_start,
                "window_end": _midnight(today + timedelta(days=5)),
                "uncertainty_label": _uncertainty_label(context),
                "evidence": base_evidence,
            }
        )

    # 1c. Watch: rain probability during flowering -------------------------
    if (
        flags["flowering"]
        and context.get("probability_5d") is not None
        and context["probability_5d"] >= 50
        and (context.get("rain_5d") or 0) >= 1
        and (context.get("rain_3d") or 0) < RAIN_FLOWERING_MM
    ):
        specs.append(
            {
                "farmer_id": farmer.id,
                "crop_id": crop.id,
                "farm_id": crop.farm_id,
                "alert_type": ALERT_FLOWERING_WATCH,
                "severity": SEVERITY_MEDIUM,
                "title": f"Flowering rain watch - {variety.crop_name}",
                "reason": (
                    f"A {context['probability_5d']:.0f}% chance of light rain is forecast in the "
                    f"next 5 days during flowering ('{stage_name}'). Light rain can still disrupt "
                    f"pollination and spread disease: avoid spraying before rain and inspect "
                    f"flowers afterwards."
                ),
                "primary_source": forecast_source,
                "secondary_sources": secondary,
                "window_start": window_start,
                "window_end": _midnight(today + timedelta(days=5)),
                "uncertainty_label": _uncertainty_label(context),
                "evidence": base_evidence,
            }
        )

    # 2. Rain during flowering --------------------------------------------
    if (
        flags["flowering"]
        and context.get("rain_3d") is not None
        and context["rain_3d"] >= RAIN_FLOWERING_MM
    ):
        specs.append(
            {
                "farmer_id": farmer.id,
                "crop_id": crop.id,
                "farm_id": crop.farm_id,
                "alert_type": ALERT_FLOWERING_RAIN,
                "severity": SEVERITY_HIGH,
                "title": f"Heavy rain forecast at flowering - {variety.crop_name}",
                "reason": (
                    f"{context['rain_3d']:.1f} mm is forecast in the next 3 days while the crop "
                    f"is flowering ('{stage_name}'). Flowering is a sensitive period: expect "
                    f"reduced fruit/grain set and higher disease pressure. Avoid spraying just "
                    f"before rain and check drainage."
                ),
                "primary_source": forecast_source,
                "secondary_sources": secondary,
                "window_start": window_start,
                "window_end": _midnight(today + timedelta(days=3)),
                "uncertainty_label": _uncertainty_label(context),
                "evidence": base_evidence,
            }
        )

    # 3. Heat stress at flowering / harvest --------------------------------
    if (
        (flags["flowering"] or flags["harvest"])
        and context.get("temp_max_3d") is not None
        and context["temp_max_3d"] >= HEAT_THRESHOLD_C
    ):
        specs.append(
            {
                "farmer_id": farmer.id,
                "crop_id": crop.id,
                "farm_id": crop.farm_id,
                "alert_type": ALERT_HEAT_STRESS,
                "severity": SEVERITY_MEDIUM,
                "title": f"Heat stress risk - {variety.crop_name}",
                "reason": (
                    f"Maximum temperature near {context['temp_max_3d']:.0f} C is forecast in the "
                    f"next 3 days during '{stage_name}'. Irrigate in the early morning, mulch "
                    f"to reduce soil temperature and avoid mid-day spraying."
                ),
                "primary_source": forecast_source,
                "secondary_sources": [],
                "window_start": window_start,
                "window_end": _midnight(today + timedelta(days=3)),
                "uncertainty_label": _uncertainty_label(context),
                "evidence": base_evidence,
            }
        )

    # 4. Dry spell during a moisture-critical stage ------------------------
    if (
        (flags["flowering"] or flags["grain_fill"])
        and context.get("rain_5d") is not None
        and context["rain_5d"] < DRY_SPELL_MM
    ):
        specs.append(
            {
                "farmer_id": farmer.id,
                "crop_id": crop.id,
                "farm_id": crop.farm_id,
                "alert_type": ALERT_DRY_SPELL,
                "severity": SEVERITY_MEDIUM,
                "title": f"Dry spell ahead - {variety.crop_name}",
                "reason": (
                    f"Less than {DRY_SPELL_MM:.0f} mm rain is forecast over the next 5 days while "
                    f"the crop is at '{stage_name}', a moisture-critical stage. Plan protective "
                    f"irrigation if the field is not already irrigated."
                ),
                "primary_source": forecast_source,
                "secondary_sources": [],
                "window_start": window_start,
                "window_end": _midnight(today + timedelta(days=5)),
                "uncertainty_label": _uncertainty_label(context),
                "evidence": base_evidence,
            }
        )

    # 5. Verified pest pressure -------------------------------------------
    if pests:
        names = ", ".join(sorted({p["pest_name"] for p in pests}))
        specs.append(
            {
                "farmer_id": farmer.id,
                "crop_id": crop.id,
                "farm_id": crop.farm_id,
                "alert_type": ALERT_PEST_WATCH,
                "severity": SEVERITY_MEDIUM,
                "title": f"Pest watch: {names}",
                "reason": (
                    f"Verified pest records for your zone in the last {PEST_LOOKBACK_DAYS} days "
                    f"include {names}. Scout this field, especially new growth and the underside "
                    f"of leaves. Folk pest reports are only counted when verified."
                ),
                "primary_source": SOURCE_HISTORICAL_MEASUREMENT,
                "secondary_sources": [
                    {
                        "source": "verified_pest_records",
                        "records": pests,
                        "note": "Official/verified scouting records, not farmer folklore.",
                    }
                ],
                "window_start": window_start,
                "window_end": _midnight(today + timedelta(days=PEST_LOOKBACK_DAYS)),
                "uncertainty_label": "Verified field scouting records; not a forecast.",
                "evidence": base_evidence,
            }
        )

    # 6. Stage action reminder --------------------------------------------
    tasks = timeline.get("upcoming_tasks") or []
    due_now = [t for t in tasks if t["is_current_stage"]][:2]
    if due_now:
        activity = due_now[0]["activity"]
        specs.append(
            {
                "farmer_id": farmer.id,
                "crop_id": crop.id,
                "farm_id": crop.farm_id,
                "alert_type": ALERT_STAGE_ACTION,
                "severity": SEVERITY_LOW,
                "title": f"Stage task due - {activity}",
                "reason": (
                    f"The crop is at '{stage_name}' (day {timeline['days_since_sowing']} after "
                    f"sowing). Scheduled work for this stage: "
                    + "; ".join(t["activity"] for t in due_now)
                    + "."
                ),
                "primary_source": "crop_schedule",
                "secondary_sources": [],
                "window_start": window_start,
                "window_end": _midnight(today + timedelta(days=7)),
                "uncertainty_label": "Curated crop schedule; timing is an estimate.",
                "evidence": base_evidence,
            }
        )

    created: list[FarmAlert] = []
    for spec in specs:
        created.append(_upsert_alert(db, spec))
    return created


def refresh_alerts_for_farmer(
    db: Session, farmer: Farmer, *, allow_network: bool = True
) -> list[FarmAlert]:
    crops = db.scalars(
        select(FarmerCrop).where(
            FarmerCrop.farmer_id == farmer.id, FarmerCrop.status == CROP_STATUS_ACTIVE
        )
    ).all()
    alerts: list[FarmAlert] = []
    for crop in crops:
        try:
            alerts.extend(
                build_crop_alerts(db, farmer, crop, allow_network=allow_network)
            )
        except Exception as exc:  # noqa: BLE001 - one crop must not break the cycle
            logger.exception("alert generation failed for crop %s: %s", crop.id, exc)
    return alerts


def refresh_all(db: Session, *, allow_network: bool = True) -> dict:
    farmers = db.scalars(
        select(Farmer).join(FarmerCrop, FarmerCrop.farmer_id == Farmer.id).where(
            FarmerCrop.status == CROP_STATUS_ACTIVE
        )
    ).unique().all()
    total = 0
    for farmer in farmers:
        total += len(refresh_alerts_for_farmer(db, farmer, allow_network=allow_network))
    return {"farmers": len(farmers), "alerts": total}
