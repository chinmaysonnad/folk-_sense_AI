"""Seeding: curated catalogue, demo farmer and a clearly labelled demo dataset.

The demo historical observations are synthetic *records*, evaluated against
real archived weather. Every row carries `source_kind = demo_historical` and a
dataset tag, and the UI shows a permanent banner - they are never presented as
real farmer evidence.
"""

from __future__ import annotations

import json
import logging
import random
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .constants import (
    EVAL_PENDING,
    SEASON_LABELS,
    SOURCE_KIND_DEMO,
    SOURCE_KIND_FARMER,
    season_for,
)
from .data.crop_catalogue import iter_catalogue_rows
from .data.indicators import INDICATOR_BY_CODE, METRIC_RAIN_SUM, METRIC_TEMP_MAX
from .data.regions import coords_for
from .models import (
    AppMeta,
    CropStage,
    CropVariety,
    Farm,
    Farmer,
    FarmerCrop,
    FolkObservation,
    ObservationStructure,
    Outcome,
    PestRecord,
    ReliabilitySummary,
    WeatherRecord,
)
from .services import reliability, validation, weather

logger = logging.getLogger("folksense.seed")

DEMO_TAG = "demo_v1"
DEMO_FARMER_CODE = "FS-DEMO-001"
DEMO_OBSERVATIONS_PER_INDICATOR = 12


def _meta(db: Session, key: str) -> str | None:
    row = db.get(AppMeta, key)
    return row.value if row else None


def _set_meta(db: Session, key: str, value: str) -> None:
    row = db.get(AppMeta, key)
    if row:
        row.value = value
        row.updated_at = datetime.now(timezone.utc)
    else:
        db.add(AppMeta(key=key, value=value))
    db.commit()


def seed_catalogue(db: Session) -> bool:
    """Insert the curated catalogue once. Returns True when newly seeded."""
    existing = db.scalar(select(CropVariety.id).limit(1))
    if existing:
        return False
    count = 0
    for crop, variety, stages, order in iter_catalogue_rows():
        row = CropVariety(
            crop_key=crop["crop_key"],
            crop_name=crop["crop_name"],
            local_names=crop["local_names"],
            variety=variety["variety"],
            duration_min_days=variety["duration_min_days"],
            duration_max_days=variety["duration_max_days"],
            regions=variety["regions"],
            season_notes=crop["season_notes"],
            source=variety["source"],
            is_perennial=variety["duration_max_days"] > 365,
            display_order=order,
        )
        db.add(row)
        db.flush()
        for stage in stages:
            db.add(
                CropStage(
                    variety_id=row.id,
                    seq=stage["seq"],
                    name=stage["name"],
                    local_names=stage["local_names"],
                    start_day=stage["start_day"],
                    end_day=stage["end_day"],
                    is_sensitive=stage["is_sensitive"],
                    sensitivity_note=stage["sensitivity_note"],
                    activities=stage["activities"],
                )
            )
        count += 1
    db.commit()
    logger.info("seeded %s crop varieties", count)
    return True


def ensure_demo_farmer(db: Session) -> Farmer:
    farmer = db.scalar(select(Farmer).where(Farmer.farmer_code == DEMO_FARMER_CODE))
    if farmer:
        return farmer
    farmer = Farmer(
        farmer_code=DEMO_FARMER_CODE,
        name="Demo farmer (Siddapura)",
        language="en",
        village="Siddapura",
        district="Bengaluru Rural",
        region="Eastern Dry Zone",
        state="Karnataka",
        latitude=13.13,
        longitude=77.60,
        phone="",
        audio_consent=True,
    )
    db.add(farmer)
    db.flush()
    farm = Farm(
        farmer_id=farmer.id,
        name="Demo block - 2.5 acres",
        area_acres=2.5,
        village="Siddapura",
        district="Bengaluru Rural",
        region="Eastern Dry Zone",
        latitude=13.13,
        longitude=77.60,
        location_ref="Near Siddapura tank, Bengaluru Rural",
        irrigation="borewell + rainfed",
        soil_type="red sandy loam",
    )
    db.add(farm)
    db.commit()
    db.refresh(farmer)
    logger.info("created demo farmer %s", farmer.id)
    return farmer


