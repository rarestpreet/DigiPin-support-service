"""Engine and session handling. Saved places are optional: no DATABASE_URL, no database."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, event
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

    @contextmanager
    def session(self) -> Iterator[Session]:
        with self._sessions() as session:
            try:
                yield session
                session.commit()
            except Exception:
                session.rollback()
                raise
