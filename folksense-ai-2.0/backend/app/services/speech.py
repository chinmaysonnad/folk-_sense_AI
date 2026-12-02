"""Speech Service.

Transcribes farmer voice recordings. Local demo default: the web client
transcribes in the browser (Web Speech API) and posts the transcript, so the
pipeline works without any paid key. When a server-side provider is configured
the audio itself is transcribed here.

Audio is stored as a reference only when the farmer consented to retention.
"""

from __future__ import annotations

import logging
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx

from ..config import settings

logger = logging.getLogger("folksense.speech")

ALLOWED_EXT = {".webm", ".wav", ".mp3", ".m4a", ".ogg", ".opus", ".mp4"}


class SpeechNotConfigured(RuntimeError):
    pass


class SpeechFailed(RuntimeError):
    pass


def provider_configured() -> bool:
    return bool(settings.speech_provider and settings.openai_api_key)


def _safe_name(filename: str | None) -> str:
    suffix = Path(filename or "audio.webm").suffix.lower()
    if suffix not in ALLOWED_EXT:
        suffix = ".webm"
    return f"{uuid.uuid4().hex}{suffix}"


def save_audio(farmer_id: str, filename: str | None, data: bytes) -> tuple[Path, str]:
    folder = settings.audio_dir / farmer_id
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / _safe_name(filename)
    path.write_bytes(data)
    return path, str(path.relative_to(settings.audio_dir))


def resolve_audio(ref: str | None) -> Path | None:
    if not ref:
        return None
    candidate = (settings.audio_dir / ref).resolve()
    base = settings.audio_dir.resolve()
    if base not in candidate.parents and candidate != base:
        return None
    return candidate if candidate.exists() else None


def transcribe_file(path: Path, language: str = "en") -> str:
    if not provider_configured():
        raise SpeechNotConfigured(
            "Server-side speech-to-text is not configured. Set SPEECH_PROVIDER and "
            "OPENAI_API_KEY, or record with browser transcription / type the transcript."
        )
    if settings.speech_provider.lower() != "openai":
        raise SpeechFailed(f"Unsupported speech provider '{settings.speech_provider}'")

    url = "https://api.openai.com/v1/audio/transcriptions"
    headers = {"Authorization": f"Bearer {settings.openai_api_key}"}
    lang_map = {"en": "en", "kn": "kn", "hi": "hi", "mr": "mr"}
    try:
        with path.open("rb") as fh:
            files = {"file": (path.name, fh, "application/octet-stream")}
            data = {
                "model": settings.openai_transcribe_model,
                "language": lang_map.get(language, language),
            }
            with httpx.Client(timeout=60.0) as client:
                resp = client.post(url, headers=headers, files=files, data=data)
    except httpx.HTTPError as exc:
        raise SpeechFailed(f"Speech provider unreachable: {exc}") from exc
    if resp.status_code != 200:
        raise SpeechFailed(f"Speech provider HTTP {resp.status_code}: {resp.text[:200]}")
    text = (resp.json().get("text") or "").strip()
    if not text:
        raise SpeechFailed("Speech provider returned an empty transcript")
    return text


def discard_audio(ref: str | None) -> bool:
    path = resolve_audio(ref)
    if path is None:
        return False
    try:
        path.unlink()
        return True
    except OSError:
        return False


def cleanup_drafts(max_age_hours: int | None = None) -> int:
    """Delete audio drafts not yet attached to a stored observation."""
    max_age_hours = max_age_hours or settings.audio_draft_retention_hours
    cutoff = datetime.now(timezone.utc).timestamp() - max_age_hours * 3600
    removed = 0
    for path in settings.audio_dir.rglob("*"):
        if not path.is_file():
            continue
        if path.stat().st_mtime < cutoff:
            try:
                path.unlink()
                removed += 1
            except OSError:
                continue
    return removed


def normalise_transcript(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()