def _demo_crops(db: Session, farmer: Farmer) -> None:
    farm = db.scalar(select(Farm).where(Farm.farmer_id == farmer.id))
    if farm is None:
        return
    existing = db.scalar(select(FarmerCrop.id).where(FarmerCrop.farmer_id == farmer.id))
    if existing:
        return
    today = date.today()

    def variety(name: str) -> CropVariety | None:
        return db.scalar(select(CropVariety).where(CropVariety.variety == name))

    plan = [
        ("Jyothi (BPT-1525)", 138, 1.5, "sowing"),
        ("Arka Rakshak", 55, 0.5, "transplanting"),
        ("GPU-28", 78, 0.5, "sowing"),
    ]
    for variety_name, days_ago, area, method in plan:
        row = variety(variety_name)
        if row is None:
            continue
        db.add(
            FarmerCrop(
                farmer_id=farmer.id,
                farm_id=farm.id,
                variety_id=row.id,
                area_acres=area,
                planting_date=today - timedelta(days=days_ago),
                planting_method=method,
                status="active",
                farmer_notes="Seeded demo crop for the end-to-end walkthrough.",
            )
        )
    db.commit()


def _weather_series(db: Session, lat: float, lon: float, start: date, end: date) -> dict:
    key = weather.location_key(lat, lon)
    rows = db.scalars(
        select(WeatherRecord).where(
            WeatherRecord.location_key == key,
            WeatherRecord.record_date >= start,
            WeatherRecord.record_date <= end,
            WeatherRecord.is_forecast.is_(False),
        )
    ).all()
    return {
        r.record_date: {
            "rainfall_mm": r.rainfall_mm,
            "temp_max_c": r.temp_max_c,
            "temp_min_c": r.temp_min_c,
        }
        for r in rows
    }


def _window_metric(
    series: dict, start: date, window_days: int, metric: str
) -> float | None:
    values = []
    for i in range(window_days):
        day = start + timedelta(days=i)
        row = series.get(day)
        if row is None:
            return None
        if metric == "temp_max_c":
            if row.get("temp_max_c") is None:
                return None
            values.append(row["temp_max_c"])
        else:
            if row.get("rainfall_mm") is None:
                return None
            values.append(row["rainfall_mm"])
    if not values:
        return None
    if metric == "temp_max_c":
        return round(max(values), 2)
    return round(sum(values), 2)


def _compare(value: float, operator: str, threshold: float) -> bool:
    return {
        ">=": value >= threshold,
        ">": value > threshold,
        "<=": value <= threshold,
        "<": value < threshold,
    }.get(operator, False)


SKILLFUL = {"ants_move_eggs", "frogs_croak", "peacock_call", "termite_swarm", "cattle_restless"}
WEAK = {"birds_low_flight", "dragonfly_swarm", "wind_bamboo_whistle", "spider_dew_webs", "early_flowering"}

DEMO_TEXTS = {
    "en": [
        "I saw {behaviour_lower} in the field this evening.",
        "While walking the field, {behaviour_lower}. My grandfather used to say this means rain is coming.",
        "Noticed {behaviour_lower} near the bund yesterday.",
    ],
    "kn": [
        "ಇಂದು ಸಂಜೆ ಗದ್ದೆಯಲ್ಲಿ {name_kn} ಕಂಡಿತು.",
        "ನಿನ್ನೆ ಜಮೀನಿನಲ್ಲಿ {name_kn} ಗಮನಿಸಿದೆ.",
    ],
    "hi": [
        "आज शाम खेत में {name_hi} देखा।",
        "कल खेत में {name_hi} नज़र आया।",
    ],
}


def load_demo_dataset(db: Session, farmer: Farmer, *, force: bool = False) -> dict:
    """The "Load demo historical set" action: the older indicator demo plus the folk-sign
    demo used by the Reliability page. Both are labelled demo and never count
    in real scores or chatbot answers. Idempotent unless force=True."""
    result = _load_indicator_demo(db, farmer, force=force)
    try:
        result["signs"] = load_sign_demo(db, farmer, force=force)
    except Exception as exc:  # noqa: BLE001 - the indicator demo must still load
        db.rollback()
        logger.warning("sign demo failed: %s", exc)
        result["signs"] = {"status": "failed", "created": 0}
    return result


# Folk-sign demo: a handful of catalogue signs with synthetic farmer verdicts
# (each row a distinct synthetic reporter) and weather verdicts computed from
# real archived weather at the farmer's location. sign_source = "demo".
# (code, reports, share that "came true") - codes missing from the catalogue are skipped.
SIGN_DEMO_PLAN = [
    ("frogs_croak", 46, 0.78),
    ("ants_move_eggs", 38, 0.72),
    ("peacock_call", 27, 0.64),
    ("weaver_nest_high", 22, 0.60),
    ("dragonfly_swarm", 19, 0.45),
    ("birds_low_flight", 14, 0.40),
    ("termite_swarm", 7, 0.70),
    ("crow_crying_night", 6, 0.50),
]
SIGN_DEMO_NOT_SURE = 0.1


