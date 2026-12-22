from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from config.settings import Settings


def alembic_config(db_url: str) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", (Path(__file__).parent / "migrations").as_posix())
    cfg.set_main_option("sqlalchemy.url", db_url.replace("%", "%%"))
    return cfg


def open_db(settings: Settings) -> sessionmaker[Session]:
    """Voer openstaande migraties uit en geef een sessionmaker terug."""
    url = settings.db_url
    if url.startswith("sqlite:///"):
        Path(url[len("sqlite:///"):]).parent.mkdir(parents=True, exist_ok=True)
    command.upgrade(alembic_config(url), "head")
    engine = create_engine(url)
    if engine.dialect.name == "sqlite":
        @event.listens_for(engine, "connect")
        def _pragma(conn, _):  # type: ignore[no-untyped-def]
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA journal_mode=WAL")
    return sessionmaker(engine, expire_on_commit=False)
