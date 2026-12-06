"""Pydantic request models (validation happens at the API boundary)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Language = Literal["en", "kn", "hi", "mr"]


class AccountRegister(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=200)
    password: str = Field(min_length=8, max_length=200)
    language: Language = "en"
    village: str = Field(default="", max_length=120)
    district: str = Field(default="", max_length=80)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class AccountLogin(BaseModel):
    email: str = Field(min_length=5, max_length=200)
    password: str = Field(min_length=1, max_length=200)


class EmailRequest(BaseModel):
    email: str = Field(min_length=5, max_length=200)


class EmailCodeVerify(BaseModel):
    email: str = Field(min_length=5, max_length=200)
    code: str = Field(min_length=4, max_length=12)


class PhoneStart(BaseModel):
    phone: str = Field(min_length=6, max_length=24)
    # "login" texts a code only to a registered number; "register" creates one.
    mode: Literal["login", "register"] = "login"
    name: str = Field(default="", max_length=120)


class PhoneVerify(BaseModel):
    phone: str = Field(min_length=6, max_length=24)
    code: str = Field(min_length=4, max_length=12)
    # Profile details for a new account (ignored for an existing one).
    name: str = Field(default="", max_length=120)
    language: Language = "en"
    village: str = Field(default="", max_length=120)
    district: str = Field(default="", max_length=80)


class TokenRequest(BaseModel):
    # Also carries a Supabase access token (a JWT), which is long.
    token: str = Field(min_length=10, max_length=4096)


class PasswordResetConfirm(BaseModel):
    # Also carries a Supabase access token (a JWT), which is long.
    token: str = Field(min_length=10, max_length=4096)
    password: str = Field(min_length=8, max_length=200)


class FarmerCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    language: Language = "en"
    village: str = Field(default="", max_length=120)
    district: str = Field(default="", max_length=80)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    phone: str = Field(default="", max_length=24)
    audio_consent: bool = True


class FarmerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    language: Language | None = None
    village: str | None = None
    district: str | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    phone: str | None = None
    audio_consent: bool | None = None


class FarmCreate(BaseModel):
    farmer_id: str
    name: str = Field(min_length=2, max_length=120)
    area_acres: float = Field(gt=0, le=10000)
    village: str = ""
    district: str = ""
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    location_ref: str = ""
    irrigation: str = "rainfed"
    soil_type: str = ""


class FarmUpdate(BaseModel):
    name: str | None = None
    area_acres: float | None = Field(default=None, gt=0)
    village: str | None = None
    district: str | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    location_ref: str | None = None
    irrigation: str | None = None
    soil_type: str | None = None


class CropCreate(BaseModel):
    farmer_id: str
    farm_id: str
    variety_id: str
    area_acres: float = Field(gt=0, le=10000)
    planting_date: date
    planting_method: Literal["sowing", "transplanting"] = "sowing"
    farmer_notes: str = ""

    @field_validator("planting_date")
    @classmethod
    def not_far_future(cls, value: date) -> date:
        if value > date.today():
            raise ValueError("planting date cannot be in the future")
        if value < date.today().replace(year=date.today().year - 5):
            raise ValueError("planting date is too far in the past")
        return value


class CropUpdate(BaseModel):
    planting_date: date | None = None
    observed_stage_name: str | None = None
    observed_stage_date: date | None = None
    status: Literal["active", "harvested", "abandoned"] | None = None
    area_acres: float | None = Field(default=None, gt=0)
    farmer_notes: str | None = None


class InterpretRequest(BaseModel):
    text: str = Field(min_length=2, max_length=2000)
    language: Language = "en"


class StructureInput(BaseModel):
    indicator_code: str = "unknown_sign"
    organism: str = ""
    behaviour: str = ""
    category: str = "weather"
    hypothesis: str = ""
    prediction_statement: str = ""
    prediction_window_hours: int = Field(default=48, ge=1, le=720)
    ai_provider: str = "rules"
    ai_confidence: float = Field(default=0.0, ge=0, le=1)
    edited_by_farmer: bool = False


class AdvisoryRequest(BaseModel):
    """Optional override for the language of the generated solution."""

    language: Language | None = None


class OccurrenceUpdate(BaseModel):
    """The farmer's own report of whether the predicted event happened.

    `None` clears the report.
    """

    occurred: bool | None = None


class ObservationCreate(BaseModel):
    farmer_id: str
    farm_id: str | None = None
    crop_id: str | None = None
    input_mode: Literal["voice", "text"] = "text"
    original_text: str = Field(min_length=2, max_length=4000)
    original_text_en: str = Field(default="", max_length=4000)
    transcript: str = ""
    language: Language = "en"
    observed_at: datetime | None = None
    consent: bool = True
    audio_ref: str | None = None
    structure: StructureInput
    farmer_confirmed: bool = False
    matched_keywords: list[str] = Field(default_factory=list)


class FeedbackCreate(BaseModel):
    useful: bool | None = None
    field_report: str = Field(default="", max_length=2000)
    verified_outcome: Literal["", "event_occurred", "no_event", "unsure"] = ""
    observation_id: str | None = None


class PestRecordCreate(BaseModel):
    farmer_id: str | None = None
    farm_id: str | None = None
    crop_key: str = ""
    pest_name: str = Field(min_length=2, max_length=120)
    severity: Literal["low", "moderate", "high"] = "moderate"
    observed_on: date
    verified: bool = False
    source: str = "field_scouting"
    verification_note: str = ""


class DemoLoadRequest(BaseModel):
    farmer_id: str
    force: bool = False