def load_sign_demo(db: Session, farmer: Farmer, *, force: bool = False) -> dict:
    from .constants import ZONES
    from .services import folk_signs, sign_tracking

    marker_key = f"sign_demo:{farmer.id}"
    existing = db.scalar(
        select(FolkObservation.id).where(
            FolkObservation.farmer_id == farmer.id,
            FolkObservation.sign_source == sign_tracking.SOURCE_DEMO,
        ).limit(1)
    )
    if existing and not force:
        return {"status": "exists", "created": 0}
    if force:
        db.execute(delete(FolkObservation).where(
            FolkObservation.farmer_id == farmer.id,
            FolkObservation.sign_source == sign_tracking.SOURCE_DEMO,
        ))
        db.commit()

    farm = db.scalar(select(Farm).where(Farm.farmer_id == farmer.id))
    lat, lon = coords_for(farm.latitude if farm else None, farm.longitude if farm else None, farmer.region)
    today = date.today()
    start = today - timedelta(days=130)
    try:
        weather.sync_range(db, lat, lon, start, today)
    except Exception as exc:  # noqa: BLE001 - weather verdicts then stay empty
        logger.warning("sign demo weather prewarm failed: %s", exc)
    series = _weather_series(db, lat, lon, start, today - timedelta(days=1))
    rng = random.Random(20261204)
    home_zone = farmer.region if farmer.region in ZONES else ZONES[0]
    created = 0
    for s_idx, (code, reports, came_true) in enumerate(SIGN_DEMO_PLAN):
        info = sign_tracking.catalogue_info(code)
        if info is None or code not in folk_signs.SIGN_BY_CODE:
            continue
        for i in range(reports):
            if info["time_scale"] == sign_tracking.SEASONAL:
                day = today - timedelta(days=rng.randint(300, 420))
            else:
                day = today - timedelta(days=rng.randint(6, 110))
            observed_at = datetime.combine(day, time(rng.choice([6, 7, 18, 19]), 0), tzinfo=timezone.utc)
            plan = sign_tracking.plan_check(info, observed_at)
            check = plan["check_date"] or (day + timedelta(days=120))
            roll = rng.random()
            verdict = "not_sure" if roll < SIGN_DEMO_NOT_SURE else ("yes" if rng.random() < came_true else "no")
            w_verdict, w_detail = None, None
            if info["prediction_type"] in sign_tracking.WEATHER_TYPES and check < today:
                rains = []
                d = day
                while d <= check:
                    row = series.get(d)
                    if row is None or row.get("rainfall_mm") is None:
                        rains = None
                        break
                    rains.append(float(row["rainfall_mm"]))
                    d += timedelta(days=1)
                if rains:
                    w_verdict, w_detail = sign_tracking.judge(info["prediction_type"], rains)
                    w_detail["window"] = [day.isoformat(), check.isoformat()]
                    w_detail["source"] = "Open-Meteo (demo row)"
            verdict_at = datetime.combine(check, time(9, 0), tzinfo=timezone.utc)
            db.add(FolkObservation(
                farmer_id=farmer.id,
                input_mode="text",
                original_text=f"Sample record: {info['name']}",
                transcript="",
                language="en",
                observed_at=observed_at,
                latitude=lat,
                longitude=lon,
                district=farmer.district,
                region=home_zone if rng.random() < 0.5 else rng.choice(ZONES),
                source_kind=SOURCE_KIND_DEMO,
                dataset_tag=DEMO_TAG,
                evaluation_status=sign_tracking.STATUS,
                sign_code=code,
                sign_source=sign_tracking.SOURCE_DEMO,
                sign_name=info["name"],
                prediction_type=info["prediction_type"],
                prediction_text=info["prediction_text"],
                time_scale=info["time_scale"],
                window_hours=plan["window_hours"],
                check_date=check,
                check_date_source=plan["check_date_source"] or "demo",
                farmer_verdict=verdict,
                farmer_verdict_at=verdict_at,
                farmer_verdict_first_at=verdict_at,
                weather_verdict=w_verdict,
                weather_detail=w_detail,
                weather_checked_at=verdict_at if w_verdict else None,
                reporter_key=f"demo-{s_idx:02d}-{i:03d}",
            ))
            created += 1
        db.commit()
    _set_meta(db, marker_key, json.dumps({"tag": DEMO_TAG, "created": created}))
    logger.info("sign demo created: %s rows (labelled demo)", created)
    return {"status": "created", "created": created, "label": "Sample data for demonstration"}


