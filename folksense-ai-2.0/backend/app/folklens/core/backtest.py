"""Deterministic weather-archive backtester for FolkLens indicators."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import httpx
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportion_confint

from .. import config
from .astro import moon_phase, normalize_nakshatra_name, sun_nakshatra, tithi
from ..db.store import fetch_indicators, get_connection


def _cache_paths(lat: float, lon: float, cache_dir: Path | None = None) -> tuple[Path, Path]:
    base = Path(cache_dir) if cache_dir else config.WEATHER_CACHE_DIR
    base.mkdir(parents=True, exist_ok=True)
    stem = f"open_meteo_{lat:.4f}_{lon:.4f}"
    return base / f"{stem}.csv", base / f"{stem}.meta.json"


def fetch_open_meteo_precipitation(
    lat: float,
    lon: float,
    start_date: str = config.ARCHIVE_START_DATE,
    end_date: str | None = None,
    cache_dir: Path | None = None,
    force_refresh: bool = False,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Fetch daily precipitation_sum from Open-Meteo archive and cache locally.

    Returns (df, metadata) where df has columns ['date', 'precip_mm'] and
    metadata marks data_provenance = 'real'.
    """
    if end_date is None:
        end_date = (date.today() - timedelta(days=5)).isoformat()

    csv_path, meta_path = _cache_paths(lat, lon, cache_dir=cache_dir)

    if not force_refresh and csv_path.exists() and meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        df = pd.read_csv(csv_path)
        df["date"] = pd.to_datetime(df["date"]).dt.date
        df["precip_mm"] = pd.to_numeric(df["precip_mm"], errors="coerce")
        meta["loaded_from_cache"] = True
        return df, meta

    params = {
        "latitude": round(lat, 4),
        "longitude": round(lon, 4),
        "start_date": start_date,
        "end_date": end_date,
        "daily": "precipitation_sum",
        "timezone": "auto",
    }
    resp = httpx.get(config.OPEN_METEO_ARCHIVE_URL, params=params, timeout=60)
    resp.raise_for_status()
    payload = resp.json()

    daily = payload.get("daily") or {}
    dates = daily.get("time") or []
    precip = daily.get("precipitation_sum") or []
    if not dates or len(dates) != len(precip):
        raise ValueError("Unexpected Open-Meteo response structure for daily precipitation_sum.")

    df = pd.DataFrame({"date": dates, "precip_mm": precip})
    df.to_csv(csv_path, index=False)

    meta = {
        "source_name": "Open-Meteo Historical Weather Archive API",
        "source_url": str(resp.url),
        "lat": float(payload.get("latitude", lat)),
        "lon": float(payload.get("longitude", lon)),
        "timezone": payload.get("timezone", "auto"),
        "start_date": str(dates[0]),
        "end_date": str(dates[-1]),
        "n_days": len(dates),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "data_provenance": "real",
        "loaded_from_cache": False,
    }
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    df["date"] = pd.to_datetime(df["date"]).dt.date
    df["precip_mm"] = pd.to_numeric(df["precip_mm"], errors="coerce")
    return df, meta


def _prepare_daily_table(df: pd.DataFrame, rain_threshold_mm: float) -> pd.DataFrame:
    """Attach year, rain_day, sun_nakshatra, and moon distances to daily DataFrame."""
    work = df.copy()
    work = work.dropna(subset=["date", "precip_mm"]).sort_values("date").reset_index(drop=True)
    dates = work["date"].tolist()
    work["year"] = [d.year for d in dates]
    work["rain_day"] = work["precip_mm"] >= rain_threshold_mm
    work["nakshatra"] = [sun_nakshatra(d)["nakshatra"] for d in dates]
    moon_infos = [moon_phase(d) for d in dates]
    work["days_from_new_moon"] = [m["days_from_nearest_new_moon"] for m in moon_infos]
    work["days_from_full_moon"] = [m["days_from_nearest_full_moon"] for m in moon_infos]
    return work


def _complete_years(work: pd.DataFrame, min_days_in_year: int = 330) -> list[int]:
    counts = work.groupby("year")["date"].count()
    return sorted(int(y) for y, cnt in counts.items() if cnt >= min_days_in_year)


