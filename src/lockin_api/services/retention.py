"""Retention limits (F36): delete what is older than the configured number of days.

0 days means keep until the owner deletes it. Share links are always cleaned up a month after
they expire. Runs at start and then about once an hour from the worker thread.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select

from lockin_api.storage.models import (
    AccessNote,
    AccessNoteConfirmation,
    FeedbackRecord,
    SavedPlace,
    ShareLink,
)

logger = logging.getLogger("lockin_api.retention")


def purge(db, feedback_days: int, place_days: int, note_days: int) -> dict[str, int]:
    now = datetime.now(UTC)
    counts = {"feedback": 0, "places": 0, "notes": 0, "share_links": 0}
    with db.session() as s:
        if feedback_days > 0:
            cut = now - timedelta(days=feedback_days)
            counts["feedback"] = s.execute(
                delete(FeedbackRecord).where(FeedbackRecord.created_at < cut)
            ).rowcount
        if place_days > 0:
            cut = now - timedelta(days=place_days)
            old = list(s.scalars(select(SavedPlace.id).where(SavedPlace.updated_at < cut)))
            if old:
                s.execute(delete(ShareLink).where(ShareLink.place_id.in_(old)))
                counts["places"] = s.execute(
                    delete(SavedPlace).where(SavedPlace.id.in_(old))
                ).rowcount
        if note_days > 0:
            cut = now - timedelta(days=note_days)
            old = list(s.scalars(select(AccessNote.id).where(AccessNote.created_at < cut)))
            if old:
                s.execute(
                    delete(AccessNoteConfirmation).where(AccessNoteConfirmation.note_id.in_(old))
                )
                counts["notes"] = s.execute(
                    delete(AccessNote).where(AccessNote.id.in_(old))
                ).rowcount
        counts["share_links"] = s.execute(
            delete(ShareLink).where(ShareLink.expires_at < now - timedelta(days=30))
        ).rowcount
    if any(counts.values()):
        logger.info("retention purge", extra={"purged": counts})
    return counts