def _load_indicator_demo(db: Session, farmer: Farmer, *, force: bool = False) -> dict:
    """Create the labelled historical demo set. Idempotent unless force=True."""
    marker = _meta(db, f"demo_dataset:{farmer.id}")
    if marker and not force:
        demo_count = db.scalar(
            select(FolkObservation.id)
            .where(
                FolkObservation.farmer_id == farmer.id,
                FolkObservation.source_kind == SOURCE_KIND_DEMO,
            )
            .limit(1)
        )
        if demo_count:
            return {"status": "exists", "created": 0, "dataset_tag": DEMO_TAG}

    if force:
        db.execute(
            delete(FolkObservation).where(
                FolkObservation.farmer_id == farmer.id,
                FolkObservation.source_kind == SOURCE_KIND_DEMO,
            )
        )
        db.execute(
            delete(PestRecord).where(
                PestRecord.farmer_id == farmer.id, PestRecord.source == "demo_seed"
            )
        )
        db.execute(
            delete(ReliabilitySummary).where(ReliabilitySummary.dataset == SOURCE_KIND_DEMO)
        )
        db.commit()

    farm = db.scalar(select(Farm).where(Farm.farmer_id == farmer.id))
    lat, lon = coords_for(
        farm.latitude if farm else None, farm.longitude if farm else None, farmer.region
    )

    today = date.today()
    prewarm_start = today - timedelta(days=170)
    try:
        weather.sync_range(db, lat, lon, prewarm_start, today + timedelta(days=7))
    except Exception as exc:  # noqa: BLE001
        logger.warning("weather prewarm failed, demo outcomes may be unverifiable: %s", exc)

    series = _weather_series(db, lat, lon, prewarm_start, today - timedelta(days=1))
    rng = random.Random(20261129)
    created = 0

    # Verified pest records (official scouting bulletin style, demo labelled).
    pest_day = today - timedelta(days=4)
    db.add(
        PestRecord(
            farmer_id=farmer.id,
            farm_id=farm.id if farm else None,
            crop_key="tomato",
            pest_name="Tomato fruit borer (Helicoverpa armigera)",
            severity="high",
            region=farmer.region,
            observed_on=pest_day,
            verified=True,
            source="demo_seed",
            verification_note="Demo record simulating a verified state scouting bulletin.",
        )
    )
    db.commit()

    for code, indicator in INDICATOR_BY_CODE.items():
        if indicator["requires_pest_verification"]:
            continue
        window_days = max(1, -(-indicator["window_hours"] // 24))
        metric = indicator["metric"]

        candidates: list[date] = []
        for offset in range(2, 34):
            day = today - timedelta(days=offset)
            if metric in (METRIC_RAIN_SUM, METRIC_TEMP_MAX):
                value = _window_metric(series, day, window_days, metric)
                if value is None:
                    continue
                candidates.append(day)
        if not candidates:
            continue

        event_dates: list[date] = []
        non_event_dates: list[date] = []
        for day in candidates:
            value = _window_metric(series, day, window_days, metric)
            if value is None:
                continue
            if _compare(value, indicator["operator"], indicator["threshold"]):
                event_dates.append(day)
            else:
                non_event_dates.append(day)

        bias = 0.72 if code in SKILLFUL else 0.38
        per_indicator = DEMO_OBSERVATIONS_PER_INDICATOR
        chosen: list[date] = []
        for i in range(per_indicator):
            use_event = rng.random() < bias
            pool = event_dates if use_event and event_dates else non_event_dates
            if not pool:
                pool = event_dates or non_event_dates
            if not pool:
                break
            chosen.append(pool[rng.randrange(len(pool))])

        for day in chosen:
            hour = rng.choice([6, 7, 8, 17, 18, 19])
            observed_at = datetime.combine(day, time(hour, rng.choice([0, 15, 30])), tzinfo=timezone.utc)
            language = rng.choices(["en", "kn", "hi"], weights=[0.6, 0.25, 0.15])[0]
            template = rng.choice(DEMO_TEXTS[language])
            original = template.format(
                behaviour_lower=indicator["behaviour"][0].lower() + indicator["behaviour"][1:],
                name_kn=indicator["local_names"]["kn"],
                name_hi=indicator["local_names"]["hi"],
            )
            obs = FolkObservation(
                farmer_id=farmer.id,
                farm_id=farm.id if farm else None,
                crop_id=None,
                input_mode="voice" if rng.random() < 0.5 else "text",
                original_text=original,
                transcript=original,
                language=language,
                audio_ref=None,
                audio_retained=False,
                observed_at=observed_at,
                latitude=lat,
                longitude=lon,
                district=farmer.district,
                region=farmer.region,
                source_kind=SOURCE_KIND_DEMO,
                dataset_tag=DEMO_TAG,
                evaluation_status=EVAL_PENDING,
                evaluation_due_at=observed_at
                + timedelta(hours=indicator["window_hours"]),
            )
            db.add(obs)
            db.flush()
            db.add(
                ObservationStructure(
                    observation_id=obs.id,
                    indicator_code=code,
                    indicator_name=indicator["name"],
                    organism=indicator["organism"],
                    behaviour=indicator["behaviour"],
                    category=indicator["category"],
                    hypothesis=indicator["hypothesis"],
                    prediction_statement=indicator["prediction_statement"],
                    prediction_window_hours=indicator["window_hours"],
                    expected_metric=indicator["metric"],
                    expected_operator=indicator["operator"],
                    expected_threshold=indicator["threshold"],
                    requires_pest_verification=indicator["requires_pest_verification"],
                    ai_provider="demo_dataset",
                    ai_confidence=0.8,
                    edited_by_farmer=False,
                    extracted_json={
                        "dataset": DEMO_TAG,
                        "label": "Historical demo record - not real farmer evidence",
                    },
                )
            )
            db.commit()
            created += 1
            try:
                validation.evaluate_observation(db, obs)
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                logger.warning("demo evaluation failed: %s", exc)

    # Demo pest observations: two covered by the verified record, six without.
    aphid = INDICATOR_BY_CODE["aphid_buildup"]
    for i in range(8):
        day = pest_day - timedelta(days=i % 5)
        observed_at = datetime.combine(day, time(9, 0), tzinfo=timezone.utc)
        text = (
            "Aphids are building up on the tender tomato shoots in the demo block."
            if i < 2
            else "Nobody has verified the aphid build-up on the tomato block yet."
        )
        obs = FolkObservation(
            farmer_id=farmer.id,
            farm_id=farm.id if farm else None,
            input_mode="text",
            original_text=text,
            transcript=text,
            language="en",
            observed_at=observed_at,
            latitude=lat,
            longitude=lon,
            district=farmer.district,
            region=farmer.region,
            source_kind=SOURCE_KIND_DEMO,
            dataset_tag=DEMO_TAG,
            evaluation_status=EVAL_PENDING,
            evaluation_due_at=observed_at + timedelta(hours=aphid["window_hours"]),
        )
        db.add(obs)
        db.flush()
        db.add(
            ObservationStructure(
                observation_id=obs.id,
                indicator_code=aphid["code"],
                indicator_name=aphid["name"],
                organism=aphid["organism"],
                behaviour=aphid["behaviour"],
                category=aphid["category"],
                hypothesis=aphid["hypothesis"],
                prediction_statement=aphid["prediction_statement"],
                prediction_window_hours=aphid["window_hours"],
                expected_metric=aphid["metric"],
                expected_operator=aphid["operator"],
                expected_threshold=aphid["threshold"],
                requires_pest_verification=True,
                ai_provider="demo_dataset",
                ai_confidence=0.75,
                extracted_json={"dataset": DEMO_TAG},
            )
        )
        db.commit()
        created += 1
        try:
            validation.evaluate_observation(db, obs)
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            logger.warning("demo pest evaluation failed: %s", exc)

    # Recompute all reliability groups touched by the demo set.
    season = season_for(today)
    for code in INDICATOR_BY_CODE:
        reliability.recompute(db, code, farmer.region, season, dataset=SOURCE_KIND_DEMO)
        reliability.recompute(db, code, farmer.region, season, dataset=SOURCE_KIND_FARMER)

    _set_meta(db, f"demo_dataset:{farmer.id}", json.dumps({"tag": DEMO_TAG, "created": created}))
    _set_meta(db, "demo_dataset_loaded_at", datetime.now(timezone.utc).isoformat())
    logger.info("demo dataset created: %s observations (labelled %s)", created, DEMO_TAG)
    return {
        "status": "created",
        "created": created,
        "dataset_tag": DEMO_TAG,
        "label": "Historical demo records evaluated against real archived weather",
        "season": SEASON_LABELS.get(season, season),
    }


def bootstrap(db: Session) -> dict:
    """Idempotent startup seed."""
    seeded = seed_catalogue(db)
    farmer = ensure_demo_farmer(db)
    _demo_crops(db, farmer)
    demo = load_demo_dataset(db, farmer)
    return {
        "catalogue_seeded": seeded,
        "demo_farmer_id": farmer.id,
        "demo_dataset": demo,
    }
