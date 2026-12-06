"""Folk observation endpoints: interpretation, voice, confirmation and listing."""

from __future__ import annotations

from typing import Literal

import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy import func, select
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, selectinload

from ..constants import (
    EVAL_EVALUATED,
    EVAL_PENDING,
    INPUT_TEXT,
    INPUT_VOICE,
    SOURCE_KIND_DEMO,
    SOURCE_KIND_FARMER,
)
from ..data.indicators import INDICATOR_BY_CODE, indicator_choices
from ..database import get_db
from ..models import Account, Farm, FarmerCrop, FolkObservation, ObservationStructure
from ..schemas import (
    AdvisoryRequest,
    DemoLoadRequest,
    InterpretRequest,
    ObservationCreate,
    OccurrenceUpdate,
)
from ..serializers import observation_dict
from ..services import advisory, auth, folk_chat, interpretation, speech, validation
from ..seed import DEMO_TAG, load_demo_dataset
from ..services import sign_tracking
from ..services.sign_tracking import STATUS as SIGN_STATUS

logger = logging.getLogger("folksense.observations")
router = APIRouter(tags=["observations"])

MAX_AUDIO_BYTES = 20 * 1024 * 1024


def _utc(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _options_payload() -> dict:
    return {
        "indicators": indicator_choices(),
        "input_modes": [INPUT_TEXT, INPUT_VOICE],
        "languages": ["en", "kn", "hi", "mr"],
    }


@router.get("/api/observations/options")
def observation_options() -> dict:
    return _options_payload()


@router.post("/api/observations/interpret")
def interpret_text(payload: InterpretRequest) -> dict:
    draft = interpretation.interpret(payload.text, payload.language)
    return {
        "draft": draft,
        "original_text": payload.text,
        "original_text_en": interpretation.english_rendering(
            payload.text, payload.language, draft
        ),
        "language": payload.language,
        "requires_confirmation": True,
        **_options_payload(),
    }


class ChatTurn(BaseModel):
    role: str = Field("user", pattern="^(user|assistant)$")
    text: str = Field("", max_length=2000)


class PendingQuestion(BaseModel):
    """The clarifying question the bot asked last turn (and the sign it is about)."""

    question: str = Field("", max_length=400)
    sign_codes: list[str] = Field(default_factory=list, max_length=6)
    topic: str = Field("", max_length=200)
    pair: str = Field("", max_length=40)  # sign-pair question (owl, fox_jackal, snake, weaver)
    # the observation saved for the message this question belongs to; an
    # answer to the question updates it instead of saving a second one
    observation_id: str = Field("", max_length=36)


class ChatRequest(BaseModel):
    farmer_id: str
    # the chat language chosen in the Ask FolkSense picker (also the voice language)
    language: Literal["en", "hi", "kn", "mr"] = "en"
    messages: list[ChatTurn] = Field(default_factory=list, max_length=40)
    pending: PendingQuestion | None = None


@router.post("/api/observations/chat")
def folk_assistant_chat(
    payload: ChatRequest,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    """FolkSense chatbot turn: reply, prevention, actions and a monthly risk chart."""
    farmer = auth.owned_farmer(db, account, payload.farmer_id)
    try:
        result = folk_chat.chat(
            db, farmer, [m.model_dump() for m in payload.messages], payload.language,
            payload.pending.model_dump() if payload.pending else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except folk_chat.ChatUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    result["language"] = payload.language
    # every real search is saved automatically (text only); a failed save must
    # never break the answer
    result["observation_id"] = None
    last_user = next((m.text for m in reversed(payload.messages) if m.role == "user"), "")
    try:
        obs = sign_tracking.record_chat(
            db, farmer, result, last_user, payload.language,
            payload.pending.observation_id if payload.pending else None,
        )
        if obs is not None:
            result["observation_id"] = obs.id
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.warning("could not save the chat observation: %s", exc.__class__.__name__)
    return result


@router.post("/api/observations/voice")
async def transcribe_voice(
    farmer_id: str = Form(...),
    language: str = Form("en"),
    consent: str = Form("true"),
    transcript: str = Form(""),
    farm_id: str = Form(""),
    crop_id: str = Form(""),
    audio: UploadFile | None = File(None),
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    farmer = auth.owned_farmer(db, account, farmer_id)

    consent_bool = str(consent).lower() in ("1", "true", "yes", "on")
    text = speech.normalise_transcript(transcript)
    audio_ref: str | None = None
    audio_bytes: bytes | None = None
    filename = "audio.webm"

    if audio is not None:
        audio_bytes = await audio.read()
        filename = audio.filename or filename
        if not audio_bytes:
            raise HTTPException(status_code=400, detail="Audio recording was empty")
        if len(audio_bytes) > MAX_AUDIO_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Audio recording is too large (maximum 20 MB).",
            )

    if not text and audio_bytes:
        # Server-side speech-to-text only when a provider is configured.
        try:
            tmp_path, _ref = speech.save_audio("drafts", filename, audio_bytes)
            text = speech.transcribe_file(tmp_path, language)
            speech.discard_audio(str(tmp_path.relative_to(speech.settings.audio_dir)))
        except speech.SpeechNotConfigured:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Voice recorded, but server-side transcription is not configured. "
                    "Use the browser transcript or type what you observed on the next step."
                ),
            )
        except speech.SpeechFailed as exc:
            raise HTTPException(status_code=502, detail=f"Speech service failed: {exc}")

    if not text:
        raise HTTPException(
            status_code=400,
            detail="No transcript available. Record with browser transcription or type the statement.",
        )

    if audio_bytes and consent_bool:
        _path, audio_ref = speech.save_audio(farmer.id, filename, audio_bytes)
    elif audio_bytes and not consent_bool:
        audio_ref = None

    draft = interpretation.interpret(text, language)
    if audio_bytes and not consent_bool:
        draft["note"] = (draft.get("note") or "") + " Audio was not stored because consent is off."

    return {
        "transcript": text,
        "original_text_en": interpretation.english_rendering(text, language, draft),
        "audio_ref": audio_ref,
        "audio_retained": bool(audio_ref),
        "consent": consent_bool,
        "farm_id": farm_id or None,
        "crop_id": crop_id or None,
        "draft": draft,
        "requires_confirmation": True,
        **_options_payload(),
    }


@router.post("/api/observations", status_code=201)
def save_observation(
    payload: ObservationCreate,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    if not payload.farmer_confirmed:
        raise HTTPException(
            status_code=400,
            detail="The farmer must confirm the interpretation before it is saved.",
        )
    farmer = auth.owned_farmer(db, account, payload.farmer_id)

    farm = None
    if payload.farm_id:
        farm = db.get(Farm, payload.farm_id)
        if farm is None or farm.farmer_id != farmer.id:
            raise HTTPException(status_code=400, detail="Field does not belong to this farmer")

    crop = None
    if payload.crop_id:
        crop = db.get(FarmerCrop, payload.crop_id)
        if crop is None or crop.farmer_id != farmer.id:
            raise HTTPException(status_code=400, detail="Crop does not belong to this farmer")
        if farm is None:
            # Attach the crop's field, so the prediction is checked against the
            # field's weather instead of the district centroid.
            farm = crop.farm

    if payload.structure.indicator_code not in INDICATOR_BY_CODE:
        raise HTTPException(
            status_code=400,
            detail=(
                "Choose the closest catalogue indicator (or the closest match from the list) "
                "so the observation has a checkable prediction."
            ),
        )

    draft = {
        "indicator_code": payload.structure.indicator_code,
        "indicator_name": payload.structure.behaviour or "",
        "organism": payload.structure.organism,
        "behaviour": payload.structure.behaviour,
        "category": payload.structure.category,
        "hypothesis": payload.structure.hypothesis,
        "prediction_statement": payload.structure.prediction_statement,
        "prediction_window_hours": payload.structure.prediction_window_hours,
        "requires_pest_verification": False,
        "ai_confidence": payload.structure.ai_confidence,
        "ai_provider": payload.structure.ai_provider,
    }
    structured = interpretation.normalise_farmer_edits(draft, {
        "indicator_code": payload.structure.indicator_code,
        "organism": payload.structure.organism,
        "behaviour": payload.structure.behaviour,
        "category": payload.structure.category,
        "hypothesis": payload.structure.hypothesis,
        "prediction_statement": payload.structure.prediction_statement,
        "prediction_window_hours": payload.structure.prediction_window_hours,
    })

    observed_at = _utc(payload.observed_at)
    if observed_at > datetime.now(timezone.utc) + timedelta(minutes=10):
        raise HTTPException(status_code=400, detail="Observation time cannot be in the future")

    window_hours = int(structured["prediction_window_hours"])
    due_at = observed_at + timedelta(hours=window_hours)

    original_text_en = (payload.original_text_en or "").strip() or (
        interpretation.english_rendering(payload.original_text, payload.language, structured)
    )

    audio_ref = payload.audio_ref
    audio_retained = False
    if audio_ref:
        path = speech.resolve_audio(audio_ref)
        if path is None:
            audio_ref = None
        elif not (payload.consent and farmer.audio_consent):
            speech.discard_audio(audio_ref)
            audio_ref = None
        else:
            audio_retained = True

    obs = FolkObservation(
        farmer_id=farmer.id,
        farm_id=farm.id if farm else None,
        crop_id=crop.id if crop else None,
        input_mode=payload.input_mode,
        original_text=payload.original_text,
        original_text_en=original_text_en,
        transcript=payload.transcript or payload.original_text,
        language=payload.language,
        audio_ref=audio_ref,
        audio_retained=audio_retained,
        observed_at=observed_at,
        latitude=(farm.latitude if farm else None) or farmer.latitude,
        longitude=(farm.longitude if farm else None) or farmer.longitude,
        district=(farm.district if farm else farmer.district) or farmer.district,
        region=(farm.region if farm else farmer.region) or farmer.region,
        source_kind=SOURCE_KIND_FARMER,
        dataset_tag="",
        evaluation_status=EVAL_PENDING,
        evaluation_due_at=due_at,
    )
    db.add(obs)
    db.flush()
    db.add(
        ObservationStructure(
            observation_id=obs.id,
            indicator_code=structured["indicator_code"],
            indicator_name=structured.get("indicator_name") or "",
            organism=structured.get("organism") or "",
            behaviour=structured.get("behaviour") or "",
            category=structured.get("category") or "weather",
            hypothesis=structured.get("hypothesis") or "",
            prediction_statement=structured.get("prediction_statement") or "",
            prediction_window_hours=window_hours,
            expected_metric=structured["expected_metric"],
            expected_operator=structured["expected_operator"],
            expected_threshold=float(structured["expected_threshold"]),
            requires_pest_verification=bool(structured.get("requires_pest_verification")),
            ai_provider=payload.structure.ai_provider,
            ai_confidence=payload.structure.ai_confidence,
            edited_by_farmer=payload.structure.edited_by_farmer,
            extracted_json={"matched_keywords": payload.matched_keywords},
        )
    )
    db.commit()
    db.refresh(obs)

    message = (
        "Saved. Evaluation starts after the prediction window closes "
        f"({due_at.isoformat()})."
    )
    if due_at <= datetime.now(timezone.utc):
        try:
            validation.evaluate_observation(db, obs)
            message = "Saved and evaluated immediately because the prediction window had already passed."
        except Exception as exc:  # noqa: BLE001
            logger.warning("immediate evaluation failed: %s", exc)
            message = "Saved. Evaluation will be retried by the background worker."

    db.refresh(obs)
    return {
        "observation": observation_dict(obs),
        "message": message,
        "interpretation": structured,
        "requires_confirmation": False,
    }


@router.get("/api/observations")
def list_observations(
    farmer_id: str = Query(...),
    include_demo: bool = True,
    status: str | None = None,
    limit: int = Query(100, ge=1, le=500),
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    auth.owned_farmer(db, account, farmer_id)
    kinds = [SOURCE_KIND_FARMER]
    if include_demo:
        kinds.append(SOURCE_KIND_DEMO)
    stmt = (
        select(FolkObservation)
        .options(
            selectinload(FolkObservation.structure),
            selectinload(FolkObservation.outcome),
        )
        .where(
            FolkObservation.farmer_id == farmer_id,
            FolkObservation.source_kind.in_(kinds),
            # chatbot sign observations have their own endpoints (/api/sign-observations)
            FolkObservation.evaluation_status != SIGN_STATUS,
        )
        .order_by(FolkObservation.observed_at.desc())
        .limit(limit)
    )
    if status:
        stmt = stmt.where(FolkObservation.evaluation_status == status)
    rows = db.scalars(stmt).all()

    base_filters = [
        FolkObservation.farmer_id == farmer_id,
        FolkObservation.source_kind.in_(kinds),
        FolkObservation.evaluation_status != SIGN_STATUS,
    ]

    def count_where(*extra) -> int:
        return int(
            db.scalar(
                select(func.count())
                .select_from(FolkObservation)
                .where(*base_filters, *extra)
            )
            or 0
        )

    summary = {
        "total": count_where(),
        "pending": count_where(FolkObservation.evaluation_status == EVAL_PENDING),
        "evaluated": count_where(FolkObservation.evaluation_status == EVAL_EVALUATED),
        "farmer_records": count_where(
            FolkObservation.source_kind == SOURCE_KIND_FARMER
        ),
        "demo_records": count_where(FolkObservation.source_kind == SOURCE_KIND_DEMO),
        "shown": len(rows),
        "limit": limit,
    }
    return {
        "observations": [observation_dict(o) for o in rows],
        "summary": summary,
        "demo_dataset_tag": DEMO_TAG,
        "demo_banner": (
            "Records marked 'historical demo' were generated for this walkthrough and "
            "evaluated against real archived weather. They are not real farmer evidence."
        ),
    }


@router.get("/api/observations/{observation_id}")
def get_observation(
    observation_id: str,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    obs = db.scalar(
        select(FolkObservation)
        .options(
            selectinload(FolkObservation.structure),
            selectinload(FolkObservation.outcome),
        )
        .where(FolkObservation.id == observation_id)
    )
    if obs is None or not auth.farmer_owned(db, account, obs.farmer_id):
        raise HTTPException(status_code=404, detail="Observation not found")
    return {"observation": observation_dict(obs)}


@router.post("/api/observations/{observation_id}/advisory")
def observation_advisory(
    observation_id: str,
    payload: AdvisoryRequest | None = None,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    """Turn a confirmed observation into a detailed solution in its own language."""
    obs = db.scalar(
        select(FolkObservation)
        .options(
            selectinload(FolkObservation.structure),
            selectinload(FolkObservation.crop),
            selectinload(FolkObservation.farm),
        )
        .where(FolkObservation.id == observation_id)
    )
    if obs is None or not auth.farmer_owned(db, account, obs.farmer_id):
        raise HTTPException(status_code=404, detail="Observation not found")

    language = (payload.language if payload else None) or obs.language or "en"
    result = advisory.generate(db, obs, language)
    result["observation_id"] = obs.id
    result["original_text"] = obs.original_text
    return result


@router.patch("/api/observations/{observation_id}/occurrence")
def report_occurrence(
    observation_id: str,
    payload: OccurrenceUpdate,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    """The farmer's own report of whether the predicted event happened.

    Stored separately from the measured weather outcome, and changeable later.
    """
    obs = auth.owned_observation(db, account, observation_id)
    obs.reported_occurred = payload.occurred
    obs.reported_at = (
        datetime.now(timezone.utc) if payload.occurred is not None else None
    )
    db.commit()
    db.refresh(obs)
    return {"observation": observation_dict(obs)}


@router.post("/api/observations/{observation_id}/evaluate")
def evaluate_now(
    observation_id: str,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    obs = db.scalar(
        select(FolkObservation)
        .options(
            selectinload(FolkObservation.structure),
            selectinload(FolkObservation.outcome),
        )
        .where(FolkObservation.id == observation_id)
    )
    if obs is None or not auth.farmer_owned(db, account, obs.farmer_id):
        raise HTTPException(status_code=404, detail="Observation not found")
    if obs.structure is None:
        raise HTTPException(status_code=400, detail="Observation has no structured fields")
    validation.evaluate_observation(db, obs)
    db.refresh(obs)
    return {"observation": observation_dict(obs)}


@router.delete("/api/observations/{observation_id}", status_code=200)
def delete_observation(
    observation_id: str,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    """Delete one recorded observation (and its structure/outcome/audio)."""
    obs = auth.owned_observation(db, account, observation_id)
    audio_ref = obs.audio_ref
    db.delete(obs)
    db.commit()
    if audio_ref:
        try:
            speech.discard_audio(audio_ref)
        except Exception as exc:  # noqa: BLE001 - file cleanup must not fail the delete
            logger.warning("could not remove audio %s: %s", audio_ref, exc)
    return {"deleted": observation_id}


@router.post("/api/observations/demo-set")
def load_demo(
    payload: DemoLoadRequest,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    farmer = auth.owned_farmer(db, account, payload.farmer_id)
    result = load_demo_dataset(db, farmer, force=payload.force)
    return {
        "result": result,
        "banner": (
            "Demo historical records are labelled and evaluated against real archived "
            "weather. Never present them as real farmer evidence."
        ),
    }