def _permutation_pvalue_binary(
    antecedent: np.ndarray,
    consequent: np.ndarray,
    n_resamples: int,
    seed: int,
) -> tuple[float | None, float | None]:
    """One-sided permutation p-value and null mean hit rate for P(consequent=1 | antecedent=1)."""
    n_cond = int(antecedent.sum())
    n_total = len(antecedent)
    if n_cond == 0 or n_cond == n_total:
        null_mean = float(consequent.mean()) if n_total > 0 else None
        return None, null_mean

    obs_rate = float(consequent[antecedent].mean())
    rng = np.random.default_rng(seed)
    ge_count = 0
    perm_rates = np.empty(n_resamples, dtype=float)
    for i in range(n_resamples):
        perm_c = rng.permutation(consequent)
        pr = float(perm_c[antecedent].mean())
        perm_rates[i] = pr
        if pr >= obs_rate - 1e-12:
            ge_count += 1
    p_val = float((ge_count + 1) / (n_resamples + 1))
    return p_val, float(perm_rates.mean())


def _evaluate_nakshatra_sequence(
    work: pd.DataFrame,
    years: list[int],
    rule: dict[str, Any],
) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    """Evaluate nakshatra sequence rules (IND_ADRA_NEXT3, IND_PUNARVASU_PUSHYA)."""
    ant_nak = normalize_nakshatra_name(rule["antecedent"]["nakshatra"])
    min_ant_days = int(rule["antecedent"].get("min_rain_days", 1))
    cons_naks = [normalize_nakshatra_name(n) for n in rule["consequent"]["nakshatras"]]
    min_cons_days = int(rule["consequent"].get("min_rain_days_each", 1))

    ant_vec: list[bool] = []
    cons_vec: list[bool] = []
    yearly_records: list[dict[str, Any]] = []

    by_year = {y: grp for y, grp in work.groupby("year")}
    for y in years:
        grp = by_year[y]
        ant_sub = grp[grp["nakshatra"] == ant_nak]
        if ant_sub.empty:
            continue
        ant_rain_days = int(ant_sub["rain_day"].sum())
        ant_met = ant_rain_days >= min_ant_days

        cons_ok = True
        cons_counts: dict[str, int] = {}
        for c_nak in cons_naks:
            c_sub = grp[grp["nakshatra"] == c_nak]
            if c_sub.empty:
                cons_ok = False
                cons_counts[c_nak] = 0
            else:
                cnt = int(c_sub["rain_day"].sum())
                cons_counts[c_nak] = cnt
                if cnt < min_cons_days:
                    cons_ok = False

        ant_vec.append(ant_met)
        cons_vec.append(cons_ok)
        yearly_records.append(
            {
                "year": y,
                "antecedent_met": ant_met,
                "antecedent_rain_days": ant_rain_days,
                "consequent_met": cons_ok,
                "consequent_counts": cons_counts,
            }
        )

    return np.array(ant_vec, dtype=bool), np.array(cons_vec, dtype=bool), {
        "evaluated_years": len(yearly_records),
        "baseline_consequent_rate": float(np.mean(cons_vec)) if cons_vec else None,
    }


def _evaluate_nakshatra_dry_spell(
    work: pd.DataFrame,
    years: list[int],
    rule: dict[str, Any],
) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    """Evaluate IND_ROHINI_72 (rain at start of Rohini -> 72 dry days)."""
    ant_nak = normalize_nakshatra_name(rule["antecedent"]["nakshatra"])
    start_days = int(rule["antecedent"].get("start_days", 3))
    dry_days = int(rule["consequent"].get("dry_days_following", config.DRY_SPELL_MIN_DAYS))

    date_to_rain = dict(zip(work["date"], work["rain_day"]))
    by_year = {y: grp for y, grp in work.groupby("year")}

    ant_vec: list[bool] = []
    cons_vec: list[bool] = []

    for y in years:
        grp = by_year[y]
        rohini_dates = sorted(grp[grp["nakshatra"] == ant_nak]["date"].tolist())
        if len(rohini_dates) < start_days:
            continue
        start_window = rohini_dates[:start_days]
        rainy_start = [d for d in start_window if date_to_rain.get(d, False)]
        ant_met = len(rainy_start) > 0
        ref_date = rainy_start[0] if ant_met else start_window[-1]

        following_dates = [ref_date + timedelta(days=k) for k in range(1, dry_days + 1)]
        if not all(fd in date_to_rain for fd in following_dates):
            continue
        is_dry_spell = not any(date_to_rain[fd] for fd in following_dates)
        ant_vec.append(ant_met)
        cons_vec.append(is_dry_spell)

    return np.array(ant_vec, dtype=bool), np.array(cons_vec, dtype=bool), {
        "evaluated_years": len(ant_vec),
        "baseline_consequent_rate": float(np.mean(cons_vec)) if cons_vec else None,
        "proxy_note": "Lightning/thunder absent from archive; evaluated rain-day proxy at start of Rohini.",
    }


