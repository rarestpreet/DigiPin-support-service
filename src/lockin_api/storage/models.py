"""Database tables: saved places, feedback records, access notes. Only this package knows SQL."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class SavedPlace(Base):
    """One named place. `tenant` is the API key name of the business, `owner_ref` is the opaque
    reference that business uses for its own user. We never see who the person is."""

    __tablename__ = "saved_places"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    tenant: Mapped[str] = mapped_column(String(64))
    owner_ref: Mapped[str] = mapped_column(String(128))
    label: Mapped[str] = mapped_column(String(100))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    digipin: Mapped[str] = mapped_column(String(10))
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (Index("ix_saved_places_owner", "tenant", "owner_ref"),)


class ShareLink(Base):
    """A revocable read-only link for a rider. Only the SHA-256 of the token is stored."""

    __tablename__ = "share_links"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    place_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("saved_places.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FeedbackRecord(Base):
    """Raw facts about one resolved address and what the person did with it (F33).

    Facts are stored, verdicts are derived from them, so thresholds can change later and the
    derived columns be recomputed without asking anyone again. The derived columns stay empty
    until the worker has processed the record.
    """

    __tablename__ = "feedback_records"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    tenant: Mapped[str] = mapped_column(String(64))
    owner_ref: Mapped[str] = mapped_column(String(128))
    purpose: Mapped[str] = mapped_column(String(16), default="production")  # or calibration
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending, done, failed
    # outbox bookkeeping: the scheduler picks pending rows whose next_attempt_at has passed
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # a short label, never address text
    last_error: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # what the system said
    input_text: Mapped[str] = mapped_column(String(500))
    parsed: Mapped[dict] = mapped_column(JSON, default=dict)  # field -> value as returned
    match_level: Mapped[str | None] = mapped_column(String(16), nullable=True)
    server_latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    server_longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    parser_version: Mapped[str] = mapped_column(String(32))
    geocoder: Mapped[str] = mapped_column(String(32))

    # what the person said and did
    device_latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    device_longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    final_latitude: Mapped[float] = mapped_column(Float)
    final_longitude: Mapped[float] = mapped_column(Float)
    at_address: Mapped[bool] = mapped_column(Boolean)
    dragged: Mapped[bool] = mapped_column(Boolean)
    device_type: Mapped[str] = mapped_column(String(16), default="unknown")
    corrected_fields: Mapped[dict] = mapped_column(JSON, default=dict)  # field -> value they kept

    # derived by the worker, recomputable
    tier: Mapped[str | None] = mapped_column(String(16), nullable=True)
    error_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    device_gap_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    fields_right: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    wrong_fields: Mapped[list] = mapped_column(JSON, default=list)
    reverse_check: Mapped[dict] = mapped_column(JSON, default=dict)
    blame: Mapped[str | None] = mapped_column(String(32), nullable=True)

    __table_args__ = (
        Index("ix_feedback_owner", "tenant", "owner_ref"),
        Index("ix_feedback_due", "status", "next_attempt_at"),
    )


class AccessNote(Base):
    """A courier-contributed entrance or access note keyed by DIGIPIN (P4)."""

    __tablename__ = "access_notes"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    tenant: Mapped[str] = mapped_column(String(64))
    contributor_ref: Mapped[str] = mapped_column(String(128))
    digipin: Mapped[str] = mapped_column(String(10), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    text: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_access_notes_tenant_digipin", "tenant", "digipin"),)


class AccessNoteConfirmation(Base):
    """One courier confirming a note. A reference can confirm a note once."""

    __tablename__ = "access_note_confirmations"

    note_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("access_notes.id", ondelete="CASCADE"), primary_key=True
    )
    confirmer_ref: Mapped[str] = mapped_column(String(128), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
