"""Folk-sign observations saved from the chatbot, farmer verdicts and the
Reliability table (farmer accuracy + weather-check accuracy per sign).

Privacy: only the fields listed in services/sign_tracking are stored (text
only, no audio). A farmer sees and deletes only their own observations; the
reliability table is aggregate and never shows who reported.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import settings
from ..constants import ZONES
from ..database import get_db
from ..models import Account
from ..services import auth, sign_tracking

router = APIRouter(tags=["sign observations"])

Lang = Literal["en", "hi", "kn", "mr"]

RELIABILITY_NOTE = (
    "Scores show how often farmers say a sign came true and how often our weather data agrees. "
    "They are not scientific proof."
)


class VerdictUpdate(BaseModel):
    verdict: Literal["yes", "no", "not_sure"]
    language: Lang = "en"


class CheckDateUpdate(BaseModel):
    check_date: date
    language: Lang = "en"


# Observations are saved automatically by the chat endpoint
# (routers/observations.py -> sign_tracking.record_chat); there is no manual save.


@router.get("/api/sign-observations")
def list_sign_observations(
    farmer_id: str = Query(...),
    language: Lang = "en",
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    auth.owned_farmer(db, account, farmer_id)
    rows = [sign_tracking.observation_dict(o, language) for o in sign_tracking.farmer_observations(db, farmer_id)]
    return {
        "observations": rows,
        "due": [r for r in rows if r["due"]],
        "needs_date": [r for r in rows if r["needs_check_date"]],
        "verdict_edit_days": settings.verdict_edit_days,
    }


def _own_sign_observation(db: Session, account: Account, observation_id: str):
    obs = auth.owned_observation(db, account, observation_id)
    if obs.evaluation_status != sign_tracking.STATUS or obs.sign_source == sign_tracking.SOURCE_DEMO:
        raise HTTPException(status_code=404, detail="Observation not found")
    return obs


@router.patch("/api/sign-observations/{observation_id}/verdict")
def give_verdict(
    observation_id: str,
    payload: VerdictUpdate,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    obs = _own_sign_observation(db, account, observation_id)
    try:
        sign_tracking.set_farmer_verdict(db, obs, payload.verdict)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"observation": sign_tracking.observation_dict(obs, payload.language)}


@router.patch("/api/sign-observations/{observation_id}/check-date")
def choose_check_date(
    observation_id: str,
    payload: CheckDateUpdate,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    obs = _own_sign_observation(db, account, observation_id)
    try:
        sign_tracking.set_check_date(db, obs, payload.check_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"observation": sign_tracking.observation_dict(obs, payload.language)}


@router.delete("/api/sign-observations/{observation_id}")
def delete_sign_observation(
    observation_id: str,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    obs = _own_sign_observation(db, account, observation_id)
    db.delete(obs)
    db.commit()
    return {"deleted": observation_id}


@router.get("/api/sign-reliability")
def sign_reliability(
    zone: str = "",
    scale: Literal["", "short_term", "seasonal"] = "",
    include_demo: bool = False,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    """Aggregate scores. Real data and demo data are separate blocks; demo is
    only returned when asked for and is always labelled."""
    zone = zone if zone in ZONES else ""
    real = sign_tracking.reliability_table(db, "real", zone, scale)
    demo = sign_tracking.reliability_table(db, "demo", zone, scale) if include_demo else None
    if demo is not None:
        demo["label"] = "Sample data for demonstration"
    return {
        "note": RELIABILITY_NOTE,
        "zones": ZONES,
        "zone": zone,
        "scale": scale,
        "thresholds": {
            "min_verdicts": settings.score_min_verdicts,
            "zone_min_verdicts": settings.zone_min_verdicts,
            "rainy_day_mm": settings.rainy_day_mm,
            "heavy_rain_day_mm": settings.heavy_rain_day_mm,
            "heavy_rain_total_mm": settings.heavy_rain_total_mm,
            "drought_dry_spell_days": settings.drought_dry_spell_days,
        },
        "real": real,
        "demo": demo,
    }