def _evaluate_lunar_tithi_fortnight(
    work: pd.DataFrame,
    years: list[int],
    rule: dict[str, Any],
    lat: float,
    lon: float,
    reference_median_mm: float | None = None,
) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    """Evaluate IND_ASHADH_2_5 using Amanta lunar calendar at (lat, lon)."""
    target_month = rule["antecedent"]["lunar_month"]
    target_paksha = rule["antecedent"]["paksha"]
    target_tithis = set(int(t) for t in rule["antecedent"]["tithis"])
    cons_windows = {(w["lunar_month"], w["paksha"]) for w in rule["consequent"]["windows"]}

    # Ashadh / Shravan always fall between May 15 and Oct 15
    in_season = np.array(
        [date(d.year, 5, 15) <= d <= date(d.year, 10, 15) for d in work["date"]],
        dtype=bool,
    )
    seasonal = work[work["year"].isin(years) & in_season].copy()

    tithi_rows = [tithi(d, lat=lat, lon=lon) for d in seasonal["date"]]
    seasonal["lunar_month"] = [r["lunar_month_amanta"] for r in tithi_rows]
    seasonal["paksha"] = [r["paksha"] for r in tithi_rows]
    seasonal["paksha_tithi"] = [r["paksha_tithi"] for r in tithi_rows]
    seasonal["is_adhika"] = [r["is_adhika_month"] for r in tithi_rows]

    per_year_data: list[tuple[int, bool, float]] = []
    for y, grp in seasonal.groupby("year"):
        non_adhika = grp[~grp["is_adhika"]]
        ant_rows = non_adhika[
            (non_adhika["lunar_month"] == target_month)
            & (non_adhika["paksha"] == target_paksha)
            & (non_adhika["paksha_tithi"].isin(target_tithis))
        ]
        if ant_rows["paksha_tithi"].nunique() < len(target_tithis):
            continue
        # If a tithi spans two sunrises, count rain if any day of that tithi rained
        tithi_rain = ant_rows.groupby("paksha_tithi")["rain_day"].any()
        ant_met = bool(all(tithi_rain.get(t, False) for t in target_tithis))

        cons_mask = np.array(
            [
                (m, p) in cons_windows
                for m, p in zip(non_adhika["lunar_month"], non_adhika["paksha"])
            ],
            dtype=bool,
        )
        cons_rows = non_adhika[cons_mask]
        if cons_rows.empty:
            continue
        cons_precip = float(cons_rows["precip_mm"].sum())
        per_year_data.append((int(y), ant_met, cons_precip))

    if not per_year_data:
        return np.array([], dtype=bool), np.array([], dtype=bool), {"evaluated_years": 0}

    precip_vals = np.array([row[2] for row in per_year_data], dtype=float)
    threshold_median = (
        float(reference_median_mm)
        if reference_median_mm is not None
        else float(np.median(precip_vals))
    )
    ant_vec = np.array([row[1] for row in per_year_data], dtype=bool)
    cons_vec = precip_vals > threshold_median
    return ant_vec, cons_vec, {
        "evaluated_years": len(per_year_data),
        "consequent_median_mm": round(threshold_median, 2),
        "baseline_consequent_rate": float(np.mean(cons_vec)),
    }


