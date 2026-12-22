from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from backend.app.core.config import Settings


@pytest.mark.parametrize("existing_route", [None, "held"])
def test_first_reply_migration_preserves_existing_tickets(tmp_path, monkeypatch, existing_route):
    database_path = (tmp_path / "tickets.db").as_posix()
    monkeypatch.setattr(Settings, "DATABASE_URL", f"sqlite+aiosqlite:///{database_path}")
    backend_dir = Path(__file__).resolve().parents[1]
    config = Config()
    config.set_main_option("script_location", str(backend_dir / "db" / "migrations"))

    engine = create_engine(f"sqlite:///{database_path}")
    try:
        with engine.begin() as db:
            db.execute(text("CREATE TABLE tickets (ticket_id VARCHAR(64) PRIMARY KEY)"))
            db.execute(text("INSERT INTO tickets (ticket_id) VALUES ('T-OLD')"))
            if existing_route:
                db.execute(text("ALTER TABLE tickets ADD COLUMN first_reply_route VARCHAR(16)"))
                db.execute(text("UPDATE tickets SET first_reply_route = :route"), {"route": existing_route})

        command.upgrade(config, "head")
        command.upgrade(config, "head")
        with engine.begin() as db:
            assert db.execute(text("SELECT ticket_id, first_reply_route FROM tickets")).one() == (
                "T-OLD", existing_route
            )
            assert db.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "20261220_02"
            db.execute(text("INSERT INTO tickets (ticket_id) VALUES ('T-NEW')"))
            assert db.execute(text(
                "SELECT first_reply_route FROM tickets WHERE ticket_id = 'T-NEW'"
            )).scalar_one() is None

        command.downgrade(config, "20261220_01")
        with engine.connect() as db:
            assert db.execute(text(
                "SELECT first_reply_route FROM tickets WHERE ticket_id = 'T-OLD'"
            )).scalar_one() == existing_route

        command.downgrade(config, "base")
        with engine.connect() as db:
            assert [column["name"] for column in inspect(db).get_columns("tickets")] == ["ticket_id"]
            assert db.execute(text("SELECT ticket_id FROM tickets ORDER BY ticket_id")).scalars().all() == [
                "T-NEW", "T-OLD"
            ]
    finally:
        engine.dispose()
