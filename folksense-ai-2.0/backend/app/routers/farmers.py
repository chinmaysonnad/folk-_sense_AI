"""Farmer, farm and reference-metadata endpoints."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..constants import (
    CROP_STATUS_ACTIVE,
    DISTRICTS,
    SEASON_LABELS,
    ZONES,
    season_for,
    zone_for_district,
)
from ..data.indicators import indicator_choices
from ..database import get_db
from ..models import Account, Farm, Farmer, FarmerCrop
from ..schemas import FarmCreate, FarmUpdate, FarmerCreate, FarmerUpdate
from ..serializers import farm_dict, farmer_dict
from ..services import auth

router = APIRouter(tags=["farmers"])

LANGUAGES = [
    {"code": "en", "label": "English"},
    {"code": "kn", "label": "Kannada"},
    {"code": "hi", "label": "Hindi"},
]

IRRIGATION_OPTIONS = ["rainfed", "borewell", "canal", "drip", "sprinkler", "tank"]


def _generate_code(db: Session) -> str:
    year = date.today().year
    count = len(db.scalars(select(Farmer.id)).all()) + 1
    for _ in range(200):
        code = f"FS-{year}-{count:04d}"
        exists = db.scalar(select(Farmer.id).where(Farmer.farmer_code == code))
        if not exists:
            return code
        count += 1
    raise HTTPException(status_code=500, detail="Could not allocate a farmer code")


def get_farmer_or_404(db: Session, farmer_id: str) -> Farmer:
    farmer = db.get(Farmer, farmer_id)
    if farmer is None:
        raise HTTPException(status_code=404, detail="Farmer not found")
    return farmer


@router.get("/api/meta")
def get_meta() -> dict:
    today = date.today()
    return {
        "app": "FolkSense AI 2.0",
        "districts": DISTRICTS,
        "zones": ZONES,
        "languages": LANGUAGES,
        "irrigation_options": IRRIGATION_OPTIONS,
        "today": today.isoformat(),
        "current_season": season_for(today),
        "season_labels": SEASON_LABELS,
        "indicators": indicator_choices(),
        "statuses": [CROP_STATUS_ACTIVE, "harvested", "abandoned"],
    }


@router.post("/api/farmers", status_code=201)
def create_farmer(
    payload: FarmerCreate,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    region = zone_for_district(payload.district)
    farmer = Farmer(
        account_id=account.id,
        farmer_code=_generate_code(db),
        name=payload.name.strip(),
        language=payload.language,
        village=payload.village.strip(),
        district=payload.district.strip(),
        region=region,
        latitude=payload.latitude,
        longitude=payload.longitude,
        phone=payload.phone.strip(),
        audio_consent=payload.audio_consent,
    )
    db.add(farmer)
    db.commit()
    db.refresh(farmer)
    return {"farmer": farmer_dict(farmer)}


@router.get("/api/farmers")
def list_farmers(
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    farmers = db.scalars(
        select(Farmer).where(Farmer.account_id == account.id).order_by(Farmer.created_at)
    ).all()
    return {"farmers": [farmer_dict(f) for f in farmers]}


@router.get("/api/farmers/{farmer_id}")
def get_farmer(
    farmer_id: str,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    farmer = auth.owned_farmer(db, account, farmer_id)
    crops = db.scalars(
        select(FarmerCrop)
        .options(selectinload(FarmerCrop.variety))
        .where(FarmerCrop.farmer_id == farmer.id)
    ).all()
    farms = db.scalars(select(Farm).where(Farm.farmer_id == farmer.id)).all()
    return {
        "farmer": farmer_dict(farmer),
        "farms": [farm_dict(f) for f in farms],
        "crop_count": len(crops),
        "active_crop_count": len([c for c in crops if c.status == CROP_STATUS_ACTIVE]),
    }


@router.patch("/api/farmers/{farmer_id}")
def update_farmer(
    farmer_id: str,
    payload: FarmerUpdate,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    farmer = auth.owned_farmer(db, account, farmer_id)
    data = payload.model_dump(exclude_unset=True)
    if "district" in data:
        farmer.region = zone_for_district(data["district"])
    for key, value in data.items():
        setattr(farmer, key, value.strip() if isinstance(value, str) else value)
    db.commit()
    db.refresh(farmer)
    return {"farmer": farmer_dict(farmer)}


@router.post("/api/farms", status_code=201)
def create_farm(
    payload: FarmCreate,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    farmer = auth.owned_farmer(db, account, payload.farmer_id)
    district = payload.district or farmer.district
    region = zone_for_district(district)
    farm = Farm(
        farmer_id=farmer.id,
        name=payload.name.strip(),
        area_acres=payload.area_acres,
        village=payload.village or farmer.village,
        district=district,
        region=region,
        latitude=payload.latitude if payload.latitude is not None else farmer.latitude,
        longitude=payload.longitude if payload.longitude is not None else farmer.longitude,
        location_ref=payload.location_ref,
        irrigation=payload.irrigation,
        soil_type=payload.soil_type,
    )
    db.add(farm)
    db.commit()
    db.refresh(farm)
    return {"farm": farm_dict(farm)}


@router.get("/api/farmers/{farmer_id}/farms")
def list_farms(
    farmer_id: str,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    auth.owned_farmer(db, account, farmer_id)
    farms = db.scalars(
        select(Farm).where(Farm.farmer_id == farmer_id).order_by(Farm.created_at)
    ).all()
    return {"farms": [farm_dict(f) for f in farms]}


@router.patch("/api/farms/{farm_id}")
def update_farm(
    farm_id: str,
    payload: FarmUpdate,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    farm = db.get(Farm, farm_id)
    if farm is None or farm.farmer.account_id != account.id:
        raise HTTPException(status_code=404, detail="Farm not found")
    data = payload.model_dump(exclude_unset=True)
    if "district" in data and data["district"]:
        farm.region = zone_for_district(data["district"])
    for key, value in data.items():
        setattr(farm, key, value.strip() if isinstance(value, str) else value)
    db.commit()
    db.refresh(farm)
    return {"farm": farm_dict(farm)}


@router.delete("/api/farms/{farm_id}", status_code=200)
def delete_farm(
    farm_id: str,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    farm = db.get(Farm, farm_id)
    if farm is None or farm.farmer.account_id != account.id:
        raise HTTPException(status_code=404, detail="Farm not found")
    in_use = db.scalar(
        select(FarmerCrop.id).where(
            FarmerCrop.farm_id == farm_id, FarmerCrop.status == CROP_STATUS_ACTIVE
        )
    )
    if in_use:
        raise HTTPException(
            status_code=409,
            detail="This field has active crops. Mark those crops harvested or abandoned first.",
        )
    db.delete(farm)
    db.commit()
    return {"deleted": farm_id}


@router.get("/api/farmers/{farmer_id}/summary")
def farmer_summary(
    farmer_id: str,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    farmer = auth.owned_farmer(db, account, farmer_id)
    farms = db.scalars(select(Farm).where(Farm.farmer_id == farmer.id)).all()
    return {
        "farmer": farmer_dict(farmer),
        "farm_count": len(farms),
        "total_area_acres": round(sum(f.area_acres for f in farms), 2),
    }