def _evaluate_moon_phase_rain(
    work: pd.DataFrame,
    years: list[int],
    rule: dict[str, Any],
    window_days: int,
    n_resamples: int,
    seed: int,
) -> dict[str, Any]:
    """Evaluate IND_AMAVASYA_RAIN / IND_PURNIMA_RAIN by lunar cycle.

    Within each lunar cycle in `years`, check whether rain occurred within
    +/- `window_days` of the target phase (new_moon or full_moon).
    Permutation test shifts the rain-day series circularly within each year
    to preserve monsoon seasonality while testing phase clustering.
    """
    sub = work[work["year"].isin(years)].copy().reset_index(drop=True)
    if sub.empty:
        return {
            "n_condition_met": 0,
            "n_hits": None,
            "hit_rate": None,
            "ci_low": None,
            "ci_high": None,
            "p_value": None,
            "status": "not enough data",
            "extra": {"evaluated_cycles": 0},
        }

    phase_col = (
        "days_from_new_moon"
        if rule["phase"] == "new_moon"
        else "days_from_full_moon"
    )
    dists = sub[phase_col].to_numpy(dtype=float)
    in_window = dists <= float(window_days)

    # Group contiguous in-window days into individual lunar-phase events
    event_ids = np.full(len(sub), -1, dtype=int)
    cur_event = -1
    prev_in = False
    for i, flag in enumerate(in_window):
        if flag and not prev_in:
            cur_event += 1
        if flag:
            event_ids[i] = cur_event
        prev_in = bool(flag)

    n_events = cur_event + 1
    if n_events < config.BASELINE_COMPARISON_YEARS_MIN:
        return {
            "n_condition_met": n_events,
            "n_hits": None,
            "hit_rate": None,
            "ci_low": None,
            "ci_high": None,
            "p_value": None,
            "status": "not enough data",
            "extra": {"evaluated_cycles": n_events},
        }

    rain_arr = sub["rain_day"].to_numpy(dtype=bool)
    in_event_mask = event_ids >= 0
    valid_event_ids = event_ids[in_event_mask]

    obs_hits = int((np.bincount(valid_event_ids, weights=rain_arr[in_event_mask], minlength=n_events) > 0).sum())
    obs_rate = obs_hits / n_events
    ci_low, ci_high = proportion_confint(
        obs_hits, n_events, alpha=1.0 - config.CONFIDENCE_LEVEL, method="wilson"
    )

    # Circular shift within each year preserves seasonal rain clustering
    year_slices = [
        np.where(sub["year"].to_numpy() == y)[0] for y in years if (sub["year"] == y).any()
    ]
    rng = np.random.default_rng(seed)
    ge_count = 0
    perm_rates = np.empty(n_resamples, dtype=float)
    shifted_rain = np.empty_like(rain_arr)
    for i in range(n_resamples):
        for idx in year_slices:
            shift = int(rng.integers(0, len(idx)))
            shifted_rain[idx] = np.roll(rain_arr[idx], shift)
        perm_hits = int(
            (np.bincount(valid_event_ids, weights=shifted_rain[in_event_mask], minlength=n_events) > 0).sum()
        )
        pr = perm_hits / n_events
        perm_rates[i] = pr
        if pr >= obs_rate - 1e-12:
            ge_count += 1
    p_val = float((ge_count + 1) / (n_resamples + 1))

    return {
        "n_condition_met": int(n_events),
        "n_hits": int(obs_hits),
        "hit_rate": float(obs_rate),
        "baseline_hit_rate": float(perm_rates.mean()),
        "n_years_possible": int(len(years)),
        "ci_low": float(ci_low),
        "ci_high": float(ci_high),
        "p_value": p_val,
        "status": "ok",
        "extra": {
            "evaluated_cycles": int(n_events),
            "evaluated_years": int(len(years)),
            "daily_rain_rate_in_window": float(rain_arr[in_window].mean()),
            "daily_rain_rate_outside_window": float(rain_arr[~in_window].mean()),
        },
    }


def _summarize_binary_test(
    ant_vec: np.ndarray,
    cons_vec: np.ndarray,
    n_resamples: int,
    seed: int,
    extra: dict[str, Any],
) -> dict[str, Any]:
    """Compute Wilson 95% CI and permutation p-value; enforce n_condition_met >= 5."""
    n_cond = int(ant_vec.sum())
    n_possible = int(extra.get("evaluated_years", len(ant_vec)))
    if n_cond < config.BASELINE_COMPARISON_YEARS_MIN:
        return {
            "n_condition_met": n_cond,
            "n_hits": None,
            "hit_rate": None,
            "baseline_hit_rate": float(cons_vec.mean()) if len(cons_vec) > 0 else None,
            "n_years_possible": n_possible,
            "ci_low": None,
            "ci_high": None,
            "p_value": None,
            "status": "not enough data",
            "extra": extra,
        }

    n_hits = int(cons_vec[ant_vec].sum())
    hit_rate = n_hits / n_cond
    ci_low, ci_high = proportion_confint(
        n_hits, n_cond, alpha=1.0 - config.CONFIDENCE_LEVEL, method="wilson"
    )
    p_val, null_hit_rate = _permutation_pvalue_binary(
        ant_vec, cons_vec, n_resamples=n_resamples, seed=seed
    )

    return {
        "n_condition_met": n_cond,
        "n_hits": n_hits,
        "hit_rate": float(hit_rate),
        "baseline_hit_rate": null_hit_rate,
        "n_years_possible": n_possible,
        "ci_low": float(ci_low),
        "ci_high": float(ci_high),
        "p_value": p_val,
        "status": "ok",
        "extra": extra,
    }


