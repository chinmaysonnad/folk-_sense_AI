"""Shared constants: enumerations, agro-climatic regions and season mapping.

Every value here is deliberately stored as plain strings in the database so the
schema stays portable between SQLite (local demo) and PostgreSQL (Supabase).
"""

from __future__ import annotations

from datetime import date

# --- Evaluation / record states -------------------------------------------

EVAL_PENDING = "pending"
EVAL_EVALUATED = "evaluated"
EVAL_UNVERIFIABLE = "unverifiable"
EVAL_AWAITING_PEST = "awaiting_pest_verification"

VERIFICATION_VERIFIED = "verified"
VERIFICATION_UNVERIFIABLE = "unverifiable_missing_weather"
VERIFICATION_AWAITING_PEST = "awaiting_pest_verification"

SOURCE_KIND_FARMER = "farmer"
SOURCE_KIND_DEMO = "demo_historical"

INPUT_VOICE = "voice"
INPUT_TEXT = "text"

# --- Provenance labels (kept visibly distinct in the UI) -------------------

SOURCE_OFFICIAL_FORECAST = "official_forecast"
SOURCE_MODEL_FORECAST = "model_forecast"
SOURCE_HISTORICAL_MEASUREMENT = "historical_measurement"
SOURCE_FOLK_EVIDENCE = "folk_evidence"
SOURCE_AI_INTERPRETATION = "ai_interpretation"

PROVENANCE_LABELS = {
    SOURCE_OFFICIAL_FORECAST: "Official forecast",
    SOURCE_MODEL_FORECAST: "Model-based forecast",
    SOURCE_HISTORICAL_MEASUREMENT: "Historical measurement",
    SOURCE_FOLK_EVIDENCE: "Folk indicator evidence",
    SOURCE_AI_INTERPRETATION: "AI interpretation (unconfirmed)",
}

# --- Crop / alert taxonomy ------------------------------------------------

CROP_STATUS_ACTIVE = "active"
CROP_STATUS_HARVESTED = "harvested"
CROP_STATUS_ABANDONED = "abandoned"

ALERT_HARVEST_RAIN = "harvest_rain_risk"
ALERT_FLOWERING_RAIN = "flowering_rain_risk"
ALERT_HARVEST_WATCH = "harvest_rain_watch"
ALERT_FLOWERING_WATCH = "flowering_rain_watch"
ALERT_HEAT_STRESS = "heat_stress"
ALERT_DRY_SPELL = "dry_spell_risk"
ALERT_PEST_WATCH = "pest_watch"
ALERT_STAGE_ACTION = "stage_action"

SEVERITY_HIGH = "high"
SEVERITY_MEDIUM = "medium"
SEVERITY_LOW = "low"

UNCERTAINTY_OFFICIAL = "Official forecast - deterministic weather model"
UNCERTAINTY_ENSEMBLE = "Model forecast - ensemble spread shown where available"

# --- Seasons --------------------------------------------------------------

SEASONS = ("kharif", "rabi", "summer")

SEASON_LABELS = {
    "kharif": "Kharif (Jun-Oct)",
    "rabi": "Rabi (Nov-Mar)",
    "summer": "Summer (Apr-May)",
}


def season_for(d: date) -> str:
    """Return the agricultural season for a calendar date (India)."""
    m = d.month
    if 6 <= m <= 10:
        return "kharif"
    if m in (11, 12, 1, 2, 3):
        return "rabi"
    return "summer"


# --- Agro-climatic zones (Karnataka) --------------------------------------
# District -> agro-climatic zone. Used for crop/variety suitability checks,
# seasonal baselines and reliability grouping.

DISTRICT_ZONE: dict[str, str] = {
    # Coastal zone
    "Uttara Kannada": "Coastal Zone",
    "Dakshina Kannada": "Coastal Zone",
    "Udupi": "Coastal Zone",
    # Hilly / malnad zone
    "Chikkamagaluru": "Hill Zone",
    "Hassan": "Hill Zone",
    "Kodagu": "Hill Zone",
    "Shivamogga": "Hill Zone",
    # Northern dry zone
    "Bagalkot": "Northern Dry Zone",
    "Bijapur": "Northern Dry Zone",
    "Gadag": "Northern Dry Zone",
    "Koppal": "Northern Dry Zone",
    "Raichur": "Northern Dry Zone",
    "Yadgir": "Northern Dry Zone",
    "Belagavi": "Northern Dry Zone",
    "Dharwad": "Northern Dry Zone",
    "Kalaburagi": "Northern Dry Zone",
    "Vijayanagara": "Northern Dry Zone",
    # Eastern dry zone
    "Bengaluru Rural": "Eastern Dry Zone",
    "Bengaluru Urban": "Eastern Dry Zone",
    "Chikkaballapur": "Eastern Dry Zone",
    "Kolar": "Eastern Dry Zone",
    "Ramanagara": "Eastern Dry Zone",
    "Tumakuru": "Eastern Dry Zone",
    # Southern dry zone
    "Chamarajanagara": "Southern Dry Zone",
    "Chitradurga": "Southern Dry Zone",
    "Davanagere": "Southern Dry Zone",
    "Mandya": "Southern Dry Zone",
    "Mysuru": "Southern Dry Zone",
}

DISTRICTS = sorted(DISTRICT_ZONE)

ZONES = sorted(set(DISTRICT_ZONE.values()))


def zone_for_district(district: str | None) -> str:
    if district and district in DISTRICT_ZONE:
        return DISTRICT_ZONE[district]
    return "Eastern Dry Zone"


# --- Reliability confidence ----------------------------------------------

def confidence_label(sample_size: int, min_support: int = 10) -> str:
    """Confidence wording tied strictly to sample size.

    An indicator is never described as reliable on a small number of records.
    """
    if sample_size < min_support:
        return "insufficient_evidence"
    if sample_size < 30:
        return "low"
    if sample_size < 100:
        return "moderate"
    return "higher"


CONFIDENCE_TEXT = {
    "insufficient_evidence": "Not enough evaluated observations to judge this indicator. Shown for transparency only.",
    "low": "Low confidence: small sample. Treat as a local hint, not a forecast.",
    "moderate": "Moderate confidence: the sample is still modest; seasonal and location bias remain possible.",
    "higher": "Higher confidence for this region and season, but folk indicators are never a substitute for official forecasts.",
}
