"""ORM models for FolkSense AI 2.0.

Tables mirror the "Main data stored by the system" section of the product
spec: farmers, farms/fields, crop catalogue + stage schedules, farmer crops,
folk observations (original statement kept separate from the structured,
farmer-confirmed interpretation), weather records, outcomes, reliability
summaries and farm alerts with farmer feedback.

An extra table (`PestRecord`) exists so pest-related folk claims can be
validated only against verified pest observations / official pest records.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def new_id() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Farmer(Base):
    __tablename__ = "farmers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    account_id: Mapped[str | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    farmer_code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    language: Mapped[str] = mapped_column(String(8), default="en")
    village: Mapped[str] = mapped_column(String(120), default="")
    district: Mapped[str] = mapped_column(String(80), default="")
    region: Mapped[str] = mapped_column(String(80), default="")
    state: Mapped[str] = mapped_column(String(80), default="Karnataka")
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    phone: Mapped[str] = mapped_column(String(24), default="")
    audio_consent: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    farms: Mapped[list["Farm"]] = relationship(back_populates="farmer", cascade="all, delete-orphan")
    crops: Mapped[list["FarmerCrop"]] = relationship(back_populates="farmer", cascade="all, delete-orphan")


class Farm(Base):
    __tablename__ = "farms"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    area_acres: Mapped[float] = mapped_column(Float, default=1.0)
    village: Mapped[str] = mapped_column(String(120), default="")
    district: Mapped[str] = mapped_column(String(80), default="")
    region: Mapped[str] = mapped_column(String(80), default="")
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_ref: Mapped[str] = mapped_column(String(200), default="")
    irrigation: Mapped[str] = mapped_column(String(40), default="rainfed")
    soil_type: Mapped[str] = mapped_column(String(60), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    farmer: Mapped[Farmer] = relationship(back_populates="farms")
    crops: Mapped[list["FarmerCrop"]] = relationship(back_populates="farm")


class CropVariety(Base):
    """Curated crop catalogue entry (variety level, with duration range)."""

    __tablename__ = "crop_varieties"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    crop_key: Mapped[str] = mapped_column(String(60), index=True)
    crop_name: Mapped[str] = mapped_column(String(80))
    local_names: Mapped[dict] = mapped_column(JSON, default=dict)
    variety: Mapped[str] = mapped_column(String(120))
    duration_min_days: Mapped[int] = mapped_column(Integer)
    duration_max_days: Mapped[int] = mapped_column(Integer)
    regions: Mapped[list] = mapped_column(JSON, default=list)
    season_notes: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(240), default="")
    is_perennial: Mapped[bool] = mapped_column(Boolean, default=False)
    display_order: Mapped[int] = mapped_column(Integer, default=0)

    stages: Mapped[list["CropStage"]] = relationship(
        back_populates="variety",
        cascade="all, delete-orphan",
        order_by="CropStage.seq",
    )

    @property
    def typical_duration_days(self) -> int:
        return round((self.duration_min_days + self.duration_max_days) / 2)


class CropStage(Base):
    __tablename__ = "crop_stages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    variety_id: Mapped[str] = mapped_column(
        ForeignKey("crop_varieties.id", ondelete="CASCADE"), index=True
    )
    seq: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(120))
    local_names: Mapped[dict] = mapped_column(JSON, default=dict)
    start_day: Mapped[int] = mapped_column(Integer)
    end_day: Mapped[int] = mapped_column(Integer)
    is_sensitive: Mapped[bool] = mapped_column(Boolean, default=False)
    sensitivity_note: Mapped[str] = mapped_column(Text, default="")
    activities: Mapped[list] = mapped_column(JSON, default=list)

    variety: Mapped[CropVariety] = relationship(back_populates="stages")


class FarmerCrop(Base):
    __tablename__ = "farmer_crops"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), index=True)
    farm_id: Mapped[str] = mapped_column(ForeignKey("farms.id", ondelete="CASCADE"), index=True)
    variety_id: Mapped[str] = mapped_column(ForeignKey("crop_varieties.id"), index=True)
    area_acres: Mapped[float] = mapped_column(Float, default=1.0)
    planting_date: Mapped[date] = mapped_column(Date)
    planting_method: Mapped[str] = mapped_column(String(40), default="sowing")
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)
    observed_stage_name: Mapped[str] = mapped_column(String(120), default="")
    observed_stage_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    farmer_notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    farmer: Mapped[Farmer] = relationship(back_populates="crops")
    farm: Mapped[Farm] = relationship(back_populates="crops")
    variety: Mapped[CropVariety] = relationship()


class FolkObservation(Base):
    """The farmer's original words (and optional audio reference).

    Kept deliberately separate from `ObservationStructure`, which stores the
    AI-extracted + farmer-confirmed fields.
    """

    __tablename__ = "folk_observations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), index=True)
    farm_id: Mapped[str | None] = mapped_column(
        ForeignKey("farms.id", ondelete="SET NULL"), nullable=True, index=True
    )
    crop_id: Mapped[str | None] = mapped_column(
        ForeignKey("farmer_crops.id", ondelete="SET NULL"), nullable=True, index=True
    )
    input_mode: Mapped[str] = mapped_column(String(12), default="text")
    original_text: Mapped[str] = mapped_column(Text)
    transcript: Mapped[str] = mapped_column(Text, default="")
    # The same statement in English, so a record can be read in both the
    # language it was spoken in and in English.
    original_text_en: Mapped[str] = mapped_column(Text, default="")
    language: Mapped[str] = mapped_column(String(8), default="en")
    audio_ref: Mapped[str | None] = mapped_column(String(300), nullable=True)
    audio_retained: Mapped[bool] = mapped_column(Boolean, default=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    district: Mapped[str] = mapped_column(String(80), default="")
    region: Mapped[str] = mapped_column(String(80), default="")
    source_kind: Mapped[str] = mapped_column(String(24), default="farmer", index=True)
    dataset_tag: Mapped[str] = mapped_column(String(60), default="")
    evaluation_status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    evaluation_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # What the farmer says actually happened, independent of the measured
    # weather score. Changeable at any time from the Observations screen.
    reported_occurred: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    reported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    # --- Folk-sign observations saved from the chatbot (services/sign_tracking).
    # These rows have evaluation_status "sign_tracking" and no ObservationStructure,
    # so the indicator evaluator never touches them. original_text holds the
    # farmer's own words (text only, never audio).
    sign_code: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    # chat (saved automatically from Ask FolkSense) | catalogue | web | demo
    sign_source: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    sign_name: Mapped[str] = mapped_column(String(200), default="")
    # folk_collection | found_online | weather_science | no_evidence (null: the
    # bot only asked a clarifying question so far)
    answer_label: Mapped[str | None] = mapped_column(String(24), nullable=True)
    reading_headline: Mapped[str] = mapped_column(Text, default="")
    # rain | heavy_rain | no_rain | drought | good_harvest | poor_harvest | other
    prediction_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    prediction_text: Mapped[str] = mapped_column(Text, default="")
    time_scale: Mapped[str] = mapped_column(String(16), default="")
    window_hours: Mapped[int | None] = mapped_column(Integer, nullable=True)
    check_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    check_date_source: Mapped[str] = mapped_column(String(120), default="")
    forecast_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # yes | no | not_sure
    farmer_verdict: Mapped[str | None] = mapped_column(String(12), nullable=True)
    farmer_verdict_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    farmer_verdict_first_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # hit | miss | unavailable (rain / heavy_rain / no_rain / drought only)
    weather_verdict: Mapped[str | None] = mapped_column(String(12), nullable=True)
    weather_detail: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    weather_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # who counts as one reporter for de-duplication: the farmer id, or a
    # synthetic "demo-NNN" for labelled demo rows
    reporter_key: Mapped[str] = mapped_column(String(64), default="")

    farm: Mapped["Farm | None"] = relationship()
    crop: Mapped["FarmerCrop | None"] = relationship()
    structure: Mapped["ObservationStructure | None"] = relationship(
        back_populates="observation", cascade="all, delete-orphan", uselist=False
    )
    outcome: Mapped["Outcome | None"] = relationship(
        back_populates="observation", cascade="all, delete-orphan", uselist=False
    )


class ObservationStructure(Base):
    """Structured, farmer-confirmed interpretation of an observation."""

    __tablename__ = "observation_structures"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    observation_id: Mapped[str] = mapped_column(
        ForeignKey("folk_observations.id", ondelete="CASCADE"), unique=True, index=True
    )
    indicator_code: Mapped[str] = mapped_column(String(60), index=True)
    indicator_name: Mapped[str] = mapped_column(String(160))
    organism: Mapped[str] = mapped_column(String(120), default="")
    behaviour: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(40), default="weather")
    hypothesis: Mapped[str] = mapped_column(Text, default="")
    prediction_statement: Mapped[str] = mapped_column(Text, default="")
    prediction_window_hours: Mapped[int] = mapped_column(Integer, default=48)
    expected_metric: Mapped[str] = mapped_column(String(40), default="rainfall_sum_mm")
    expected_operator: Mapped[str] = mapped_column(String(8), default=">=")
    expected_threshold: Mapped[float] = mapped_column(Float, default=0.0)
    requires_pest_verification: Mapped[bool] = mapped_column(Boolean, default=False)
    ai_provider: Mapped[str] = mapped_column(String(40), default="rules")
    ai_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    edited_by_farmer: Mapped[bool] = mapped_column(Boolean, default=False)
    extracted_json: Mapped[dict] = mapped_column(JSON, default=dict)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    observation: Mapped[FolkObservation] = relationship(back_populates="structure")


class WeatherRecord(Base):
    __tablename__ = "weather_records"
    __table_args__ = (
        UniqueConstraint("location_key", "record_date", "is_forecast", name="uq_weather_day"),
        Index("ix_weather_lookup", "location_key", "record_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    location_key: Mapped[str] = mapped_column(String(40), index=True)
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    record_date: Mapped[date] = mapped_column(Date)
    rainfall_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    rainfall_probability: Mapped[float | None] = mapped_column(Float, nullable=True)
    temp_max_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    temp_min_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    humidity_mean: Mapped[float | None] = mapped_column(Float, nullable=True)
    pressure_mean: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_forecast: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(80), default="open-meteo")
    source_url: Mapped[str] = mapped_column(String(300), default="")
    is_complete: Mapped[bool] = mapped_column(Boolean, default=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Outcome(Base):
    __tablename__ = "outcomes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    observation_id: Mapped[str] = mapped_column(
        ForeignKey("folk_observations.id", ondelete="CASCADE"), unique=True, index=True
    )
    indicator_code: Mapped[str] = mapped_column(String(60), index=True)
    metric: Mapped[str] = mapped_column(String(40))
    operator: Mapped[str] = mapped_column(String(8))
    threshold: Mapped[float] = mapped_column(Float)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    measured_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    event_occurred: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    verification_status: Mapped[str] = mapped_column(String(40), default="verified")
    data_source: Mapped[str] = mapped_column(String(80), default="open-meteo-archive")
    source_detail: Mapped[str] = mapped_column(String(300), default="")
    missing_reason: Mapped[str] = mapped_column(String(300), default="")
    days_expected: Mapped[int] = mapped_column(Integer, default=0)
    days_observed: Mapped[int] = mapped_column(Integer, default=0)
    region: Mapped[str] = mapped_column(String(80), default="")
    season: Mapped[str] = mapped_column(String(20), default="")
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    observation: Mapped[FolkObservation] = relationship(back_populates="outcome")


class PestRecord(Base):
    """Verified pest observations / official pest records used for pest claims."""

    __tablename__ = "pest_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    farmer_id: Mapped[str | None] = mapped_column(
        ForeignKey("farmers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    farm_id: Mapped[str | None] = mapped_column(
        ForeignKey("farms.id", ondelete="SET NULL"), nullable=True
    )
    crop_key: Mapped[str] = mapped_column(String(60), default="", index=True)
    pest_name: Mapped[str] = mapped_column(String(120))
    severity: Mapped[str] = mapped_column(String(20), default="moderate")
    region: Mapped[str] = mapped_column(String(80), default="", index=True)
    observed_on: Mapped[date] = mapped_column(Date, index=True)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(80), default="field_scouting")
    verification_note: Mapped[str] = mapped_column(String(240), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ReliabilitySummary(Base):
    __tablename__ = "reliability_summaries"
    __table_args__ = (
        UniqueConstraint("indicator_code", "region", "season", "dataset", name="uq_reliability"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    indicator_code: Mapped[str] = mapped_column(String(60), index=True)
    region: Mapped[str] = mapped_column(String(80), default="")
    season: Mapped[str] = mapped_column(String(20), default="")
    dataset: Mapped[str] = mapped_column(String(24), default="farmer")
    sample_size: Mapped[int] = mapped_column(Integer, default=0)
    correct_predictions: Mapped[int] = mapped_column(Integer, default=0)
    false_alarms: Mapped[int] = mapped_column(Integer, default=0)
    unverifiable_count: Mapped[int] = mapped_column(Integer, default=0)
    awaiting_pest_count: Mapped[int] = mapped_column(Integer, default=0)
    hit_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    baseline_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    baseline_sample: Mapped[int] = mapped_column(Integer, default=0)
    baseline_window: Mapped[str] = mapped_column(String(120), default="")
    skill_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence_label: Mapped[str] = mapped_column(String(40), default="insufficient_evidence")
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class FarmAlert(Base):
    __tablename__ = "farm_alerts"
    __table_args__ = (
        UniqueConstraint("crop_id", "alert_type", "window_start", name="uq_alert_once"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), index=True)
    crop_id: Mapped[str | None] = mapped_column(
        ForeignKey("farmer_crops.id", ondelete="CASCADE"), nullable=True, index=True
    )
    farm_id: Mapped[str | None] = mapped_column(
        ForeignKey("farms.id", ondelete="SET NULL"), nullable=True
    )
    alert_type: Mapped[str] = mapped_column(String(40), index=True)
    severity: Mapped[str] = mapped_column(String(16), default="medium")
    title: Mapped[str] = mapped_column(String(200))
    reason: Mapped[str] = mapped_column(Text)
    primary_source: Mapped[str] = mapped_column(String(40), default="official_forecast")
    secondary_sources: Mapped[list] = mapped_column(JSON, default=list)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    uncertainty_label: Mapped[str] = mapped_column(String(200), default="")
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    viewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    feedback: Mapped[list["AlertFeedback"]] = relationship(
        back_populates="alert", cascade="all, delete-orphan"
    )


class AlertFeedback(Base):
    __tablename__ = "alert_feedback"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    alert_id: Mapped[str] = mapped_column(
        ForeignKey("farm_alerts.id", ondelete="CASCADE"), index=True
    )
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), index=True)
    useful: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    field_report: Mapped[str] = mapped_column(Text, default="")
    verified_outcome: Mapped[str] = mapped_column(String(60), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    alert: Mapped[FarmAlert] = relationship(back_populates="feedback")


class BaselineCache(Base):
    __tablename__ = "baseline_cache"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    cache_key: Mapped[str] = mapped_column(String(180), unique=True, index=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Account(Base):
    """Email + password account. Each farmer profile belongs to one account."""

    __tablename__ = "accounts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    # Empty when the password is held by Supabase Auth instead.
    password_hash: Mapped[str] = mapped_column(String(200), default="")
    # `sub` of the Supabase Auth user, when that provider handles credentials.
    supabase_user_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True, unique=True, index=True
    )
    # E.164 phone number for accounts that sign in with an SMS code. Such
    # accounts carry a placeholder email (see routers/auth.py PHONE_EMAIL_DOMAIN).
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(120), default="")
    language: Mapped[str] = mapped_column(String(8), default="en")
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    email_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    farmers: Mapped[list["Farmer"]] = relationship()


class AuthSession(Base):
    """Opaque bearer token. Deleting the row signs the account out."""

    __tablename__ = "auth_sessions"

    token: Mapped[str] = mapped_column(String(64), primary_key=True)
    account_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AuthToken(Base):
    """Single-use token for email verification or password reset.

    Only the SHA-256 hash is stored, so a database read cannot be replayed as a
    working link.
    """

    __tablename__ = "auth_tokens"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    account_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    purpose: Mapped[str] = mapped_column(String(32), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AppMeta(Base):
    """Small key/value store for seed markers and worker bookkeeping."""

    __tablename__ = "app_meta"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class HealthPlant(Base):
    """A medicinal plant record for the human-health assistant (Remedies page).

    Loaded from backend/data/health/plants_*.json (upsert by id), with
    health_safety_overrides.json merged on top. Plant data only: no user
    messages or health details are ever stored here or anywhere else.
    """

    __tablename__ = "health_plants"

    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    names: Mapped[dict] = mapped_column(JSON, default=dict)
    botanical: Mapped[str] = mapped_column(String(200), default="")
    parts: Mapped[list] = mapped_column(JSON, default=list)
    uses: Mapped[list] = mapped_column(JSON, default=list)
    cited: Mapped[str] = mapped_column(Text, default="")
    name_clash_with: Mapped[list] = mapped_column(JSON, default=list)
    risk: Mapped[str] = mapped_column(String(40), default="")
    pregnancy_caution: Mapped[bool] = mapped_column(Boolean, default=False)
    caution_note: Mapped[str] = mapped_column(Text, default="")
    emergency_only_uses: Mapped[list] = mapped_column(JSON, default=list)
    endangered_wild: Mapped[bool] = mapped_column(Boolean, default=False)
    source_file: Mapped[str] = mapped_column(String(120), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class WebLookup(Base):
    """A chatbot web lookup: a sign that is not in the folk collection (Tier 2),
    or the science check for a matched sign (query_key "science:<sign id>",
    label SCIENCE_STRONG / SCIENCE_PARTIAL / SCIENCE_NONE / SCIENCE_UNKNOWN).

    Saved for human review only: nothing here is added to the catalogue
    automatically. status: unreviewed | approved | rejected.
    """

    __tablename__ = "web_lookups"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    query: Mapped[str] = mapped_column(String(300), index=True)
    query_key: Mapped[str] = mapped_column(String(300), index=True)
    language: Mapped[str] = mapped_column(String(8), default="en")
    label: Mapped[str] = mapped_column(String(40))
    summary: Mapped[str] = mapped_column(Text, default="")
    science: Mapped[str] = mapped_column(Text, default="")
    sources: Mapped[list] = mapped_column(JSON, default=list)
    provider: Mapped[str] = mapped_column(String(40), default="")
    status: Mapped[str] = mapped_column(String(20), default="unreviewed", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
