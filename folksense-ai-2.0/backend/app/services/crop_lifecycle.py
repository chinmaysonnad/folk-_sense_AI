"""Crop Lifecycle Engine.

Calculates, from curated catalogue data only:
  * estimated maturity date and a harvest *window* (never a single guarantee),
  * the current estimated growth stage,
  * upcoming monitoring activities and sensitive periods,
and honours farmer-provided stage corrections by shifting the schedule.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from ..models import CropStage, CropVariety, FarmerCrop

ESTIMATE_DISCLAIMER = (
    "Growth stages and harvest dates are estimates from curated crop-variety "
    "duration data, not guarantees. Correct the sowing date or update the "
    "observed stage if the field differs."
)


@dataclass
class StageView:
    seq: int
    name: str
    local_names: dict
    start_day: int
    end_day: int
    start_date: date
    end_date: date
    is_sensitive: bool
    sensitivity_note: str
    activities: list[str] = field(default_factory=list)
    state: str = "upcoming"  # completed | current | upcoming

    def as_dict(self) -> dict:
        return {
            "seq": self.seq,
            "name": self.name,
            "local_names": self.local_names or {},
            "start_day": self.start_day,
            "end_day": self.end_day,
            "start_date": self.start_date.isoformat(),
            "end_date": self.end_date.isoformat(),
            "is_sensitive": self.is_sensitive,
            "sensitivity_note": self.sensitivity_note,
            "activities": self.activities or [],
            "state": self.state,
        }


def _match_stage(stages: list[CropStage], name: str) -> CropStage | None:
    target = (name or "").strip().lower()
    if not target:
        return None
    for stage in stages:
        if stage.name.strip().lower() == target:
            return stage
    for stage in stages:
        if target and (target in stage.name.lower() or stage.name.lower() in target):
            return stage
    return None


def build_timeline(
    crop: FarmerCrop,
    variety: CropVariety,
    today: date | None = None,
) -> dict:
    today = today or date.today()
    stages = sorted(variety.stages, key=lambda s: s.seq)
    if not stages:
        raise ValueError(f"Crop variety {variety.variety} has no stage schedule")

    shift_days = 0
    anchor = "planting_date"
    override_stage: CropStage | None = None
    if crop.observed_stage_name and crop.observed_stage_date:
        override_stage = _match_stage(stages, crop.observed_stage_name)
        if override_stage is not None:
            expected_start = crop.planting_date + timedelta(days=override_stage.start_day)
            shift_days = (crop.observed_stage_date - expected_start).days
            anchor = "observed_stage"

    base = crop.planting_date + timedelta(days=shift_days)
    elapsed = (today - base).days
    total_mid = variety.typical_duration_days

    views: list[StageView] = []
    current_index = 0
    for stage in stages:
        if elapsed >= stage.start_day:
            current_index = stage.seq
    for stage in stages:
        start_date = base + timedelta(days=stage.start_day)
        end_date = base + timedelta(days=stage.end_day)
        if stage.seq < current_index:
            state = "completed"
        elif stage.seq == current_index:
            state = "current"
        else:
            state = "upcoming"
        views.append(
            StageView(
                seq=stage.seq,
                name=stage.name,
                local_names=stage.local_names or {},
                start_day=stage.start_day,
                end_day=stage.end_day,
                start_date=start_date,
                end_date=end_date,
                is_sensitive=stage.is_sensitive,
                sensitivity_note=stage.sensitivity_note,
                activities=list(stage.activities or []),
                state=state,
            )
        )

    current = views[current_index] if views else None
    harvest_start = base + timedelta(days=variety.duration_min_days)
    harvest_end = base + timedelta(days=variety.duration_max_days)
    maturity_mid = base + timedelta(days=total_mid)

    stage_length = max(1, (current.end_day - current.start_day)) if current else 1
    stage_progress = 0.0
    if current:
        stage_progress = max(0.0, min(1.0, (elapsed - current.start_day) / stage_length))

    progress = 0.0
    if total_mid > 0:
        progress = max(0.0, min(1.0, elapsed / total_mid))

    past_harvest = elapsed > variety.duration_max_days
    nearing_harvest = elapsed >= variety.duration_max_days - 21 and not past_harvest
    in_harvest_window = harvest_start <= today <= harvest_end

    # Monitoring tasks: current stage work plus work starting in the next 21 days.
    tasks: list[dict] = []
    horizon = today + timedelta(days=21)
    for view in views:
        if view.state == "completed":
            continue
        due_from = max(today, view.start_date)
        if view.start_date > horizon:
            continue
        for act in view.activities:
            tasks.append(
                {
                    "stage": view.name,
                    "activity": act,
                    "due_date": due_from.isoformat(),
                    "window_end": view.end_date.isoformat(),
                    "is_current_stage": view.state == "current",
                    "overdue": view.end_date < today,
                }
            )
    tasks.sort(key=lambda t: (not t["is_current_stage"], t["due_date"]))
    tasks = tasks[:8]

    sensitive = [
        {
            "stage": v.name,
            "note": v.sensitivity_note,
            "start_date": v.start_date.isoformat(),
            "end_date": v.end_date.isoformat(),
            "state": v.state,
        }
        for v in views
        if v.is_sensitive and v.end_date >= today
    ]

    return {
        "crop_id": crop.id,
        "crop_key": variety.crop_key,
        "crop_name": variety.crop_name,
        "local_names": variety.local_names or {},
        "variety": variety.variety,
        "farm_id": crop.farm_id,
        "farm_name": crop.farm.name if crop.farm else "",
        "area_acres": crop.area_acres,
        "planting_date": crop.planting_date.isoformat(),
        "planting_method": crop.planting_method,
        "status": crop.status,
        "days_since_sowing": (today - crop.planting_date).days,
        "stage_anchor": anchor,
        "stage_shift_days": shift_days,
        "farmer_stage_update": {
            "stage_name": crop.observed_stage_name or None,
            "stage_date": crop.observed_stage_date.isoformat()
            if crop.observed_stage_date
            else None,
        },
        "duration_min_days": variety.duration_min_days,
        "duration_max_days": variety.duration_max_days,
        "current_stage": current.as_dict() if current else None,
        "current_stage_index": current_index,
        "stage_progress": round(stage_progress, 3),
        "progress": round(progress, 3),
        "estimated_maturity_date": maturity_mid.isoformat(),
        "harvest_window": {
            "start": harvest_start.isoformat(),
            "end": harvest_end.isoformat(),
            "in_window": in_harvest_window,
        },
        "nearing_harvest": nearing_harvest,
        "past_harvest": past_harvest,
        "stages": [v.as_dict() for v in views],
        "sensitive_periods": sensitive,
        "upcoming_tasks": tasks,
        "catalogue_source": variety.source,
        "season_notes": variety.season_notes,
        "estimate_disclaimer": ESTIMATE_DISCLAIMER,
        "region_suitability": variety.regions or [],
    }


def stage_by_name(variety: CropVariety, name: str) -> CropStage | None:
    return _match_stage(sorted(variety.stages, key=lambda s: s.seq), name)


def stage_options(variety: CropVariety) -> list[dict]:
    return [
        {
            "seq": s.seq,
            "name": s.name,
            "start_day": s.start_day,
            "end_day": s.end_day,
            "is_sensitive": s.is_sensitive,
        }
        for s in sorted(variety.stages, key=lambda s: s.seq)
    ]
