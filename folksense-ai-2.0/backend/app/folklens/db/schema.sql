-- FolkLens SQLite Schema
-- Deterministic storage for traditional weather/astronomical indicators,
-- folk remedies, backtest results, source citations, biotic counts, and nakshatra dates.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY,
    citation TEXT NOT NULL,
    url TEXT,
    type TEXT NOT NULL CHECK (
        type IN (
            'historical_ethnography',
            'peer_reviewed',
            'news_feature',
            'opinion',
            'farmer_reported',
            'ngo_publication',
            'published_study',
            'institutional_report',
            'review_mention',
            'fact_check'
        )
    ),
    source_quality TEXT NOT NULL DEFAULT 'secondary_report' CHECK (
        source_quality IN ('primary_study', 'secondary_report', 'opinion')
    ),
    reliability_note TEXT
);

CREATE TABLE IF NOT EXISTS indicators (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL CHECK (
        category IN (
            'tithi',
            'nakshatra',
            'rainfall',
            'phenology',
            'wind',
            'animal'
        )
    ),
    entry_kind TEXT NOT NULL DEFAULT 'indicator' CHECK (
        entry_kind IN ('indicator', 'decision_rule')
    ),
    belief_text TEXT NOT NULL,
    rule_json TEXT NOT NULL,
    region TEXT CHECK (
        region IS NULL OR region IN (
            'coastal_karnataka',
            'malnad',
            'north_interior',
            'south_interior',
            'goa_konkan',
            'national',
            'saurashtra',
            'andhra_pradesh',
            'wayanad_kerala'
        )
    ),
    region_origin TEXT NOT NULL,
    source_citation TEXT NOT NULL,
    source_url TEXT,
    source_type TEXT NOT NULL DEFAULT 'farmer_reported' CHECK (
        source_type IN (
            'historical_ethnography',
            'peer_reviewed',
            'news_feature',
            'opinion',
            'farmer_reported',
            'ngo_publication',
            'published_study',
            'institutional_report',
            'review_mention',
            'fact_check'
        )
    ),
    evidence_label TEXT NOT NULL DEFAULT 'not_yet_tested' CHECK (
        evidence_label IN (
            'supported',
            'partly_supported',
            'not_supported',
            'not_yet_tested',
            'unsafe_or_risky'
        )
    ),
    testable_from_archive INTEGER NOT NULL CHECK (testable_from_archive IN (0, 1)),
    notes TEXT
);

CREATE TABLE IF NOT EXISTS remedies (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    plant_or_material TEXT NOT NULL,
    part TEXT NOT NULL,
    use_category TEXT NOT NULL,
    region TEXT CHECK (
        region IS NULL OR region IN (
            'coastal_karnataka',
            'malnad',
            'north_interior',
            'south_interior',
            'goa_konkan',
            'national',
            'saurashtra',
            'andhra_pradesh',
            'wayanad_kerala'
        )
    ),
    region_origin TEXT NOT NULL,
    evidence_label TEXT NOT NULL CHECK (
        evidence_label IN (
            'supported',
            'partly_supported',
            'not_supported',
            'not_yet_tested',
            'unsafe_or_risky'
        )
    ),
    has_safety_risk INTEGER NOT NULL DEFAULT 0 CHECK (has_safety_risk IN (0, 1)),
    serious_condition_flag INTEGER NOT NULL DEFAULT 0 CHECK (serious_condition_flag IN (0, 1)),
    name_uncertain INTEGER NOT NULL DEFAULT 0 CHECK (name_uncertain IN (0, 1)),
    -- Optional, archivist-written paraphrase of how the source describes the method.
    -- Never filled automatically; NULL/empty means no method line is shown.
    method_description TEXT,
    evidence_note TEXT,
    caution_note TEXT,
    method_sources TEXT,
    method_checked INTEGER NOT NULL DEFAULT 0 CHECK (method_checked IN (0, 1)),
    evidence_summary TEXT NOT NULL,
    safety_note TEXT NOT NULL,
    source_type TEXT NOT NULL CHECK (
        source_type IN (
            'historical_ethnography',
            'peer_reviewed',
            'news_feature',
            'opinion',
            'farmer_reported',
            'ngo_publication',
            'published_study',
            'institutional_report',
            'review_mention',
            'fact_check'
        )
    ),
    sources_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS backtest_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    indicator_id TEXT NOT NULL,
    location TEXT NOT NULL,
    region TEXT,
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    years_tested TEXT NOT NULL,
    n_condition_met INTEGER NOT NULL,
    n_hits INTEGER,
    hit_rate REAL,
    ci_low REAL,
    ci_high REAL,
    p_value REAL,
    p_adjusted REAL,
    method TEXT NOT NULL,
    rain_threshold_mm REAL NOT NULL,
    config_json TEXT NOT NULL,
    holdout_json TEXT,
    period_splits_json TEXT,
    data_provenance TEXT NOT NULL DEFAULT 'real' CHECK (
        data_provenance IN ('real', 'illustrative')
    ),
    run_at TEXT NOT NULL,
    FOREIGN KEY (indicator_id) REFERENCES indicators (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS biotic_indicator_counts (
    id TEXT PRIMARY KEY,
    taxon_group TEXT NOT NULL,
    indicator_count INTEGER NOT NULL,
    region TEXT,
    source_citation TEXT NOT NULL,
    source_url TEXT,
    source_type TEXT NOT NULL CHECK (
        source_type IN (
            'historical_ethnography',
            'peer_reviewed',
            'news_feature',
            'opinion',
            'farmer_reported',
            'ngo_publication',
            'published_study',
            'institutional_report',
            'review_mention',
            'fact_check'
        )
    ),
    notes TEXT
);

CREATE TABLE IF NOT EXISTS nakshatra_dates (
    id TEXT PRIMARY KEY,
    nakshatra_name TEXT NOT NULL,
    source_name TEXT NOT NULL,
    source_quality TEXT NOT NULL DEFAULT 'primary_study' CHECK (
        source_quality IN ('primary_study', 'secondary_report', 'opinion')
    ),
    approx_start_date TEXT,
    approx_end_date TEXT,
    computed_start_date TEXT NOT NULL,
    computed_end_date TEXT NOT NULL,
    diff_start_days INTEGER,
    diff_end_days INTEGER,
    flag_over_2_days INTEGER NOT NULL DEFAULT 0 CHECK (flag_over_2_days IN (0, 1)),
    astro_backend TEXT NOT NULL,
    reference_year INTEGER NOT NULL,
    notes TEXT
);