def _evaluate_nakshatra_occurrence(
    work: pd.DataFrame,
    years: list[int],
    rule: dict[str, Any],
    n_resamples: int,
    seed: int,
) -> dict[str, Any]:
    """Evaluate reliability of rain occurring within a single nakshatra across years."""
    target_nak = normalize_nakshatra_name(rule["nakshatra"])
    min_days = int(rule.get("min_rain_days", 1))

    sub = work[work["year"].isin(years)].copy().reset_index(drop=True)
    if sub.empty:
        return {
            "n_condition_met": 0,
            "n_hits": None,
            "hit_rate": None,
            "ci_low": None,
            "ci_high": None,
            "p_value": None,
            "status": "not enough data",
            "extra": {"evaluated_years": 0},
        }

    is_target = (sub["nakshatra"] == target_nak).to_numpy(dtype=bool)
    rain_arr = sub["rain_day"].to_numpy(dtype=bool)
    year_arr = sub["year"].to_numpy(dtype=int)

    valid_years: list[int] = []
    year_slices: list[np.ndarray] = []
    target_masks_per_year: list[np.ndarray] = []
    obs_hits = 0

    for y in years:
        y_idx = np.where(year_arr == y)[0]
        if len(y_idx) == 0:
            continue
        t_mask = is_target[y_idx]
        if not t_mask.any():
            continue
        valid_years.append(y)
        year_slices.append(y_idx)
        target_masks_per_year.append(t_mask)
        if int(rain_arr[y_idx][t_mask].sum()) >= min_days:
            obs_hits += 1

    n_eval = len(valid_years)
    if n_eval < config.BASELINE_COMPARISON_YEARS_MIN:
        return {
            "n_condition_met": n_eval,
            "n_hits": None,
            "hit_rate": None,
            "ci_low": None,
            "ci_high": None,
            "p_value": None,
            "status": "not enough data",
            "extra": {"evaluated_years": n_eval},
        }

    obs_rate = obs_hits / n_eval
    ci_low, ci_high = proportion_confint(
        obs_hits, n_eval, alpha=1.0 - config.CONFIDENCE_LEVEL, method="wilson"
    )

    rng = np.random.default_rng(seed)
    ge_count = 0
    perm_rates = np.empty(n_resamples, dtype=float)
    for i in range(n_resamples):
        perm_hits = 0
        for y_idx, t_mask in zip(year_slices, target_masks_per_year):
            shift = int(rng.integers(0, len(y_idx)))
            shifted = np.roll(rain_arr[y_idx], shift)
            if int(shifted[t_mask].sum()) >= min_days:
                perm_hits += 1
        pr = perm_hits / n_eval
        perm_rates[i] = pr
        if pr >= obs_rate - 1e-12:
            ge_count += 1
    p_val = float((ge_count + 1) / (n_resamples + 1))

    return {
        "n_condition_met": int(n_eval),
        "n_hits": int(obs_hits),
        "hit_rate": float(obs_rate),
        "baseline_hit_rate": float(perm_rates.mean()),
        "n_years_possible": int(n_eval),
        "ci_low": float(ci_low),
        "ci_high": float(ci_high),
        "p_value": p_val,
        "status": "ok",
        "extra": {"evaluated_years": int(n_eval), "nakshatra": target_nak},
    }


def _evaluate_span_for_indicator(
    indicator: dict[str, Any],
    work: pd.DataFrame,
    years: list[int],
    lat: float,
    lon: float,
    window_days: int,
    n_resamples: int,
    seed: int,
    reference_median_mm: float | None = None,
) -> dict[str, Any]:
    rule = indicator["rule_json"]
    rtype = rule.get("type")

    if rtype == "nakshatra_sequence":
        ant, cons, extra = _evaluate_nakshatra_sequence(work, years, rule)
        return _summarize_binary_test(ant, cons, n_resamples=n_resamples, seed=seed, extra=extra)
    if rtype == "nakshatra_dry_spell":
        ant, cons, extra = _evaluate_nakshatra_dry_spell(work, years, rule)
        return _summarize_binary_test(ant, cons, n_resamples=n_resamples, seed=seed, extra=extra)
    if rtype == "lunar_tithi_fortnight":
        ant, cons, extra = _evaluate_lunar_tithi_fortnight(
            work, years, rule, lat=lat, lon=lon, reference_median_mm=reference_median_mm
        )
        return _summarize_binary_test(ant, cons, n_resamples=n_resamples, seed=seed, extra=extra)
    if rtype == "moon_phase_rain":
        return _evaluate_moon_phase_rain(
            work, years, rule, window_days=window_days, n_resamples=n_resamples, seed=seed
        )
    if rtype == "nakshatra_occurrence":
        return _evaluate_nakshatra_occurrence(
            work, years, rule, n_resamples=n_resamples, seed=seed
        )

    raise ValueError(f"Unsupported backtest rule type {rtype!r} for indicator {indicator['id']}")


