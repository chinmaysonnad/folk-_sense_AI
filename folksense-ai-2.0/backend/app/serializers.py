"""Response serialisers (consistent shapes for the React client)."""

from __future__ import annotations

from datetime import datetime

from .constants import CONFIDENCE_TEXT, PROVENANCE_LABELS, SEASON_LABELS
from .data.indicators import INDICATOR_BY_CODE, METRIC_LABELS, METRIC_UNITS
from .models import (
    AlertFeedback,
    CropStage,
    CropVariety,
    Farm,
    FarmAlert,
    Farmer,
    FarmerCrop,
    FolkObservation,
    ObservationStructure,
    Outcome,
    ReliabilitySummary,
)


def iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.isoformat()


def farmer_dict(farmer: Farmer) -> dict:
    return {
        "id": farmer.id,
        "farmer_code": farmer.farmer_code,
        "name": farmer.name,
        "language": farmer.language,
        "village": farmer.village,
        "district": farmer.district,
        "region": farmer.region,
        "state": farmer.state,
        "latitude": farmer.latitude,
        "longitude": farmer.longitude,
        "phone": farmer.phone,
        "audio_consent": farmer.audio_consent,
        "created_at": iso(farmer.created_at),
    }


def farm_dict(farm: Farm) -> dict:
    return {
        "id": farm.id,
        "farmer_id": farm.farmer_id,
        "name": farm.name,
        "area_acres": farm.area_acres,
        "village": farm.village,
        "district": farm.district,
        "region": farm.region,
        "latitude": farm.latitude,
        "longitude": farm.longitude,
        "location_ref": farm.location_ref,
        "irrigation": farm.irrigation,
        "soil_type": farm.soil_type,
    }


def stage_dict(stage: CropStage) -> dict:
    return {
        "seq": stage.seq,
        "name": stage.name,
        "local_names": stage.local_names or {},
        "start_day": stage.start_day,
        "end_day": stage.end_day,
        "is_sensitive": stage.is_sensitive,
        "sensitivity_note": stage.sensitivity_note,
        "activities": stage.activities or [],
    }


def variety_dict(variety: CropVariety, *, include_stages: bool = False) -> dict:
    data = {
        "id": variety.id,
        "crop_key": variety.crop_key,
        "crop_name": variety.crop_name,
        "local_names": variety.local_names or {},
        "variety": variety.variety,
        "duration_min_days": variety.duration_min_days,
        "duration_max_days": variety.duration_max_days,
        "regions": variety.regions or [],
        "season_notes": variety.season_notes,
        "source": variety.source,
        "is_perennial": variety.is_perennial,
        "label": f"{variety.crop_name} - {variety.variety}",
    }
    if include_stages:
        data["stages"] = [
            stage_dict(s) for s in sorted(variety.stages, key=lambda s: s.seq)
        ]
    return data


def crop_dict(crop: FarmerCrop, timeline: dict) -> dict:
    return {
        "id": crop.id,
        "farmer_id": crop.farmer_id,
        "farm_id": crop.farm_id,
        "variety_id": crop.variety_id,
        "area_acres": crop.area_acres,
        "planting_date": crop.planting_date.isoformat(),
        "planting_method": crop.planting_method,
        "status": crop.status,
        "farmer_notes": crop.farmer_notes,
        "variety": variety_dict(crop.variety),
        "timeline": timeline,
        "created_at": iso(crop.created_at),
    }


def structure_dict(structure: ObservationStructure | None) -> dict | None:
    if structure is None:
        return None
    return {
        "indicator_code": structure.indicator_code,
        "indicator_name": structure.indicator_name,
        "organism": structure.organism,
        "behaviour": structure.behaviour,
        "category": structure.category,
        "hypothesis": structure.hypothesis,
        "prediction_statement": structure.prediction_statement,
        "prediction_window_hours": structure.prediction_window_hours,
        "expected_metric": structure.expected_metric,
        "expected_metric_label": METRIC_LABELS.get(
            structure.expected_metric, structure.expected_metric
        ),
        "expected_operator": structure.expected_operator,
        "expected_threshold": structure.expected_threshold,
        "expected_unit": METRIC_UNITS.get(structure.expected_metric, ""),
        "requires_pest_verification": structure.requires_pest_verification,
        "ai_provider": structure.ai_provider,
        "ai_confidence": structure.ai_confidence,
        "edited_by_farmer": structure.edited_by_farmer,
        "confirmed_at": iso(structure.confirmed_at),
        "extracted_json": structure.extracted_json or {},
    }


