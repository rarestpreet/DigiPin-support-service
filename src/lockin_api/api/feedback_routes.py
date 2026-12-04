"""Feedback on resolved addresses (F33) and the access notes couriers add (P4).

Both need DATABASE_URL. The owner or contributor reference is sent in the X-Owner-Ref header,
the same opaque id the business uses for its own user, so it never reaches access logs.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response

from lockin_api.api.places_routes import Db, OwnerRef, Tenant
from lockin_api.api.routes import ERRORS, require_key
from lockin_api.core.errors import PlacesDisabled
from lockin_api.schemas.models import (
    ErasedOut,
    FeedbackAccepted,
    FeedbackCreate,
    FeedbackOut,
    NoteCreate,
    NoteOut,
)
from lockin_api.services import digipin_service, feedback_service, notes_service

PREFIX = "/api/v1"

feedback = APIRouter(
    prefix=f"{PREFIX}/feedback",
    tags=["feedback"],
    dependencies=[Depends(require_key)],
    responses=ERRORS,
)
notes = APIRouter(
    prefix=f"{PREFIX}/access-notes",
    tags=["access notes"],
    dependencies=[Depends(require_key)],
    responses=ERRORS,
)


def _feedback_out(rec) -> FeedbackOut:
    return FeedbackOut.model_validate(rec, from_attributes=True)


@feedback.post("", response_model=FeedbackAccepted, status_code=202)
def create_feedback(
    body: FeedbackCreate, request: Request, tenant: Tenant, owner: OwnerRef
) -> FeedbackAccepted:
    """Store the facts about one resolved address and what the person did with it.

    Answers 202 at once. The row is saved as `pending`; a scheduler picks it up within a few
    hours, derives the trust tier, the distances and the reverse-geocode cross-check, and marks it
    `done` (or retries it, then `failed`).
    """
    db = request.app.state.db
    if db is None:
        raise PlacesDisabled("feedback is not enabled on this server (no DATABASE_URL)")
    data = body.model_dump(exclude={"consent"})
    with db.session() as session:  # the saved row is the outbox entry: nothing else to publish
        rec = feedback_service.create_feedback(
            session, tenant, owner, data, request.app.state.geocoder_name
        )
        record_id = rec.id
    return FeedbackAccepted(id=record_id, status="pending")


@feedback.get("", response_model=list[FeedbackOut])
def list_feedback(session: Db, tenant: Tenant, owner: OwnerRef) -> list[FeedbackOut]:
    """Everything stored for this owner reference (the data export)."""
    return [_feedback_out(r) for r in feedback_service.list_feedback(session, tenant, owner)]


@feedback.delete("", response_model=ErasedOut)
def erase_feedback(session: Db, tenant: Tenant, owner: OwnerRef) -> ErasedOut:
    """Delete every feedback record for this owner reference (erasure on request)."""
    return ErasedOut(deleted=feedback_service.erase_owner_feedback(session, tenant, owner))


@feedback.get("/{record_id}", response_model=FeedbackOut)
def read_feedback(record_id: str, session: Db, tenant: Tenant, owner: OwnerRef) -> FeedbackOut:
    return _feedback_out(feedback_service.get_feedback(session, tenant, owner, record_id))


@feedback.delete("/{record_id}", status_code=204)
def delete_feedback(record_id: str, session: Db, tenant: Tenant, owner: OwnerRef) -> Response:
    feedback_service.delete_feedback(session, tenant, owner, record_id)
    return Response(status_code=204)


def _note_out(note, confirmations: int) -> NoteOut:
    return NoteOut(
        id=note.id,
        digipin=note.digipin,
        formatted=digipin_service.decode_point(note.digipin).formatted,
        kind=note.kind,
        text=note.text,
        confirmations=confirmations,
        created_at=note.created_at,
    )


@notes.post("", response_model=NoteOut, status_code=201)
def add_note(body: NoteCreate, session: Db, tenant: Tenant, owner: OwnerRef) -> NoteOut:
    """Add an entrance or access note at a DIGIPIN. `X-Owner-Ref` is the contributor."""
    note, n = notes_service.create_note(
        session, tenant, owner, body.kind, body.text, body.digipin, body.latitude, body.longitude
    )
    return _note_out(note, n)


@notes.get("", response_model=list[NoteOut])
def find_notes(
    session: Db,
    tenant: Tenant,
    digipin: Annotated[str, Query(min_length=1, max_length=20)],
    level: Annotated[int, Query(ge=1, le=10, description="10 exact cell, 9 about 15 m")] = 9,
) -> list[NoteOut]:
    """Notes at or around a DIGIPIN: every note that shares its first `level` characters."""
    return [_note_out(n, c) for n, c in notes_service.find_notes(session, tenant, digipin, level)]


@notes.post("/{note_id}/confirm", response_model=NoteOut)
def confirm_note(note_id: str, session: Db, tenant: Tenant, owner: OwnerRef) -> NoteOut:
    """Another courier confirms the note is still right. Once per reference."""
    note, n = notes_service.confirm_note(session, tenant, owner, note_id)
    return _note_out(note, n)


@notes.delete("", response_model=ErasedOut)
def erase_notes(session: Db, tenant: Tenant, owner: OwnerRef) -> ErasedOut:
    """Delete every note this contributor wrote, and withdraw their confirmations."""
    return ErasedOut(deleted=notes_service.erase_contributor(session, tenant, owner))


@notes.delete("/{note_id}", status_code=204)
def delete_note(note_id: str, session: Db, tenant: Tenant, owner: OwnerRef) -> Response:
    notes_service.delete_note(session, tenant, owner, note_id)
    return Response(status_code=204)