def _evaluate_period_splits(
    indicator: dict[str, Any],
    work: pd.DataFrame,
    all_years: list[int],
    period_split: list[tuple[str, int | None, int | None]],
    lat: float,
    lon: float,
    window_days: int,
    n_resamples: int,
    seed: int,
    reference_median_mm: float | None = None,
) -> list[dict[str, Any]]:
    """Evaluate an indicator separately across configured historical period splits.

    Note on year counts:
    - The main discovery span covers 1940-2016 (77 complete years) because the last
      HOLDOUT_YEARS (10 years: 2017-2026) are reserved for out-of-sample confirmation.
    - The default period splits evaluate 1951-1980 (30 years) and 1981-2026 (46 years),
      totaling 76 years across all_years (1940-1950 is before the 1951 split start,
      and 2017-2026 is included in 1981-present).
    """
    period_results: list[dict[str, Any]] = []
    for p_idx, (label, start_y, end_y) in enumerate(period_split):
        p_years = [
            y
            for y in all_years
            if (start_y is None or y >= start_y) and (end_y is None or y <= end_y)
        ]
        if not p_years:
            period_results.append(
                {
                    "period": label,
                    "years_tested": "none",
                    "n_condition_met": 0,
                    "n_hits": None,
                    "hit_rate": None,
                    "ci_low": None,
                    "ci_high": None,
                    "p_value": None,
                    "status": "not enough data",
                }
            )
            continue

        res = _evaluate_span_for_indicator(
            indicator,
            work=work,
            years=p_years,
            lat=lat,
            lon=lon,
            window_days=window_days,
            n_resamples=n_resamples,
            seed=seed + 2000 + p_idx,
            reference_median_mm=reference_median_mm,
        )
        period_results.append(
            {
                "period": label,
                "years_tested": f"{p_years[0]}-{p_years[-1]}",
                "n_condition_met": res["n_condition_met"],
                "n_hits": res["n_hits"],
                "hit_rate": res["hit_rate"],
                "ci_low": res["ci_low"],
                "ci_high": res["ci_high"],
                "p_value": res["p_value"],
                "status": res["status"],
            }
        )
    return period_results