def outcome_dict(outcome: Outcome | None) -> dict | None:
    if outcome is None:
        return None
    return {
        "metric": outcome.metric,
        "metric_label": METRIC_LABELS.get(outcome.metric, outcome.metric),
        "operator": outcome.operator,
        "threshold": outcome.threshold,
        "measured_value": outcome.measured_value,
        "event_occurred": outcome.event_occurred,
        "verification_status": outcome.verification_status,
        "data_source": outcome.data_source,
        "source_detail": outcome.source_detail,
        "missing_reason": outcome.missing_reason,
        "window_start": iso(outcome.window_start),
        "window_end": iso(outcome.window_end),
        "days_expected": outcome.days_expected,
        "days_observed": outcome.days_observed,
        "evaluated_at": iso(outcome.evaluated_at),
        "region": outcome.region,
        "season": outcome.season,
    }


def observation_dict(obs: FolkObservation, *, include_original: bool = True) -> dict:
    structure = obs.structure
    data = {
        "id": obs.id,
        "farmer_id": obs.farmer_id,
        "farm_id": obs.farm_id,
        "crop_id": obs.crop_id,
        "input_mode": obs.input_mode,
        "transcript": obs.transcript,
        "original_text_en": obs.original_text_en or "",
        "language": obs.language,
        "audio_retained": obs.audio_retained,
        "observed_at": iso(obs.observed_at),
        "region": obs.region,
        "district": obs.district,
        "source_kind": obs.source_kind,
        "dataset_tag": obs.dataset_tag,
        "evaluation_status": obs.evaluation_status,
        "evaluation_due_at": iso(obs.evaluation_due_at),
        "reported_occurred": obs.reported_occurred,
        "reported_at": iso(obs.reported_at),
        "created_at": iso(obs.created_at),
        "structure": structure_dict(structure),
        "outcome": outcome_dict(obs.outcome),
        "indicator_code": structure.indicator_code if structure else None,
        "indicator_name": structure.indicator_name if structure else None,
    }
    if include_original:
        data["original_text"] = obs.original_text
    return data


def reliability_dict(summary: ReliabilitySummary) -> dict:
    indicator = INDICATOR_BY_CODE.get(summary.indicator_code)
    sample = summary.sample_size
    return {
        "indicator_code": summary.indicator_code,
        "indicator_name": indicator["name"] if indicator else summary.indicator_code,
        "local_names": indicator["local_names"] if indicator else {},
        "category": indicator["category"] if indicator else "unknown",
        "claim": indicator["prediction_statement"] if indicator else "",
        "region": summary.region,
        "season": summary.season,
        "season_label": SEASON_LABELS.get(summary.season, summary.season),
        "dataset": summary.dataset,
        "sample_size": sample,
        "correct_predictions": summary.correct_predictions,
        "false_alarms": summary.false_alarms,
        "unverifiable_count": summary.unverifiable_count,
        "awaiting_pest_count": summary.awaiting_pest_count,
        "hit_rate": summary.hit_rate,
        "baseline_rate": summary.baseline_rate,
        "baseline_sample": summary.baseline_sample,
        "baseline_window": summary.baseline_window,
        "skill_score": summary.skill_score,
        "confidence_label": summary.confidence_label,
        "confidence_text": CONFIDENCE_TEXT.get(summary.confidence_label, ""),
        "computed_at": iso(summary.computed_at),
        "enough_evidence": summary.confidence_label != "insufficient_evidence",
    }


def feedback_dict(fb: AlertFeedback) -> dict:
    return {
        "id": fb.id,
        "useful": fb.useful,
        "field_report": fb.field_report,
        "verified_outcome": fb.verified_outcome,
        "created_at": iso(fb.created_at),
    }


def alert_dict(alert: FarmAlert, *, include_feedback: bool = True) -> dict:
    data = {
        "id": alert.id,
        "farmer_id": alert.farmer_id,
        "crop_id": alert.crop_id,
        "farm_id": alert.farm_id,
        "alert_type": alert.alert_type,
        "severity": alert.severity,
        "title": alert.title,
        "reason": alert.reason,
        "primary_source": alert.primary_source,
        "primary_source_label": PROVENANCE_LABELS.get(
            alert.primary_source, alert.primary_source.replace("_", " ").title()
        ),
        "secondary_sources": alert.secondary_sources or [],
        "window_start": iso(alert.window_start),
        "window_end": iso(alert.window_end),
        "uncertainty_label": alert.uncertainty_label,
        "evidence": alert.evidence or {},
        "created_at": iso(alert.created_at),
        "updated_at": iso(alert.updated_at),
        "viewed_at": iso(alert.viewed_at),
        "viewed": alert.viewed_at is not None,
    }
    if include_feedback:
        data["feedback"] = [feedback_dict(f) for f in alert.feedback]
    return data
