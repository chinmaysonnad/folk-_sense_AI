"""Database engine and session management (SQLite local, PostgreSQL/Supabase)."""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings


class Base(DeclarativeBase):
    pass


def _make_engine():
    url = settings.sqlalchemy_url
    kwargs: dict = {"pool_pre_ping": True, "future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    engine = create_engine(url, **kwargs)
    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _fk_on(dbapi_conn, _):  # pragma: no cover - sqlite only
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()

    return engine


engine = _make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _add_missing_columns() -> None:
    """create_all() cannot add columns to existing tables.

    Accounts were added after the first release, so an existing SQLite file needs
    the new `farmers.account_id` column. Safe to run on every start.
    """
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    if "farmers" in tables:
        columns = {c["name"] for c in inspector.get_columns("farmers")}
        if "account_id" not in columns:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE farmers ADD COLUMN account_id VARCHAR(36)"))

    if "accounts" in tables:
        columns = {c["name"] for c in inspector.get_columns("accounts")}
        default = "0" if engine.dialect.name == "sqlite" else "false"
        if "email_verified" not in columns:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "ALTER TABLE accounts ADD COLUMN email_verified "
                        f"BOOLEAN NOT NULL DEFAULT {default}"
                    )
                )
        if "email_verified_at" not in columns:
            with engine.begin() as conn:
                conn.execute(
                    text("ALTER TABLE accounts ADD COLUMN email_verified_at TIMESTAMP")
                )


def init_db() -> None:
    from . import models  # noqa: F401  (register metadata)

    Base.metadata.create_all(bind=engine)
    _add_missing_columns()