def run_backtest_suite(
    location_name: str = "Sirsi (Uttara Kannada), Malnad",
    lat: float = 14.6195,
    lon: float = 74.8354,
    region: str | None = None,
    precip_df: pd.DataFrame | None = None,
    data_provenance: str = "real",
    rain_threshold_mm: float = config.RAIN_DAY_THRESHOLD_MM,
    moon_window_days: int = config.MOON_PHASE_WINDOW_DAYS,
    holdout_years: int = config.HOLDOUT_YEARS,
    period_split: list[tuple[str, int | None, int | None]] | None = None,
    n_resamples: int = config.PERMUTATION_RESAMPLES,
    seed: int = config.RANDOM_SEED,
    db_path: Path | str | None = None,
    save_to_db: bool = True,
    indicator_ids: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Run deterministic backtests across testable indicators with BH correction, holdout, and period splits."""
    if data_provenance not in {"real", "illustrative"}:
        raise ValueError("data_provenance must be 'real' or 'illustrative'")

    if region is None and location_name in config.DEFAULT_LOCATIONS:
        region = config.DEFAULT_LOCATIONS[location_name].get("region")
    if period_split is None:
        period_split = list(config.DEFAULT_PERIOD_SPLITS)

    if precip_df is None:
        df, weather_meta = fetch_open_meteo_precipitation(lat=lat, lon=lon)
        data_provenance = weather_meta["data_provenance"]
    else:
        df = precip_df.copy()
        df["date"] = pd.to_datetime(df["date"]).dt.date
        df["precip_mm"] = pd.to_numeric(df["precip_mm"], errors="coerce")
        weather_meta = {
            "source_name": "Provided DataFrame",
            "start_date": str(df["date"].min()),
            "end_date": str(df["date"].max()),
            "data_provenance": data_provenance,
        }

    work = _prepare_daily_table(df, rain_threshold_mm=rain_threshold_mm)
    all_years = _complete_years(work)
    if len(all_years) <= holdout_years:
        discovery_years = all_years
        confirm_years: list[int] = []
    else:
        discovery_years = all_years[:-holdout_years]
        confirm_years = all_years[-holdout_years:]

    indicators = fetch_indicators(db_path=db_path)
    if indicator_ids is not None:
        id_set = set(indicator_ids)
        indicators = [ind for ind in indicators if ind["id"] in id_set]
    else:
        indicators = [ind for ind in indicators if ind["testable_from_archive"]]

    results: list[dict[str, Any]] = []
    run_timestamp = datetime.now(timezone.utc).isoformat()

    for idx, ind in enumerate(indicators):
        if not ind["testable_from_archive"]:
            continue

        disc = _evaluate_span_for_indicator(
            ind,
            work=work,
            years=discovery_years,
            lat=lat,
            lon=lon,
            window_days=moon_window_days,
            n_resamples=n_resamples,
            seed=seed + idx,
        )

        ref_median = disc["extra"].get("consequent_median_mm")
        if confirm_years:
            hold = _evaluate_span_for_indicator(
                ind,
                work=work,
                years=confirm_years,
                lat=lat,
                lon=lon,
                window_days=moon_window_days,
                n_resamples=n_resamples,
                seed=seed + 1000 + idx,
                reference_median_mm=ref_median,
            )
            hold["years_tested"] = f"{confirm_years[0]}-{confirm_years[-1]}"
        else:
            hold = None

        splits = _evaluate_period_splits(
            ind,
            work=work,
            all_years=all_years,
            period_split=period_split,
            lat=lat,
            lon=lon,
            window_days=moon_window_days,
            n_resamples=n_resamples,
            seed=seed + idx * 10,
            reference_median_mm=ref_median,
        )

        rule = ind["rule_json"]
        rtype = rule.get("type")
        if rtype == "nakshatra_sequence":
            window_used = f"{rule['antecedent']['nakshatra']} -> {', '.join(rule['consequent']['nakshatras'])}"
        elif rtype == "nakshatra_dry_spell":
            window_used = (
                f"first {rule['antecedent'].get('start_days', 3)}d of {rule['antecedent']['nakshatra']} "
                f"-> {rule['consequent'].get('dry_days_following', config.DRY_SPELL_MIN_DAYS)}d dry"
            )
        elif rtype == "lunar_tithi_fortnight":
            window_used = "Ashadh Shukla 2 & 5 -> Ashadh Krishna + Shravan Shukla"
        elif rtype == "moon_phase_rain":
            window_used = f"+/- {moon_window_days}d around {rule['phase']}"
        elif rtype == "nakshatra_occurrence":
            window_used = f"{rule['nakshatra']} nakshatra"
        else:
            window_used = str(rtype)

        config_logged = {
            "rain_threshold_mm": rain_threshold_mm,
            "window_used": window_used,
            "moon_window_days": moon_window_days,
            "dry_spell_days": config.DRY_SPELL_MIN_DAYS,
            "holdout_years": holdout_years,
            "period_split": period_split,
            "n_resamples": n_resamples,
            "random_seed": seed,
            "confidence_level": config.CONFIDENCE_LEVEL,
            "fdr_alpha": config.FDR_ALPHA,
            "status": disc["status"],
            "baseline_hit_rate": disc.get("baseline_hit_rate"),
            "n_years_possible": disc.get("n_years_possible"),
            "weather_source": weather_meta.get("source_name"),
            "extra": disc["extra"],
        }

        years_label = (
            f"{discovery_years[0]}-{discovery_years[-1]}" if discovery_years else "none"
        )
        results.append(
            {
                "indicator_id": ind["id"],
                "location": location_name,
                "region": region,
                "lat": float(lat),
                "lon": float(lon),
                "years_tested": years_label,
                "n_years_possible": disc.get("n_years_possible"),
                "n_condition_met": disc["n_condition_met"],
                "n_hits": disc["n_hits"],
                "hit_rate": disc["hit_rate"],
                "baseline_hit_rate": disc.get("baseline_hit_rate"),
                "ci_low": disc["ci_low"],
                "ci_high": disc["ci_high"],
                "p_value": disc["p_value"],
                "p_adjusted": None,
                "method": f"wilson_95 + permutation_{n_resamples} + fdr_bh",
                "rain_threshold_mm": float(rain_threshold_mm),
                "window_used": window_used,
                "config_json": config_logged,
                "holdout_json": hold,
                "period_splits_json": splits,
                "data_provenance": data_provenance,
                "run_at": run_timestamp,
            }
        )

    # Benjamini-Hochberg FDR adjustment across all indicators with valid p-values
    valid_indices = [i for i, r in enumerate(results) if r["p_value"] is not None]
    if valid_indices:
        raw_pvals = [results[i]["p_value"] for i in valid_indices]
        _, adj_pvals, _, _ = multipletests(raw_pvals, alpha=config.FDR_ALPHA, method="fdr_bh")
        for pos, res_idx in enumerate(valid_indices):
            results[res_idx]["p_adjusted"] = float(adj_pvals[pos])

    if save_to_db and results:
        conn = get_connection(db_path)
        try:
            for row in results:
                conn.execute(
                    """
                    INSERT INTO backtest_results (
                        indicator_id, location, region, lat, lon, years_tested,
                        n_condition_met, n_hits, hit_rate, ci_low, ci_high,
                        p_value, p_adjusted, method, rain_threshold_mm,
                        config_json, holdout_json, period_splits_json,
                        data_provenance, run_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row["indicator_id"],
                        row["location"],
                        row["region"],
                        row["lat"],
                        row["lon"],
                        row["years_tested"],
                        row["n_condition_met"],
                        row["n_hits"],
                        row["hit_rate"],
                        row["ci_low"],
                        row["ci_high"],
                        row["p_value"],
                        row["p_adjusted"],
                        row["method"],
                        row["rain_threshold_mm"],
                        json.dumps(row["config_json"], ensure_ascii=False),
                        json.dumps(row["holdout_json"], ensure_ascii=False)
                        if row["holdout_json"] is not None
                        else None,
                        json.dumps(row["period_splits_json"], ensure_ascii=False)
                        if row["period_splits_json"] is not None
                        else None,
                        row["data_provenance"],
                        row["run_at"],
                    ),
                )
            conn.commit()
        finally:
            conn.close()

    return results


