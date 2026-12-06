"""Pre-registered configuration for FolkLens backtesting and defaults.

Ported from the FolkLens prototype (traditional-remedies/config.py). All
thresholds and windows are fixed BEFORE running backtests so they are never
tuned to improve results. Every backtest run logs these parameters.

Only the file locations differ from the prototype: data ships inside this
package, and the catalogue database lives next to the app's own database.
"""

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
BACKEND_DIR = PACKAGE_DIR.parent.parent
DATA_DIR = PACKAGE_DIR / "data"

DB_PATH = BACKEND_DIR / "folklens.db"
SCHEMA_PATH = PACKAGE_DIR / "db" / "schema.sql"
SEED_INDICATORS_PATH = DATA_DIR / "seed_indicators.json"
SEED_REMEDIES_PATH = DATA_DIR / "seed_remedies.json"
SEED_BIOTIC_COUNTS_PATH = DATA_DIR / "seed_biotic_counts.json"
SEED_NAKSHATRA_DATES_PATH = DATA_DIR / "seed_nakshatra_dates.json"
METHOD_DESCRIPTIONS_PATH = DATA_DIR / "method_descriptions.json"
PROBLEM_CATEGORIES_PATH = DATA_DIR / "problem_categories.json"
SYMPTOM_SYNONYMS_PATH = DATA_DIR / "symptom_synonyms.json"
RED_FLAGS_PATH = DATA_DIR / "red_flags.json"
HOME_CARE_PATH = DATA_DIR / "home_care.json"
CARE_STEPS_PATH = DATA_DIR / "care_steps.json"
COMMON_NAMES_PATH = DATA_DIR / "common_names.json"
DISPLAY_OVERRIDES_PATH = DATA_DIR / "display_overrides.json"
BOOK_EXTRACTS_DIR = DATA_DIR / "book_extracts"
WEATHER_CACHE_DIR = DATA_DIR / "weather_cache"
# Precomputed backtest suites (one JSON per location), so the page works
# offline and instantly, like the prototype's "Demo mode (cached only)".
BACKTEST_CACHE_DIR = DATA_DIR / "backtest_cache"

# Pre-registered rainfall & statistical parameters (do not tune post-hoc)
RAIN_DAY_THRESHOLD_MM = 2.5  # IMD standard rainy-day definition (>= 2.5 mm/day)
SIGNIFICANT_RAIN_PERIOD_MIN_DAYS = 1  # Minimum rainy days in a nakshatra/window to count as "rain"
MOON_PHASE_WINDOW_DAYS = 1  # +/- N days around Amavasya / Purnima
DRY_SPELL_MIN_DAYS = 72  # IND_ROHINI_72 dry spell window
BASELINE_COMPARISON_YEARS_MIN = 5  # Minimum years with condition met to report a rate

HOLDOUT_YEARS = 10  # Last N complete years held out for out-of-sample confirmation
DEFAULT_PERIOD_SPLITS = [
    ("1951-1980", 1951, 1980),
    ("1981-present", 1981, None),
]
PERMUTATION_RESAMPLES = 2000
RANDOM_SEED = 42
CONFIDENCE_LEVEL = 0.95
FDR_ALPHA = 0.05

# Open-Meteo historical archive settings
OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
ARCHIVE_START_DATE = "1940-01-01"

# Default reference locations (Karnataka regions + Saurashtra + CRIDA)
DEFAULT_LOCATIONS = {
    "Belagavi, North Interior Karnataka": {
        "lat": 15.8497,
        "lon": 74.4977,
        "region": "north_interior",
    },
    "Dharwad, North Interior Karnataka": {
        "lat": 15.4589,
        "lon": 75.0078,
        "region": "north_interior",
    },
    "Raichur, North Interior Karnataka": {
        "lat": 16.2120,
        "lon": 77.3439,
        "region": "north_interior",
    },
    "Tumakuru, South Interior Karnataka": {
        "lat": 13.3392,
        "lon": 77.1140,
        "region": "south_interior",
    },
    "Sirsi (Uttara Kannada), Malnad": {
        "lat": 14.6195,
        "lon": 74.8354,
        "region": "malnad",
    },
    "Shivamogga, Malnad": {
        "lat": 13.9299,
        "lon": 75.5681,
        "region": "malnad",
    },
    "Junagadh, Saurashtra (GAU)": {
        "lat": 21.5222,
        "lon": 70.4579,
        "region": "saurashtra",
    },
    "Hyderabad, Telangana (CRIDA)": {
        "lat": 17.3850,
        "lon": 78.4867,
        "region": "andhra_pradesh",
    },
}

# Locations offered in the UI (the prototype's COMPARE_LOCATION_NAMES: the
# seven stations whose archive is cached locally).
COMPARE_LOCATION_NAMES = [
    "Belagavi, North Interior Karnataka",
    "Dharwad, North Interior Karnataka",
    "Raichur, North Interior Karnataka",
    "Tumakuru, South Interior Karnataka",
    "Sirsi (Uttara Kannada), Malnad",
    "Shivamogga, Malnad",
    "Junagadh, Saurashtra (GAU)",
]
