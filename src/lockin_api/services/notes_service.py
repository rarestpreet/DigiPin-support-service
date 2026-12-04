"""Courier access notes keyed by DIGIPIN (P4): "use the rear gate", "guard needs a call".

Notes belong to the business (tenant) whose API key wrote them, so one business never sees
another's notes. A contributor is an opaque reference, never a name. A note can be confirmed by
other contributors, which is how a stale note is told from a reliable one.
"""

from __future__ import annotations

import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from lockin_api.core.digipin import normalize_prefix
from lockin_api.core.errors import DomainError, PlaceNotFound
from lockin_api.services import digipin_service
from lockin_api.storage.models import AccessNote, AccessNoteConfirmation

KINDS = ("entrance", "gate", "access", "parking", "warning", "other")
MAX_NOTES_PER_CELL = 20
MAX_NOTES_PER_CONTRIBUTOR = 500
MAX_RESULTS = 50


class NoteNotFound(PlaceNotFound):
    code = "NOTE_NOT_FOUND"


class NoteLimitReached(DomainError):
    code = "NOTE_LIMIT_REACHED"


class NoteConflict(DomainError):
    code = "NOTE_CONFLICT"


def _confirmations(session: Session, note_ids: list[str]) -> dict[str, int]:
    if not note_ids:
        return {}
    rows = session.execute(
        select(AccessNoteConfirmation.note_id, func.count())
        .where(AccessNoteConfirmation.note_id.in_(note_ids))
        .group_by(AccessNoteConfirmation.note_id)
    )
    return {note_id: n for note_id, n in rows}


def create_note(
    session: Session,
    tenant: str,
    contributor: str,
    kind: str,
    text: str,
    digipin: str | None,
    latitude: float | None,
    longitude: float | None,
) -> tuple[AccessNote, int]:
    if digipin is not None:
        code = digipin_service.decode_point(digipin).digipin
    else:
        code = digipin_service.encode_point(latitude, longitude).digipin
    in_cell = session.scalar(
        select(func.count())
        .select_from(AccessNote)
        .where(AccessNote.tenant == tenant, AccessNote.digipin == code)
    )
    mine = session.scalar(
        select(func.count())
        .select_from(AccessNote)
        .where(AccessNote.tenant == tenant, AccessNote.contributor_ref == contributor)
    )
    if in_cell >= MAX_NOTES_PER_CELL or mine >= MAX_NOTES_PER_CONTRIBUTOR:
        raise NoteLimitReached("too many notes here or from this contributor")
    note = AccessNote(
        id=uuid.uuid4().hex,
        tenant=tenant,
        contributor_ref=contributor,
        digipin=code,
        kind=kind,
        text=text,
    )
    session.add(note)
    session.flush()
    session.refresh(note)
    return note, 0


def find_notes(
    session: Session, tenant: str, digipin: str, level: int
) -> list[tuple[AccessNote, int]]:
    """Notes in the cell and the cells around it: every note that shares the first `level`
    characters. Level 10 is the exact cell (about 4 m), 9 about 15 m, 8 about 60 m."""
    code = digipin_service.decode_point(digipin).digipin
    prefix = normalize_prefix(code[:level])
    notes = list(
        session.scalars(
            select(AccessNote)
            .where(AccessNote.tenant == tenant, AccessNote.digipin.startswith(prefix))
            .limit(500)
        )
    )
    counts = _confirmations(session, [n.id for n in notes])
    ranked = sorted(notes, key=lambda n: (counts.get(n.id, 0), n.created_at), reverse=True)
    return [(n, counts.get(n.id, 0)) for n in ranked[:MAX_RESULTS]]


def _get(session: Session, tenant: str, note_id: str) -> AccessNote:
    note = session.scalar(
        select(AccessNote).where(AccessNote.id == note_id, AccessNote.tenant == tenant)
    )
    if note is None:
        raise NoteNotFound("no such note")
    return note


def confirm_note(
    session: Session, tenant: str, confirmer: str, note_id: str
) -> tuple[AccessNote, int]:
    note = _get(session, tenant, note_id)
    if note.contributor_ref == confirmer:
        raise NoteConflict("a contributor cannot confirm their own note")
    exists = session.get(AccessNoteConfirmation, (note.id, confirmer))
    if exists is None:
        session.add(AccessNoteConfirmation(note_id=note.id, confirmer_ref=confirmer))
        session.flush()
    return note, _confirmations(session, [note.id]).get(note.id, 0)


def delete_note(session: Session, tenant: str, contributor: str, note_id: str) -> None:
    note = _get(session, tenant, note_id)
    if note.contributor_ref != contributor:
        raise NoteNotFound("no such note")  # same answer, so nobody learns which ids exist
    session.execute(delete(AccessNoteConfirmation).where(AccessNoteConfirmation.note_id == note.id))
    session.delete(note)


def erase_contributor(session: Session, tenant: str, contributor: str) -> int:
    ids = list(
        session.scalars(
            select(AccessNote.id).where(
                AccessNote.tenant == tenant, AccessNote.contributor_ref == contributor
            )
        )
    )
    if ids:
        session.execute(
            delete(AccessNoteConfirmation).where(AccessNoteConfirmation.note_id.in_(ids))
        )
        session.execute(delete(AccessNote).where(AccessNote.id.in_(ids)))
    # also withdraw their confirmations of other people's notes
    session.execute(
        delete(AccessNoteConfirmation).where(AccessNoteConfirmation.confirmer_ref == contributor)
    )
    return len(ids)
