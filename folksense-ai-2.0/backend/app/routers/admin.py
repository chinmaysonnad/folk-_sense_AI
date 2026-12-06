"""Review queue for the chatbot's web lookups (Tier 2).

Needs a signed-in session (global middleware) AND the X-Admin-Token header
matching ADMIN_TOKEN in backend/.env. With ADMIN_TOKEN empty the endpoints are
switched off. Approving a lookup only marks it; promoting it into the folk
collection is a manual step (add it to a farmer_legends_*.json file).
"""

from __future__ import annotations

import hmac

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import WebLookup

router = APIRouter(prefix="/api/admin", tags=["admin"])


def require_admin(x_admin_token: str = Header(default="")) -> None:
    if not settings.admin_token:
        raise HTTPException(status_code=403, detail="Admin endpoints are off (set ADMIN_TOKEN in backend/.env).")
    if not hmac.compare_digest(x_admin_token.encode(), settings.admin_token.encode()):
        raise HTTPException(status_code=403, detail="Wrong admin token.")


def _row(r: WebLookup) -> dict:
    return {
        "id": r.id,
        "query": r.query,
        "language": r.language,
        "label": r.label,
        "summary": r.summary,
        "science": r.science,
        "sources": r.sources or [],
        "provider": r.provider,
        "status": r.status,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


@router.get("/web-lookups", dependencies=[Depends(require_admin)])
def list_web_lookups(status: str = "unreviewed", limit: int = 100, db: Session = Depends(get_db)):
    rows = db.scalars(
        select(WebLookup)
        .where(WebLookup.status == status)
        .order_by(WebLookup.created_at.desc())
        .limit(max(1, min(limit, 500)))
    ).all()
    return {"status": status, "count": len(rows), "lookups": [_row(r) for r in rows]}


class ReviewUpdate(BaseModel):
    status: str = Field(pattern="^(unreviewed|approved|rejected)$")


@router.patch("/web-lookups/{lookup_id}", dependencies=[Depends(require_admin)])
def review_web_lookup(lookup_id: str, body: ReviewUpdate, db: Session = Depends(get_db)):
    row = db.get(WebLookup, lookup_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Lookup not found")
    row.status = body.status
    db.commit()
    return _row(row)
