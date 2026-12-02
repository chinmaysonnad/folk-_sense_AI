"""Weather Service (Open-Meteo).

Responsibilities
----------------
* Retrieve current / forecast / historical daily weather for a location.
* Store every fetched day with its timestamp and source metadata.
* Cache aggressively so the UI and the worker stay inside API limits.
* Never invent values: a day with no data is `None` and is reported as
  *missing*, so downstream validation can mark an observation unverifiable
  instead of treating a gap as zero rainfall.

Forecast host fallback: some networks block `api.open-meteo.com` while
`ensemble-api.open-meteo.com` stays reachable, so the ensemble endpoint
(ECMWF IFS 0.25 deterministic member + spread) is used as a second source.
Both are Open-Meteo, and whichever answered is recorded per record.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

import httpx
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import WeatherRecord

logger = logging.getLogger("folksense.weather")

ARCHIVE_LAG_DAYS = 6
MAX_FORECAST_DAYS = 16


class WeatherUnavailable(RuntimeError):
    """Raised when no Open-Meteo endpoint could be reached."""


@dataclass
class DayValue:
    day: date
    rainfall_mm: float | None = None
    rainfall_probability: float | None = None
    temp_max_c: float | None = None
    temp_min_c: float | None = None
    humidity_mean: float | None = None
    pressure_mean: float | None = None
    is_forecast: bool = False
    source: str = "open-meteo"
    source_url: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def complete(self) -> bool:
        return self.rainfall_mm is not None and self.temp_max_c is not None


def location_key(lat: float, lon: float) -> str:
    return f"{round(lat, 2):.2f},{round(lon, 2):.2f}"


def _client() -> httpx.Client:
    return httpx.Client(
        timeout=settings.weather_timeout_seconds,
        headers={"User-Agent": "FolkSense-AI/2.0 (farm advisory demo)"},
        follow_redirects=True,
    )


def _get(url: str, params: dict) -> dict:
    with _client() as client:
        resp = client.get(url, params=params)
    if resp.status_code != 200:
        raise WeatherUnavailable(f"{url} returned HTTP {resp.status_code}: {resp.text[:200]}")
    return resp.json()


def _num(value) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _daily_rows(payload: dict) -> list[DayValue]:
    daily = payload.get("daily") or {}
    times: list[str] = daily.get("time") or []
    if not times:
        return []
    rain = daily.get("precipitation_sum") or []
    prob = daily.get("precipitation_probability_max") or []
    tmax = daily.get("temperature_2m_max") or []
    tmin = daily.get("temperature_2m_min") or []

    humidity_by_day: dict[str, list[float]] = {}
    pressure_by_day: dict[str, list[float]] = {}
    hourly = payload.get("hourly") or {}
    if hourly.get("time"):
        h_times = hourly["time"]
        h_rh = hourly.get("relative_humidity_2m") or []
        h_ps = hourly.get("surface_pressure") or []
        for i, ts in enumerate(h_times):
            d = ts[:10]
            if i < len(h_rh) and h_rh[i] is not None:
                humidity_by_day.setdefault(d, []).append(float(h_rh[i]))
            if i < len(h_ps) and h_ps[i] is not None:
                pressure_by_day.setdefault(d, []).append(float(h_ps[i]))

    rows: list[DayValue] = []
    for i, day_str in enumerate(times):
        rh_vals = humidity_by_day.get(day_str) or []
        ps_vals = pressure_by_day.get(day_str) or []
        rows.append(
            DayValue(
                day=date.fromisoformat(day_str),
                rainfall_mm=_num(rain[i]) if i < len(rain) else None,
                rainfall_probability=_num(prob[i]) if i < len(prob) else None,
                temp_max_c=_num(tmax[i]) if i < len(tmax) else None,
                temp_min_c=_num(tmin[i]) if i < len(tmin) else None,
                humidity_mean=(sum(rh_vals) / len(rh_vals)) if rh_vals else None,
                pressure_mean=(sum(ps_vals) / len(ps_vals)) if ps_vals else None,
            )
        )
    return rows


DAILY_VARS = "precipitation_sum,temperature_2m_max,temperature_2m_min"
HOURLY_VARS = "relative_humidity_2m,surface_pressure"


def fetch_archive(lat: float, lon: float, start: date, end: date) -> list[DayValue]:
    """Historical measured weather (archive API). Values are observations."""
    params = {
        "latitude": round(lat, 3),
        "longitude": round(lon, 3),
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "daily": f"{DAILY_VARS},precipitation_probability_max",
        "timezone": "auto",
    }
    payload = _get(settings.open_meteo_archive_url, params)
    rows = _daily_rows(payload)
    for r in rows:
        r.is_forecast = False
        r.source = "open-meteo-archive"
        r.source_url = settings.open_meteo_archive_url
    return rows


def fetch_forecast(
    lat: float, lon: float, past_days: int = 0, forecast_days: int = 7
) -> list[DayValue]:
    """Forecast (+ optional recent past) from Open-Meteo.

    Tries the standard forecast endpoint first, then the ensemble endpoint.
    """
    forecast_days = max(1, min(MAX_FORECAST_DAYS, forecast_days))
    past_days = max(0, min(92, past_days))
    params = {
        "latitude": round(lat, 3),
        "longitude": round(lon, 3),
        "daily": f"{DAILY_VARS},precipitation_probability_max",
        "hourly": HOURLY_VARS,
        "timezone": "auto",
        "past_days": past_days,
        "forecast_days": forecast_days,
    }
    errors: list[str] = []
    try:
        payload = _get(settings.open_meteo_forecast_url, params)
        rows = _daily_rows(payload)
        for r in rows:
            r.is_forecast = True
            r.source = "open-meteo-forecast"
            r.source_url = settings.open_meteo_forecast_url
        if rows:
            return rows
        errors.append("forecast endpoint returned no daily rows")
    except Exception as exc:  # noqa: BLE001 - record and fall back
        errors.append(f"forecast: {exc}")
        logger.warning("forecast endpoint unavailable: %s", exc)

    ensemble_params = dict(params)
    ensemble_params["models"] = settings.open_meteo_ensemble_model
    ensemble_params.pop("hourly", None)
    try:
        payload = _get(settings.open_meteo_ensemble_url, ensemble_params)
        rows = _daily_rows(payload)
        _attach_ensemble_probability(payload, rows)
        for r in rows:
            r.is_forecast = True
            r.source = f"open-meteo-ensemble-{settings.open_meteo_ensemble_model}"
            r.source_url = settings.open_meteo_ensemble_url
        if rows:
            return rows
        errors.append("ensemble endpoint returned no daily rows")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"ensemble: {exc}")
        logger.warning("ensemble endpoint unavailable: %s", exc)

    # Last resort: a reduced-variable ensemble request (some models reject
    # temperature aggregates).
    try:
        payload = _get(
            settings.open_meteo_ensemble_url,
            {
                "latitude": round(lat, 3),
                "longitude": round(lon, 3),
                "daily": "precipitation_sum",
                "timezone": "auto",
                "past_days": past_days,
                "forecast_days": forecast_days,
                "models": settings.open_meteo_ensemble_model,
            },
        )
        rows = _daily_rows(payload)
        for r in rows:
            r.is_forecast = True
            r.source = f"open-meteo-ensemble-{settings.open_meteo_ensemble_model}"
            r.source_url = settings.open_meteo_ensemble_url
        if rows:
            return rows
    except Exception as exc:  # noqa: BLE001
        errors.append(f"ensemble-minimal: {exc}")

    raise WeatherUnavailable("; ".join(errors) or "no weather data")


def _attach_ensemble_probability(payload: dict, rows: list[DayValue]) -> None:
    """Derive an exceedance probability from ensemble members when present."""
    daily = payload.get("daily") or {}
    member_keys = [k for k in daily if k.startswith("precipitation_sum_member")]
    if not member_keys or not rows:
        return
    times = daily.get("time") or []
    index = {d: i for i, d in enumerate(times)}
    for row in rows:
        i = index.get(row.day.isoformat())
        if i is None:
            continue
        values = []
        for key in member_keys:
            series = daily.get(key) or []
            if i < len(series) and series[i] is not None:
                values.append(float(series[i]))
        if values:
            wet = sum(1 for v in values if v >= 1.0)
            row.rainfall_probability = round(100.0 * wet / len(values), 1)
            row.extra["ensemble_members"] = len(values)


def _upsert_rows(db: Session, lat: float, lon: float, rows: list[DayValue]) -> None:
    key = location_key(lat, lon)
    for row in rows:
        existing = db.scalar(
            select(WeatherRecord).where(
                WeatherRecord.location_key == key,
                WeatherRecord.record_date == row.day,
                WeatherRecord.is_forecast == row.is_forecast,
            )
        )
        values = {
            "latitude": round(lat, 2),
            "longitude": round(lon, 2),
            "rainfall_mm": row.rainfall_mm,
            "rainfall_probability": row.rainfall_probability,
            "temp_max_c": row.temp_max_c,
            "temp_min_c": row.temp_min_c,
            "humidity_mean": row.humidity_mean,
            "pressure_mean": row.pressure_mean,
            "source": row.source,
            "source_url": row.source_url,
            "is_complete": row.complete,
            "fetched_at": datetime.now(timezone.utc),
        }
        if existing:
            for k, v in values.items():
                setattr(existing, k, v)
        else:
            db.add(
                WeatherRecord(
                    location_key=key,
                    record_date=row.day,
                    is_forecast=row.is_forecast,
                    **values,
                )
            )
    db.commit()


def _stale(record: WeatherRecord) -> bool:
    fetched = record.fetched_at
    if fetched.tzinfo is None:
        fetched = fetched.replace(tzinfo=timezone.utc)
    age = datetime.now(timezone.utc) - fetched
    return age > timedelta(minutes=settings.weather_cache_minutes)


def sync_range(db: Session, lat: float, lon: float, start: date, end: date) -> None:
    """Ensure DB has weather rows for every day in [start, end] where possible."""
    if end < start:
        return
    today = datetime.now(timezone.utc).date()
    key = location_key(lat, lon)

    existing = db.scalars(
        select(WeatherRecord).where(
            WeatherRecord.location_key == key,
            WeatherRecord.record_date >= start,
            WeatherRecord.record_date <= end,
        )
    ).all()
    by_day: dict[date, WeatherRecord] = {}
    for rec in existing:
        # Prefer measured/archive rows over forecast rows for the same day.
        current = by_day.get(rec.record_date)
        if current is None or (current.is_forecast and not rec.is_forecast):
            by_day[rec.record_date] = rec

    archived_end = today - timedelta(days=ARCHIVE_LAG_DAYS)
    archive_start = start
    archive_end = min(end, archived_end)
    missing_archive = [
        d
        for d in _date_range(archive_start, archive_end)
        if d not in by_day or by_day[d].rainfall_mm is None
    ] if archive_end >= archive_start else []

    if missing_archive:
        chunk_start = min(missing_archive)
        chunk_end = max(missing_archive)
        try:
            rows = fetch_archive(lat, lon, chunk_start, chunk_end)
            _upsert_rows(db, lat, lon, rows)
        except WeatherUnavailable as exc:
            logger.info("archive unavailable for %s..%s: %s", chunk_start, chunk_end, exc)

    recent_start = max(start, today - timedelta(days=5))
    recent_end = max(end, today + timedelta(days=7))
    need_recent = [
        d for d in _date_range(recent_start, min(recent_end, end + timedelta(days=0)))
        if d not in by_day or _stale(by_day[d]) or by_day[d].rainfall_mm is None
    ]
    if recent_start <= end and need_recent:
        past_days = max(0, (today - recent_start).days)
        forecast_days = max(1, min(MAX_FORECAST_DAYS, (recent_end - today).days))
        try:
            rows = fetch_forecast(lat, lon, past_days=past_days, forecast_days=forecast_days)
            _upsert_rows(db, lat, lon, rows)
        except WeatherUnavailable as exc:
            logger.info("forecast unavailable for %s: %s", key, exc)


def _date_range(start: date, end: date):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


def get_range(
    db: Session,
    lat: float,
    lon: float,
    start: date,
    end: date,
    *,
    allow_network: bool = True,
) -> tuple[list[WeatherRecord], list[date]]:
    """Return cached/refreshed weather records and the list of missing dates."""
    if allow_network:
        sync_range(db, lat, lon, start, end)
    key = location_key(lat, lon)
    records = db.scalars(
        select(WeatherRecord)
        .where(
            WeatherRecord.location_key == key,
            WeatherRecord.record_date >= start,
            WeatherRecord.record_date <= end,
        )
        .order_by(WeatherRecord.record_date)
    ).all()
    best: dict[date, WeatherRecord] = {}
    for rec in records:
        current = best.get(rec.record_date)
        if current is None or (current.is_forecast and not rec.is_forecast):
            best[rec.record_date] = rec
    ordered = [best[d] for d in sorted(best)]
    missing = [
        d
        for d in _date_range(start, end)
        if d not in best or best[d].rainfall_mm is None
    ]
    return ordered, missing


def get_forecast(
    db: Session, lat: float, lon: float, days: int = 7
) -> tuple[list[WeatherRecord], list[date]]:
    today = datetime.now(timezone.utc).date()
    rows, missing = get_range(db, lat, lon, today, today + timedelta(days=days - 1))
    return rows, missing


def summarize(records: list[WeatherRecord], expected_days: int) -> dict:
    """Aggregate a period without treating a gap as zero."""
    rain_values = [r.rainfall_mm for r in records if r.rainfall_mm is not None]
    temp_max = [r.temp_max_c for r in records if r.temp_max_c is not None]
    probs = [r.rainfall_probability for r in records if r.rainfall_probability is not None]
    return {
        "rainfall_sum": round(sum(rain_values), 2) if rain_values else None,
        "rainfall_max_day": round(max(rain_values), 2) if rain_values else None,
        "temp_max": round(max(temp_max), 2) if temp_max else None,
        "temp_min": round(min([r.temp_min_c for r in records if r.temp_min_c is not None]), 2)
        if any(r.temp_min_c is not None for r in records)
        else None,
        "rainfall_probability": round(max(probs), 1) if probs else None,
        "days_observed": len(rain_values),
        "days_expected": expected_days,
        "complete": len(rain_values) == expected_days,
        "sources": sorted({r.source for r in records}),
        "forecast_days": sum(1 for r in records if r.is_forecast),
    }


def purge_forecast_cache(db: Session, before: date) -> int:
    result = db.execute(
        delete(WeatherRecord).where(
            WeatherRecord.is_forecast.is_(True), WeatherRecord.record_date < before
        )
    )
    db.commit()
    return result.rowcount or 0


def archive_series(lat: float, lon: float, start: date, end: date) -> dict[date, dict]:
    """Raw archive daily series used for seasonal baselines (no DB writes)."""
    rows = fetch_archive(lat, lon, start, end)
    return {
        r.day: {
            "rainfall_mm": r.rainfall_mm,
            "temp_max_c": r.temp_max_c,
            "temp_min_c": r.temp_min_c,
        }
        for r in rows
    }
