"""Background job worker.

Runs:
  * observation evaluation once prediction windows close (plus retries when a
    weather gap has since been filled by the archive),
  * periodic crop/weather alert refresh,
  * housekeeping (audio draft retention, stale forecast cache).

Started with the API by default (WORKER_ENABLED=1) and also runnable as a
one-shot CLI:

    python -m app.worker --once
    python -m app.worker            # long running scheduler
"""

from __future__ import annotations

import argparse
import logging
import time
from datetime import date, datetime, timedelta, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import Session

from .config import settings
from .database import SessionLocal
from .models import AppMeta
from .services import alerts, reliability, sign_tracking, speech, validation, weather

logger = logging.getLogger("folksense.worker")

_scheduler: BackgroundScheduler | None = None


def _mark(db: Session, key: str, value: str) -> None:
    row = db.get(AppMeta, key)
    if row:
        row.value = value
        row.updated_at = datetime.now(timezone.utc)
    else:
        db.add(AppMeta(key=key, value=value))
    db.commit()


def evaluation_cycle(db: Session | None = None) -> dict:
    own = db is None
    session = db or SessionLocal()
    evaluated = 0
    failed = 0
    try:
        for obs in validation.due_observations(session):
            try:
                validation.evaluate_observation(session, obs)
                evaluated += 1
            except Exception as exc:  # noqa: BLE001
                session.rollback()
                failed += 1
                logger.exception("evaluation failed for observation %s: %s", obs.id, exc)
        retried = validation.retry_unverifiable(session)
        try:
            # weather verdicts for saved folk-sign observations whose window closed
            signs = sign_tracking.weather_cycle(session)
        except Exception as exc:  # noqa: BLE001
            session.rollback()
            logger.exception("sign weather check failed: %s", exc)
            signs = {"weather_checked": 0, "failed": True}
        _mark(session, "last_evaluation_run", datetime.now(timezone.utc).isoformat())
        result = {"evaluated": evaluated, "failed": failed, "retried": retried, "signs": signs}
        logger.info("evaluation cycle: %s", result)
        return result
    finally:
        if own:
            session.close()


def alert_cycle(db: Session | None = None) -> dict:
    own = db is None
    session = db or SessionLocal()
    try:
        result = alerts.refresh_all(session)
        _mark(session, "last_alert_run", datetime.now(timezone.utc).isoformat())
        logger.info("alert cycle: %s", result)
        return result
    finally:
        if own:
            session.close()


def maintenance_cycle(db: Session | None = None) -> dict:
    own = db is None
    session = db or SessionLocal()
    try:
        removed = speech.cleanup_drafts()
        purged = weather.purge_forecast_cache(
            session, date.today() - timedelta(days=30)
        )
        _mark(session, "last_maintenance_run", datetime.now(timezone.utc).isoformat())
        return {"audio_removed": removed, "forecast_rows_purged": purged}
    finally:
        if own:
            session.close()


def run_all_once() -> dict:
    evaluation = evaluation_cycle()
    alert_result = alert_cycle()
    maintenance = maintenance_cycle()
    return {"evaluation": evaluation, "alerts": alert_result, "maintenance": maintenance}


def start_scheduler() -> BackgroundScheduler | None:
    global _scheduler
    if _scheduler is not None:
        return _scheduler
    scheduler = BackgroundScheduler(timezone="UTC", daemon=True)
    scheduler.add_job(
        evaluation_cycle,
        "interval",
        minutes=settings.evaluation_interval_minutes,
        id="evaluate_observations",
        max_instances=1,
        coalesce=True,
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=20),
    )
    scheduler.add_job(
        alert_cycle,
        "interval",
        minutes=settings.alert_interval_minutes,
        id="refresh_alerts",
        max_instances=1,
        coalesce=True,
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=45),
    )
    scheduler.add_job(
        maintenance_cycle,
        "interval",
        hours=6,
        id="maintenance",
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    _scheduler = scheduler
    logger.info(
        "worker scheduler started (evaluation every %s min, alerts every %s min)",
        settings.evaluation_interval_minutes,
        settings.alert_interval_minutes,
    )
    return scheduler


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None


def main() -> None:
    parser = argparse.ArgumentParser(description="FolkSense AI background worker")
    parser.add_argument("--once", action="store_true", help="run one cycle and exit")
    parser.add_argument(
        "--every", type=int, default=300, help="seconds between cycles in long-running mode"
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    from .database import init_db

    init_db()

    if args.once:
        print(run_all_once())
        return

    start_scheduler()
    print("worker running; press Ctrl+C to stop")
    try:
        while True:
            time.sleep(args.every)
    except KeyboardInterrupt:
        stop_scheduler()


if __name__ == "__main__":
    main()
