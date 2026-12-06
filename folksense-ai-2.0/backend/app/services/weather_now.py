"""Current weather snapshot for the chatbot's "what your weather data says".

Open-Meteo, at the farmer's location: rain probability for the next 72 hours,
relative humidity, surface pressure change over the last 3 and 24 hours, cloud
cover, wind direction and speed, and temperature. The last good snapshot is
kept for a day so the chatbot can still show real (labelled) numbers when the
network is down.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from ..data.regions import resolve_location
from . import reliability

logger = logging.getLogger("folksense.weather_now")

URL = "https://api.open-meteo.com/v1/forecast"
VARS = "temperature_2m,relative_humidity_2m,surface_pressure,cloud_cover,wind_speed_10m,wind_direction_10m"
COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]


def compass(deg: float | None) -> str | None:
    if deg is None:
        return None
    return COMPASS[int((deg % 360) / 45 + 0.5) % 8]


def _fetch(lat: float, lon: float) -> dict[str, Any]:
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": VARS,
        "hourly": f"precipitation_probability,precipitation,{VARS}",
        "past_days": 1,
        "forecast_days": 4,
        "timezone": "auto",
        "wind_speed_unit": "kmh",
    }
    r = httpx.get(URL, params=params, timeout=8.0)
    r.raise_for_status()
    data = r.json()
    cur = data.get("current") or {}
    hourly = data.get("hourly") or {}
    times = hourly.get("time") or []
    now_key = (cur.get("time") or "")[:13]  # YYYY-MM-DDTHH
    idx = next((i for i, t in enumerate(times) if t[:13] == now_key), None)

    def at(name: str, i: int | None):
        vals = hourly.get(name) or []
        return vals[i] if i is not None and 0 <= i < len(vals) else None

    pressure_now = cur.get("surface_pressure")
    p3 = at("surface_pressure", idx - 3) if idx is not None else None
    p24 = at("surface_pressure", idx - 24) if idx is not None else None
    probs = [p for p in (hourly.get("precipitation_probability") or [])[idx + 1: idx + 73] if p is not None] if idx is not None else []
    rain72 = [p for p in (hourly.get("precipitation") or [])[idx + 1: idx + 73] if p is not None] if idx is not None else []
    temps72 = [t for t in (hourly.get("temperature_2m") or [])[idx + 1: idx + 73] if t is not None] if idx is not None else []
    # the next 24 hours, hour by hour, for signs that speak of tonight / a few hours
    probs24 = [p for p in (hourly.get("precipitation_probability") or [])[idx + 1: idx + 25] if p is not None] if idx is not None else []
    rain24 = [p for p in (hourly.get("precipitation") or [])[idx + 1: idx + 25] if p is not None] if idx is not None else []
    return {
        "time": cur.get("time"),
        "temperature_c": cur.get("temperature_2m"),
        "humidity_pct": cur.get("relative_humidity_2m"),
        "pressure_hpa": pressure_now,
        "pressure_change_3h": round(pressure_now - p3, 1) if pressure_now is not None and p3 is not None else None,
        "pressure_change_24h": round(pressure_now - p24, 1) if pressure_now is not None and p24 is not None else None,
        "cloud_cover_pct": cur.get("cloud_cover"),
        "wind_speed_kmh": cur.get("wind_speed_10m"),
        "wind_direction_deg": cur.get("wind_direction_10m"),
        "wind_from": compass(cur.get("wind_direction_10m")),
        "rain_probability_72h_max": max(probs) if probs else None,
        "rain_72h_mm": round(sum(rain72), 1) if rain72 else None,
        "temp_max_72h": max(temps72) if temps72 else None,
        "rain_probability_24h_max": max(probs24) if len(probs24) >= 12 else None,
        "rain_24h_mm": round(sum(rain24), 1) if len(rain24) >= 12 else None,
    }


def snapshot(db: Session, farmer) -> dict[str, Any] | None:
    loc = resolve_location(farmer.latitude, farmer.longitude, farmer.region, farmer.district)
    key = f"wx_now:{round(loc['latitude'], 2)},{round(loc['longitude'], 2)}"
    try:
        snap = _fetch(loc["latitude"], loc["longitude"])
        snap.update({"place": loc["label"], "source": "Open-Meteo", "stale": False,
                     "fetched_at": datetime.now(timezone.utc).isoformat()})
        try:
            reliability._cache_put(db, key, snap)
        except Exception:  # noqa: BLE001
            db.rollback()
        return snap
    except Exception as exc:  # noqa: BLE001
        logger.info("live weather unavailable: %s", exc.__class__.__name__)
    try:
        cached = reliability._cache_get(db, key, ttl_days=1)
    except Exception:  # noqa: BLE001
        cached = None
    if cached:
        return {**cached, "stale": True}
    return None


def describe(snap: dict[str, Any] | None) -> str:
    """Plain-English numbers (used in prompts and the offline answer)."""
    if not snap:
        return "Live weather data is unavailable right now."
    bits = []
    if snap.get("rain_probability_72h_max") is not None:
        bits.append(f"rain chance in the next 72 hours up to {snap['rain_probability_72h_max']:.0f}%")
    if snap.get("rain_72h_mm") is not None:
        bits.append(f"{snap['rain_72h_mm']:.1f} mm of rain forecast over 72 hours")
    if snap.get("humidity_pct") is not None:
        bits.append(f"humidity {snap['humidity_pct']:.0f}%")
    if snap.get("pressure_hpa") is not None:
        p = f"pressure {snap['pressure_hpa']:.0f} hPa"
        ch = []
        if snap.get("pressure_change_3h") is not None:
            ch.append(f"{snap['pressure_change_3h']:+.1f} hPa in 3 h")
        if snap.get("pressure_change_24h") is not None:
            ch.append(f"{snap['pressure_change_24h']:+.1f} hPa in 24 h")
        bits.append(p + (f" ({', '.join(ch)})" if ch else ""))
    if snap.get("cloud_cover_pct") is not None:
        bits.append(f"cloud cover {snap['cloud_cover_pct']:.0f}%")
    if snap.get("wind_speed_kmh") is not None:
        bits.append(f"wind {snap['wind_speed_kmh']:.0f} km/h from the {snap.get('wind_from') or '?'}")
    if snap.get("temperature_c") is not None:
        bits.append(f"temperature {snap['temperature_c']:.0f} °C")
    when = f" (saved reading from {snap.get('time')}; live data could not be reached)" if snap.get("stale") else ""
    return f"At {snap.get('place', 'your location')} now{when}: " + "; ".join(bits) + "."


WINDOW = "next 72 hours"  # the one forecast window every chat answer uses


WINDOW_24 = "next 24 hours"  # only for signs whose lead time is tonight / immediate / a few hours


def has_hourly_24(snap: dict[str, Any] | None) -> bool:
    return bool(snap) and snap.get("rain_probability_24h_max") is not None and snap.get("rain_24h_mm") is not None


def rain_outlook(snap: dict[str, Any] | None, hours: int = 72) -> str:
    """A cautious, rule-based reading of the numbers (no folklore)."""
    if not snap:
        return "unknown"
    prob = snap.get("rain_probability_24h_max" if hours == 24 else "rain_probability_72h_max")
    p3 = snap.get("pressure_change_3h")
    if prob is None:
        return "unknown"
    if prob >= 60 or (prob >= 40 and p3 is not None and p3 <= -1.0):
        return "rain_likely"
    if prob < 20:
        return "rain_unlikely"
    return "uncertain"
