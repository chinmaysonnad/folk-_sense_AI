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
    else:
        connect_args: dict = {
            # Supabase's transaction pooler (port 6543) cannot keep prepared
            # statements between transactions; disabling them is harmless elsewhere.
            "prepare_threshold": None,
            "connect_timeout": 15,
        }
        if "supabase" in url and "sslmode=" not in url:
            connect_args["sslmode"] = "require"
        kwargs["connect_args"] = connect_args
        kwargs["pool_size"] = 5
        kwargs["max_overflow"] = 5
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
        # Supabase Auth accounts carry the provider's user id instead of a
        # password hash.
        if "supabase_user_id" not in columns:
            with engine.begin() as conn:
                conn.execute(
                    text("ALTER TABLE accounts ADD COLUMN supabase_user_id VARCHAR(64)")
                )
        # Phone (SMS code) sign-in.
        if "phone" not in columns:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE accounts ADD COLUMN phone VARCHAR(20)"))
                conn.execute(
                    text("CREATE INDEX IF NOT EXISTS ix_accounts_phone ON accounts (phone)")
                )
        indexes = {i["name"] for i in inspect(engine).get_indexes("accounts")}
        if "ix_accounts_supabase_user_id" not in indexes:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS ix_accounts_supabase_user_id "
                        "ON accounts (supabase_user_id)"
                    )
                )


def _add_observation_columns() -> None:
    """Columns added after the first observation release."""
    inspector = inspect(engine)
    if "folk_observations" not in set(inspector.get_table_names()):
        return
    columns = {c["name"] for c in inspector.get_columns("folk_observations")}
    additions = {
        "original_text_en": 'ALTER TABLE folk_observations ADD COLUMN original_text_en TEXT DEFAULT \'\'',
        "reported_occurred": "ALTER TABLE folk_observations ADD COLUMN reported_occurred BOOLEAN",
        "reported_at": "ALTER TABLE folk_observations ADD COLUMN reported_at TIMESTAMP",
        # folk-sign observations saved from the chatbot
        "sign_code": "ALTER TABLE folk_observations ADD COLUMN sign_code VARCHAR(200)",
        "sign_source": "ALTER TABLE folk_observations ADD COLUMN sign_source VARCHAR(16)",
        "sign_name": "ALTER TABLE folk_observations ADD COLUMN sign_name VARCHAR(200) DEFAULT ''",
        "prediction_type": "ALTER TABLE folk_observations ADD COLUMN prediction_type VARCHAR(20)",
        "prediction_text": "ALTER TABLE folk_observations ADD COLUMN prediction_text TEXT DEFAULT ''",
        "time_scale": "ALTER TABLE folk_observations ADD COLUMN time_scale VARCHAR(16) DEFAULT ''",
        "window_hours": "ALTER TABLE folk_observations ADD COLUMN window_hours INTEGER",
        "check_date": "ALTER TABLE folk_observations ADD COLUMN check_date DATE",
        "check_date_source": "ALTER TABLE folk_observations ADD COLUMN check_date_source VARCHAR(120) DEFAULT ''",
        "forecast_snapshot": "ALTER TABLE folk_observations ADD COLUMN forecast_snapshot JSON",
        "farmer_verdict": "ALTER TABLE folk_observations ADD COLUMN farmer_verdict VARCHAR(12)",
        "farmer_verdict_at": "ALTER TABLE folk_observations ADD COLUMN farmer_verdict_at TIMESTAMP",
        "farmer_verdict_first_at": "ALTER TABLE folk_observations ADD COLUMN farmer_verdict_first_at TIMESTAMP",
        "weather_verdict": "ALTER TABLE folk_observations ADD COLUMN weather_verdict VARCHAR(12)",
        "weather_detail": "ALTER TABLE folk_observations ADD COLUMN weather_detail JSON",
        "weather_checked_at": "ALTER TABLE folk_observations ADD COLUMN weather_checked_at TIMESTAMP",
        "reporter_key": "ALTER TABLE folk_observations ADD COLUMN reporter_key VARCHAR(64) DEFAULT ''",
        "answer_label": "ALTER TABLE folk_observations ADD COLUMN answer_label VARCHAR(24)",
        "reading_headline": "ALTER TABLE folk_observations ADD COLUMN reading_headline TEXT DEFAULT ''",
    }
    with engine.begin() as conn:
        for name, statement in additions.items():
            if name not in columns:
                conn.execute(text(statement))
        for name in ("sign_code", "sign_source"):
            conn.execute(text(
                f"CREATE INDEX IF NOT EXISTS ix_folk_observations_{name} ON folk_observations ({name})"
            ))


def _lock_down_postgres_tables() -> None:
    """Turn on row-level security for every app table.

    On Supabase, tables in the `public` schema are reachable through the REST
    API with the public (publishable/anon) key. With RLS on and no policies,
    that API sees nothing, while this backend - connected as the table owner -
    is unaffected. Farm data and session tokens therefore stay server-side.
    """
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            schema = table.schema or "public"
            conn.execute(
                text(f'ALTER TABLE "{schema}"."{table.name}" ENABLE ROW LEVEL SECURITY')
            )


def init_db() -> None:
    from . import models  # noqa: F401  (register metadata)

    Base.metadata.create_all(bind=engine)
    _add_missing_columns()
    _add_observation_columns()
    _lock_down_postgres_tables()
