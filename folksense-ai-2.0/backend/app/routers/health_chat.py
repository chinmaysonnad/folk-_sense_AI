"""Human-health assistant on the Remedies page (separate from the folk-sign chat).

Session state lives in process memory for 30 minutes, keyed by the signed-in
account and the client's session id. Message text and health details are not
stored in the database or logged.
"""

from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Account
from ..services import auth, health_chat

router = APIRouter(prefix="/api/remedies", tags=["remedies"])


class HealthChatRequest(BaseModel):
    session_id: str = Field(..., min_length=8, max_length=64)
    message: str = Field("", max_length=health_chat.MAX_CHARS)
    language: str = Field("en", max_length=8)
    # "Change" on the Medicines / Allergies / Help nearby chip: ask that question again and re-run the filters
    action: Optional[Literal["edit_medicines", "edit_allergies", "edit_aid"]] = None


class HealthResetRequest(BaseModel):
    session_id: str = Field(..., min_length=8, max_length=64)
    language: str = Field("en", max_length=8)


def _key(account: Account, session_id: str) -> str:
    return f"{account.id}:{session_id}"


@router.post("/health-chat")
def health_chat_turn(
    payload: HealthChatRequest,
    account: Account = Depends(auth.get_current_account),
    db: Session = Depends(get_db),
) -> dict:
    if not payload.action and not payload.message.strip():
        raise HTTPException(status_code=400, detail="Type a message first")
    result = health_chat.chat(db, _key(account, payload.session_id), payload.message, payload.language,
                              action=payload.action)
    return {"session_id": payload.session_id, **result}


@router.post("/health-chat/reset")
def health_chat_reset(payload: HealthResetRequest, account: Account = Depends(auth.get_current_account)) -> dict:
    """Start over: forget everything this session held."""
    health_chat.reset(_key(account, payload.session_id))
    return {"session_id": payload.session_id, **health_chat.opening(payload.language)}
