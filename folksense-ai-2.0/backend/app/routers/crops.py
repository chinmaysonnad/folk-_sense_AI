"""Crop catalogue and crop registration / timeline endpoints."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..constants import CROP_STATUS_ACTIVE, zone_for_district
from ..data.indicators import indicator_choices
from ..database import get_db
from ..models import Account, CropVariety, Farm, FarmerCrop
from ..schemas import CropCreate, CropUpdate
from ..serializers import crop_dict, stage_dict, variety_dict
from ..services import auth, crop_lifecycle

router = APIRouter(tags=["crops"])


@router.get("/api/catalogue")
def get_catalogue(
    crop_key: str | None = None, db: Session = Depends(get_db)
) -> dict:
    stmt = select(CropVariety).options(selectinload(CropVariety.stages)).order_by(
        CropVariety.display_order, CropVariety.crop_name
    )
    if crop_key:
        stmt = stmt.where(CropVariety.crop_key == crop_key)
    varieties = db.scalars(stmt).all()

    crops: dict[str, dict] = {}
    for variety in varieties:
        entry = crops.setdefault(
            variety.crop_key,
            {
                "crop_key": variety.crop_key,
                "crop_name": variety.crop_name,
                "local_names": variety.local_names or {},
                "season_notes": variety.season_notes,
                "varieties": [],
            },
        )
        entry["varieties"].append(variety_dict(variety))
    return {
        "crops": list(crops.values()),
        "indicators": indicator_choices(),
        "total_varieties": len(varieties),
    }


@router.get("/api/catalogue/varieties/{variety_id}")
def get_variety(variety_id: str, db: Session = Depends(get_db)) -> dict:
    variety = db.scalar(
        select(CropVariety)
        .options(selectinload(CropVariety.stages))
        .where(CropVariety.id == variety_id)
    )
    if variety is None:
        raise HTTPException(status_code=404, detail="Crop variety not found")
    data = variety_dict(variety, include_stages=True)
    data["stage_options"] = crop_lifecycle.stage_options(variety)
    data["typical_duration_days"] = variety.typical_duration_days
    return {"variety": data}


@router.post("/api/crops", status_code=201)
def register_crop(
    payload: CropCreate,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    farmer = auth.owned_farmer(db, account, payload.farmer_id)
    farm = db.get(Farm, payload.farm_id)
    if farm is None or farm.farmer_id != farmer.id:
        raise HTTPException(status_code=400, detail="Field does not belong to this farmer")
    variety = db.scalar(
        select(CropVariety)
        .options(selectinload(CropVariety.stages))
        .where(CropVariety.id == payload.variety_id)
    )
    if variety is None:
        raise HTTPException(
            status_code=400, detail="Crop variety is not in the curated catalogue"
        )
    if not variety.stages:
        raise HTTPException(
            status_code=500, detail="Catalogue entry is missing a stage schedule"
        )

    crop = FarmerCrop(
        farmer_id=farmer.id,
        farm_id=farm.id,
        variety_id=variety.id,
        area_acres=payload.area_acres,
        planting_date=payload.planting_date,
        planting_method=payload.planting_method,
        status=CROP_STATUS_ACTIVE,
        farmer_notes=payload.farmer_notes,
    )
    db.add(crop)
    db.commit()
    db.refresh(crop)
    crop = db.scalar(
        select(FarmerCrop)
        .options(
            selectinload(FarmerCrop.variety).selectinload(CropVariety.stages),
            selectinload(FarmerCrop.farm),
        )
        .where(FarmerCrop.id == crop.id)
    )
    timeline = crop_lifecycle.build_timeline(crop, variety)

    suitability_warning = None
    region = farm.region or zone_for_district(farm.district) or farmer.region
    if variety.regions and region not in variety.regions:
        suitability_warning = (
            f"{variety.variety} is catalogued for {', '.join(variety.regions)}, "
            f"not {region}. The schedule is still shown, but treat it as indicative."
        )
    data = crop_dict(crop, timeline)
    data["suitability_warning"] = suitability_warning
    return {"crop": data, "timeline": timeline}


@router.get("/api/crops")
def list_crops(
    farmer_id: str = Query(...),
    status: str | None = None,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    auth.owned_farmer(db, account, farmer_id)
    stmt = (
        select(FarmerCrop)
        .options(
            selectinload(FarmerCrop.variety).selectinload(CropVariety.stages),
            selectinload(FarmerCrop.farm),
        )
        .where(FarmerCrop.farmer_id == farmer_id)
        .order_by(FarmerCrop.planting_date.desc())
    )
    if status:
        stmt = stmt.where(FarmerCrop.status == status)
    crops = db.scalars(stmt).all()
    out = []
    for crop in crops:
        timeline = crop_lifecycle.build_timeline(crop, crop.variety)
        out.append(crop_dict(crop, timeline))
    return {"crops": out, "count": len(out)}


def _load_crop(db: Session, crop_id: str, account: Account) -> FarmerCrop:
    crop = db.scalar(
        select(FarmerCrop)
        .options(
            selectinload(FarmerCrop.variety).selectinload(CropVariety.stages),
            selectinload(FarmerCrop.farm),
        )
        .where(FarmerCrop.id == crop_id)
    )
    if crop is None or crop.farmer.account_id != account.id:
        raise HTTPException(status_code=404, detail="Crop not found")
    return crop


@router.get("/api/crops/{crop_id}")
def get_crop(
    crop_id: str,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    crop = _load_crop(db, crop_id, account)
    timeline = crop_lifecycle.build_timeline(crop, crop.variety)
    return {
        "crop": crop_dict(crop, timeline),
        "stages": [stage_dict(s) for s in sorted(crop.variety.stages, key=lambda s: s.seq)],
    }


@router.get("/api/crops/{crop_id}/timeline")
def get_crop_timeline(
    crop_id: str,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    crop = _load_crop(db, crop_id, account)
    return {"timeline": crop_lifecycle.build_timeline(crop, crop.variety)}


@router.patch("/api/crops/{crop_id}")
def update_crop(
    crop_id: str,
    payload: CropUpdate,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    crop = _load_crop(db, crop_id, account)
    data = payload.model_dump(exclude_unset=True)

    if "planting_date" in data and data["planting_date"] > date.today():
        raise HTTPException(status_code=400, detail="Planting date cannot be in the future")

    if "observed_stage_name" in data:
        name = (data.get("observed_stage_name") or "").strip()
        if name:
            stage = crop_lifecycle.stage_by_name(crop.variety, name)
            if stage is None:
                raise HTTPException(
                    status_code=400,
                    detail="Unknown growth stage for this crop variety",
                )
            crop.observed_stage_name = stage.name
            crop.observed_stage_date = data.get("observed_stage_date") or date.today()
        else:
            crop.observed_stage_name = ""
            crop.observed_stage_date = None
        data.pop("observed_stage_name", None)
        data.pop("observed_stage_date", None)
    elif "observed_stage_date" in data and data["observed_stage_date"] is not None:
        if not crop.observed_stage_name:
            raise HTTPException(
                status_code=400,
                detail="Choose an observed stage together with its date",
            )
        crop.observed_stage_date = data["observed_stage_date"]
        data.pop("observed_stage_date", None)

    for key, value in data.items():
        setattr(crop, key, value)
    db.commit()
    db.refresh(crop)
    crop = _load_crop(db, crop.id, account)
    timeline = crop_lifecycle.build_timeline(crop, crop.variety)
    return {"crop": crop_dict(crop, timeline), "timeline": timeline}


@router.delete("/api/crops/{crop_id}", status_code=200)
def archive_crop(
    crop_id: str,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    crop = _load_crop(db, crop_id, account)
    crop.status = "abandoned"
    db.commit()
    return {"status": "abandoned", "crop_id": crop.id}
