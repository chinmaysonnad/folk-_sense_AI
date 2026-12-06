"""Astronomy calculations for FolkLens (Lahiri sidereal nakshatras, tithis, moon phase).

Uses pyswisseph (swisseph) with Lahiri ayanamsa (SIDM_LAHIRI) when available,
and falls back to PyEphem (ephem) with the standard Lahiri ayanamsa formula
when pyswisseph cannot be imported (e.g. Windows without MSVC build tools).
`moon_phase` always uses `ephem` as an independent cross-check.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Any

import ephem

try:
    import swisseph as swe  # type: ignore

    _HAS_SWISSEPH = True
except ImportError:
    swe = None
    _HAS_SWISSEPH = False


NAKSHATRAS: tuple[str, ...] = (
    "Ashwini",
    "Bharani",
    "Krittika",
    "Rohini",
    "Mrigashira",
    "Adra",
    "Punarvasu",
    "Pushya",
    "Ashlesha",
    "Magha",
    "Purva Phalguni",
    "Uttara Phalguni",
    "Hasta",
    "Chitra",
    "Swati",
    "Vishakha",
    "Anuradha",
    "Jyeshtha",
    "Mula",
    "Purva Ashadha",
    "Uttara Ashadha",
    "Shravana",
    "Dhanishta",
    "Shatabhisha",
    "Purva Bhadrapada",
    "Uttara Bhadrapada",
    "Revati",
)

NAKSHATRA_ALIASES: dict[str, str] = {
    "ardra": "Adra",
    "adra": "Adra",
    "mrigashirsha": "Mrigashira",
    "mrigashira": "Mrigashira",
    "ashlesha": "Ashlesha",
    "aslesha": "Ashlesha",
    "punarvasu": "Punarvasu",
    "pushya": "Pushya",
    "rohini": "Rohini",
    "uttara": "Uttara Phalguni",
    "uttaraphalguni": "Uttara Phalguni",
    "uttara phalguni": "Uttara Phalguni",
}

AMANTA_MONTHS: tuple[str, ...] = (
    "Chaitra",
    "Vaishakha",
    "Jyeshtha",
    "Ashadh",
    "Shravan",
    "Bhadrapada",
    "Ashwin",
    "Kartik",
    "Margashirsha",
    "Pausha",
    "Magha",
    "Phalguna",
)

IST = timezone(timedelta(hours=5, minutes=30))


def astro_backend() -> str:
    """Return the active sidereal ephemeris backend name."""
    return "pyswisseph" if _HAS_SWISSEPH else "approximate sidereal (ephem + Lahiri offset)"


def normalize_nakshatra_name(name: str) -> str:
    """Normalize nakshatra spellings (e.g., Ardra -> Adra)."""
    key = name.strip().lower()
    if key in NAKSHATRA_ALIASES:
        return NAKSHATRA_ALIASES[key]
    for canonical in NAKSHATRAS:
        if canonical.lower() == key:
            return canonical
    raise ValueError(f"Unknown nakshatra name: {name!r}")


def _to_utc_datetime(d: date | datetime, default_hour_ist: float = 6.0) -> datetime:
    """Convert date or datetime to timezone-aware UTC datetime."""
    if isinstance(d, datetime):
        if d.tzinfo is None:
            return d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc)
    hour = int(default_hour_ist)
    minute = int(round((default_hour_ist - hour) * 60))
    dt_ist = datetime.combine(d, time(hour=hour, minute=minute), tzinfo=IST)
    return dt_ist.astimezone(timezone.utc)


def _julian_day(dt_utc: datetime) -> float:
    """Compute Julian Day (UT) for a UTC datetime."""
    if _HAS_SWISSEPH:
        hour = (
            dt_utc.hour
            + dt_utc.minute / 60.0
            + dt_utc.second / 3600.0
            + dt_utc.microsecond / 3_600_000_000.0
        )
        return float(swe.julday(dt_utc.year, dt_utc.month, dt_utc.day, hour))
    # ephem.Date epoch 0 is 1899-12-31 12:00:00 UTC (JD 2415020.0)
    return float(ephem.Date(dt_utc.replace(tzinfo=None))) + 2415020.0


def _lahiri_ayanamsa_deg(jd_ut: float) -> float:
    """Compute Lahiri (Chitra Paksha) ayanamsa in degrees for JD (UT)."""
    if _HAS_SWISSEPH:
        swe.set_sid_mode(swe.SIDM_LAHIRI)
        return float(swe.get_ayanamsa_ut(jd_ut))
    # IAU/Indian Astronomical Ephemeris Lahiri value at J2000.0 (JD 2451545.0):
    # 23 deg 51 min 25.5324 sec = 23.85709233 deg; precession rate ~ 50.290966"/yr
    years_since_j2000 = (jd_ut - 2451545.0) / 365.25
    return 23.85709233 + (50.290966 / 3600.0) * years_since_j2000


def _sidereal_longitudes_deg(dt_utc: datetime) -> tuple[float, float]:
    """Return (sun_sidereal_deg, moon_sidereal_deg) in Lahiri sidereal zodiac."""
    jd = _julian_day(dt_utc)
    if _HAS_SWISSEPH:
        swe.set_sid_mode(swe.SIDM_LAHIRI)
        flags = swe.FLG_SWIEPH | swe.FLG_SIDEREAL
        sun_lon = float(swe.calc_ut(jd, swe.SUN, flags)[0][0]) % 360.0
        moon_lon = float(swe.calc_ut(jd, swe.MOON, flags)[0][0]) % 360.0
        return sun_lon, moon_lon

    import math

    ephem_dt = ephem.Date(dt_utc.replace(tzinfo=None))
    sun = ephem.Sun(ephem_dt)
    moon = ephem.Moon(ephem_dt)
    sun_trop = math.degrees(float(ephem.Ecliptic(sun, epoch=ephem_dt).lon))
    moon_trop = math.degrees(float(ephem.Ecliptic(moon, epoch=ephem_dt).lon))
    ayan = _lahiri_ayanamsa_deg(jd)
    return (sun_trop - ayan) % 360.0, (moon_trop - ayan) % 360.0


def _sunrise_utc(d: date, lat: float, lon: float) -> datetime:
    """Compute sunrise in UTC for a given date and observer coordinates."""
    obs = ephem.Observer()
    obs.lat = str(lat)
    obs.lon = str(lon)
    obs.elevation = 0
    # Start search from local midnight (approx UTC - lon/15)
    approx_local_midnight = datetime.combine(d, time(0, 0), tzinfo=timezone.utc) - timedelta(
        hours=lon / 15.0
    )
    obs.date = ephem.Date(approx_local_midnight.replace(tzinfo=None))
    try:
        rising = obs.next_rising(ephem.Sun())
        return rising.datetime().replace(tzinfo=timezone.utc)
    except (ephem.AlwaysUpError, ephem.NeverUpError):
        return _to_utc_datetime(d, default_hour_ist=6.0)


def sun_nakshatra(d: date | datetime) -> dict[str, Any]:
    """Return the Sun's Lahiri sidereal nakshatra for a date/datetime.

    For a plain `date`, evaluates at 06:00 IST (00:30 UTC), matching standard
    Indian sunrise/morning panchang convention.
    """
    dt_utc = _to_utc_datetime(d, default_hour_ist=6.0)
    sun_lon, _ = _sidereal_longitudes_deg(dt_utc)
    span = 360.0 / 27.0  # 13.333333... degrees per nakshatra
    idx = int(sun_lon // span) % 27
    pada = int((sun_lon % span) // (span / 4.0)) + 1
    return {
        "date": d.date().isoformat() if isinstance(d, datetime) else d.isoformat(),
        "nakshatra": NAKSHATRAS[idx],
        "nakshatra_index": idx + 1,
        "pada": pada,
        "sun_sidereal_lon_deg": round(sun_lon, 4),
        "backend": astro_backend(),
    }


def _amanta_lunar_month(dt_utc: datetime) -> tuple[str, bool]:
    """Determine Amanta lunar month name and whether it is an Adhika (leap) month."""
    ephem_dt = ephem.Date(dt_utc.replace(tzinfo=None))
    prev_nm_dt = ephem.previous_new_moon(ephem_dt).datetime().replace(tzinfo=timezone.utc)
    next_nm_dt = ephem.next_new_moon(ephem_dt).datetime().replace(tzinfo=timezone.utc)

    sun_start, _ = _sidereal_longitudes_deg(prev_nm_dt)
    sun_end, _ = _sidereal_longitudes_deg(next_nm_dt)

    sign_start = int(sun_start // 30.0) % 12
    sign_end = int(sun_end // 30.0) % 12
    is_adhika = sign_start == sign_end
    month_idx = (sign_end + 1) % 12 if is_adhika else sign_end
    month_name = AMANTA_MONTHS[month_idx]
    return (f"Adhika {month_name}" if is_adhika else month_name), is_adhika


def tithi(d: date | datetime, lat: float, lon: float) -> dict[str, Any]:
    """Return Hindu lunar tithi, paksha, and Amanta lunar month at local sunrise."""
    target_date = d.date() if isinstance(d, datetime) else d
    sunrise = _sunrise_utc(target_date, lat=lat, lon=lon)
    sun_lon, moon_lon = _sidereal_longitudes_deg(sunrise)
    diff = (moon_lon - sun_lon) % 360.0
    tithi_num = int(diff // 12.0) + 1  # 1..30
    paksha = "Shukla" if tithi_num <= 15 else "Krishna"
    paksha_tithi = tithi_num if tithi_num <= 15 else tithi_num - 15
    lunar_month, is_adhika = _amanta_lunar_month(sunrise)

    return {
        "date": target_date.isoformat(),
        "sunrise_utc": sunrise.isoformat(),
        "tithi_number": tithi_num,
        "paksha": paksha,
        "paksha_tithi": paksha_tithi,
        "lunar_month_amanta": lunar_month,
        "is_adhika_month": is_adhika,
        "elongation_deg": round(diff, 4),
        "backend": astro_backend(),
    }


def moon_phase(d: date | datetime) -> dict[str, Any]:
    """Compute moon illumination and phase cross-check via PyEphem."""
    dt_utc = _to_utc_datetime(d, default_hour_ist=6.0)
    ephem_dt = ephem.Date(dt_utc.replace(tzinfo=None))
    moon = ephem.Moon(ephem_dt)
    sun = ephem.Sun(ephem_dt)

    import math

    sun_lon = math.degrees(float(ephem.Ecliptic(sun, epoch=ephem_dt).lon))
    moon_lon = math.degrees(float(ephem.Ecliptic(moon, epoch=ephem_dt).lon))
    elongation = (moon_lon - sun_lon) % 360.0
    illumination_pct = float(moon.phase)

    prev_new = ephem.previous_new_moon(ephem_dt)
    next_new = ephem.next_new_moon(ephem_dt)
    prev_full = ephem.previous_full_moon(ephem_dt)
    next_full = ephem.next_full_moon(ephem_dt)

    days_to_new = min(abs(float(ephem_dt - prev_new)), abs(float(next_new - ephem_dt)))
    days_to_full = min(abs(float(ephem_dt - prev_full)), abs(float(next_full - ephem_dt)))

    if elongation < 22.5 or elongation >= 337.5:
        phase_name = "New Moon"
    elif elongation < 67.5:
        phase_name = "Waxing Crescent"
    elif elongation < 112.5:
        phase_name = "First Quarter"
    elif elongation < 157.5:
        phase_name = "Waxing Gibbous"
    elif elongation < 202.5:
        phase_name = "Full Moon"
    elif elongation < 247.5:
        phase_name = "Waning Gibbous"
    elif elongation < 292.5:
        phase_name = "Last Quarter"
    else:
        phase_name = "Waning Crescent"

    return {
        "date": dt_utc.date().isoformat(),
        "illumination_pct": round(illumination_pct, 2),
        "elongation_deg": round(elongation, 4),
        "phase_name": phase_name,
        "days_from_nearest_new_moon": round(days_to_new, 3),
        "days_from_nearest_full_moon": round(days_to_full, 3),
        "tithi_crosscheck": int(elongation // 12.0) + 1,
        "backend": "ephem",
    }


def compute_all_nakshatra_spans(year: int) -> dict[str, tuple[date, date]]:
    """Compute (start_date, end_date) for solar nakshatras starting within `year`."""
    d = date(year, 1, 1)
    end_d = date(year, 12, 31)
    spans: dict[str, list[date]] = {}
    while d <= end_d:
        nak = sun_nakshatra(d)["nakshatra"]
        spans.setdefault(nak, []).append(d)
        d += timedelta(days=1)

    result: dict[str, tuple[date, date]] = {}
    for nak, days in spans.items():
        # Split into contiguous segments; if a nakshatra wraps year-end,
        # the segment starting in December is the one that begins in `year`.
        segments: list[list[date]] = [[days[0]]]
        for cur in days[1:]:
            if (cur - segments[-1][-1]).days == 1:
                segments[-1].append(cur)
            else:
                segments.append([cur])
        chosen = segments[-1] if len(segments) > 1 else segments[0]
        seg_start, seg_end = chosen[0], chosen[-1]
        if seg_end == end_d:
            nxt = end_d + timedelta(days=1)
            while sun_nakshatra(nxt)["nakshatra"] == nak:
                seg_end = nxt
                nxt += timedelta(days=1)
        result[nak] = (seg_start, seg_end)
    return result


def build_nakshatra_comparison_rows(
    seed_entries: list[dict[str, Any]],
    year: int = 2026,
) -> list[dict[str, Any]]:
    """Compare seeded approximate nakshatra dates with computed astronomical dates."""
    spans = compute_all_nakshatra_spans(year)
    backend = astro_backend()
    rows: list[dict[str, Any]] = []

    for entry in seed_entries:
        nak = normalize_nakshatra_name(entry["nakshatra_name"])
        comp_start, comp_end = spans[nak]

        approx_start_mmdd = entry.get("approx_start_mmdd")
        approx_end_mmdd = entry.get("approx_end_mmdd")
        approx_start = (
            date.fromisoformat(f"{year}-{approx_start_mmdd}") if approx_start_mmdd else None
        )
        if approx_end_mmdd:
            end_year = year + 1 if (approx_start_mmdd and approx_end_mmdd < approx_start_mmdd) else year
            approx_end = date.fromisoformat(f"{end_year}-{approx_end_mmdd}")
        else:
            approx_end = None

        diff_start = (comp_start - approx_start).days if approx_start else None
        if approx_end is not None and comp_end < comp_start:
            diff_end = None
        else:
            diff_end = (comp_end - approx_end).days if approx_end else None
        flag = bool(
            (diff_start is not None and abs(diff_start) > 2)
            or (diff_end is not None and abs(diff_end) > 2)
        )

        rows.append(
            {
                "id": entry["id"],
                "nakshatra_name": nak,
                "source_name": entry["source_name"],
                "source_quality": entry.get("source_quality", "primary_study"),
                "approx_start_date": approx_start.isoformat() if approx_start else None,
                "approx_end_date": approx_end.isoformat() if approx_end else None,
                "computed_start_date": comp_start.isoformat(),
                "computed_end_date": comp_end.isoformat(),
                "diff_start_days": diff_start,
                "diff_end_days": diff_end,
                "flag_over_2_days": flag,
                "astro_backend": backend,
                "reference_year": year,
                "notes": entry.get("notes"),
            }
        )

    return rows