if __name__ == "__main__":
    from ..db.store import init_db

    init_db()
    rows = run_backtest_suite()
    for r in rows:
        status = r["config_json"]["status"]
        base_s = (
            f"{r['baseline_hit_rate']:.1%}" if r.get("baseline_hit_rate") is not None else "n/a"
        )
        n_poss = r.get("n_years_possible")
        thresh = r.get("rain_threshold_mm")
        win = r.get("window_used")
        splits_txt = " | ".join(
            f"{s['period']}: {s['n_hits']}/{s['n_condition_met']} ({s['hit_rate']:.1%})"
            if s["status"] == "ok" and s["hit_rate"] is not None
            else f"{s['period']}: not enough data (n={s['n_condition_met']})"
            for s in (r.get("period_splits_json") or [])
        )
        if status == "not enough data":
            print(
                f"{r['indicator_id']} [{r['data_provenance']}]: "
                f"not enough data (n_condition_met={r['n_condition_met']}, "
                f"n_years_possible={n_poss}, baseline={base_s}, "
                f"threshold={thresh}mm, window={win}) || {splits_txt}"
            )
        else:
            p_adj_s = f"{r['p_adjusted']:.4f}" if r["p_adjusted"] is not None else "n/a"
            p_s = f"{r['p_value']:.4f}" if r["p_value"] is not None else "n/a"
            hold = r["holdout_json"]
            hold_txt = (
                f"{hold['n_hits']}/{hold['n_condition_met']}"
                if hold and hold["status"] == "ok"
                else "not enough data"
            )
            print(
                f"{r['indicator_id']} [{r['data_provenance']}]: "
                f"{r['n_hits']}/{r['n_condition_met']} ({r['hit_rate']:.1%}, "
                f"baseline={base_s}, n_years_possible={n_poss}, "
                f"95% CI {r['ci_low']:.1%}-{r['ci_high']:.1%}, "
                f"p={p_s}, p_adj={p_adj_s}, threshold={thresh}mm, window={win}) "
                f"| holdout={hold_txt} || {splits_txt}"
            )
