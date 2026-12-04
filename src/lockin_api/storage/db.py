"""Engine and session handling. Saved places are optional: no DATABASE_URL, no database."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from lockin_api.storage.models import Base


def normalise_url(url: str) -> str:
    """Hosts hand out postgres:// or postgresql:// URLs, SQLAlchemy needs the driver named."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


class Database:
    def __init__(self, url: str) -> None:
        url = normalise_url(url)
        self.engine = create_engine(url, pool_pre_ping=True)
        if url.startswith("sqlite"):  # local experiments only: enforce the cascade like Postgres
            event.listen(self.engine, "connect", lambda c, _: c.execute("PRAGMA foreign_keys=ON"))
        self._sessions = sessionmaker(self.engine, expire_on_commit=False)

    def create_tables(self) -> None:
        Base.metadata.create_all(self.engine)
        self._add_outbox_columns()

    def _add_outbox_columns(self) -> None:
        """create_all never alters a table. Add the outbox columns to one made by an older build."""
        have = {c["name"] for c in inspect(self.engine).get_columns("feedback_records")}
        pg = self.engine.dialect.name == "postgresql"
        timestamp = "TIMESTAMP WITH TIME ZONE" if pg else "DATETIME"
        wanted = {
            "attempts": "INTEGER NOT NULL DEFAULT 0",
            "next_attempt_at": f"{timestamp} DEFAULT CURRENT_TIMESTAMP",
            "last_error": "VARCHAR(100)",
        }
        with self.engine.begin() as conn:
            for name, ddl in wanted.items():
                if name not in have:
                    conn.execute(text(f"ALTER TABLE feedback_records ADD COLUMN {name} {ddl}"))

    @contextmanager
    def session(self) -> Iterator[Session]:
        with self._sessions() as session:
            try:
                yield session
                session.commit()
            except Exception:
                session.rollback()
                raise
