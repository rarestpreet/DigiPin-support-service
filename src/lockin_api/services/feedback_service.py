"""Feedback records (F33 to F37): store raw facts, derive trust and blame, answer deletion.

The route stores the facts as a `pending` row and returns at once. That row is the outbox
entry: it is written in the same transaction as the facts, so it cannot be lost. A scheduler
(feedback_scheduler.py) polls for due `pending` rows every few hours, derives the tier, the error
distances, the field verdict and the reverse-geocode cross-check, and marks the row `done`. A
failure schedules a retry with a growing delay; after MAX_ATTEMPTS the row is marked `failed`.
Everything derived can be recomputed from the facts.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from lockin_api import __version__
from lockin_api.core import trust
from lockin_api.core.address import FIELD_NAMES
from lockin_api.core.address.reference import load_reference, norm
from lockin_api.core.errors import DomainError, GeocoderRateLimited, GeocoderUnavailable
from lockin_api.core.errors import PlaceNotFound as _NotFound
from lockin_api.providers.base import Geocoder
from lockin_api.services.address_service import _CITY_KEYS, _DISTRICT_KEYS, _first, _overlaps
from lockin_api.storage.models import FeedbackRecord

MAX_RECORDS_PER_OWNER = 1000
# wait after the 1st, 2nd, 3rd and 4th failure; the 5th failure gives up. The data is for
# improving the service, so hours are fine and a flaky geocoder gets time to recover.
RETRY_DELAYS_H = (1, 6, 24, 72)
MAX_ATTEMPTS = len(RETRY_DELAYS_H) + 1
LEASE = timedelta(minutes=30)  # a claimed row is not claimed again until this passes


class FeedbackLimitReached(DomainError):
    code = "FEEDBACK_LIMIT_REACHED"


class FeedbackNotFound(_NotFound):
    code = "FEEDBACK_NOT_FOUND"


@dataclass(frozen=True)
class Derived:
    tier: str
    error_m: float | None
    device_gap_m: float | None
    fields_right: bool | None
    wrong_fields: list[str]
    blame: str | None


def wrong_fields(parsed: dict, corrected: dict) -> list[str]:
    """Fields the person changed. A value they added where the parser found none counts too."""
    wrong = []
    for name in FIELD_NAMES:
        if name not in corrected:
            continue
        if norm(str(corrected[name])) != norm(str(parsed.get(name, ""))):
            wrong.append(name)
    return wrong


def derive(rec: FeedbackRecord) -> Derived:
    """Everything that can be computed from the stored facts alone, no network."""
    tier = trust.pin_tier(rec.at_address, rec.accuracy_m, rec.dragged)
    error_m = None
    if rec.server_latitude is not None and rec.server_longitude is not None:
        error_m = trust.distance_m(
            rec.server_latitude, rec.server_longitude, rec.final_latitude, rec.final_longitude
        )
    gap = None
    if rec.device_latitude is not None and rec.device_longitude is not None:
        gap = trust.distance_m(
            rec.device_latitude, rec.device_longitude, rec.final_latitude, rec.final_longitude
        )
    wrong = wrong_fields(rec.parsed or {}, rec.corrected_fields or {})
    fields_right = None if not rec.corrected_fields else not wrong
    return Derived(
        tier, error_m, gap, fields_right, wrong, trust.blame(tier, fields_right, error_m)
    )


def apply_derived(rec: FeedbackRecord, d: Derived) -> None:
    rec.tier, rec.error_m, rec.device_gap_m = d.tier, d.error_m, d.device_gap_m
    rec.fields_right, rec.wrong_fields, rec.blame = d.fields_right, d.wrong_fields, d.blame


def create_feedback(
    session: Session, tenant: str, owner_ref: str, data: dict, geocoder_name: str
) -> FeedbackRecord:
    count = len(
        session.scalars(
            select(FeedbackRecord.id).where(
                FeedbackRecord.tenant == tenant, FeedbackRecord.owner_ref == owner_ref
            )
        ).all()
    )
    if count >= MAX_RECORDS_PER_OWNER:
        raise FeedbackLimitReached("too many feedback records for this owner, delete some first")
    rec = FeedbackRecord(
        id=uuid.uuid4().hex,
        tenant=tenant,
        owner_ref=owner_ref,
        parser_version=__version__,
        geocoder=geocoder_name,
        status="pending",
        **data,
    )
    session.add(rec)
    session.flush()
    session.refresh(rec)
    return rec


def _reverse_check(rec: FeedbackRecord, geocoder: Geocoder) -> dict:
    """Does the map's address for the final pin agree on state, district and city?

    This is a cross-check for the high-level fields only. It says nothing about how people write
    the low-level fields (decision 18, issue 1).
    """
    found = geocoder.reverse(rec.final_latitude, rec.final_longitude)  # may raise: retried later
    if found is None:
        return {"error": "no address near the pin"}
    expected = {**(rec.parsed or {}), **(rec.corrected_fields or {})}
    ref = load_reference()
    out: dict[str, str] = {}
    comp = found.components
    if expected.get("state") and comp.get("state"):
        canonical = ref.states.get(norm(comp["state"]))
        out["state"] = (
            "unknown"
            if canonical is None
            else ("agree" if canonical == expected["state"] else "disagree")
        )
    if expected.get("district") and (got := _first(comp, _DISTRICT_KEYS)):
        out["district"] = "agree" if _overlaps(expected["district"], got) else "disagree"
    if expected.get("city") and (got := _first(comp, _CITY_KEYS)):
        out["city"] = "agree" if _overlaps(expected["city"], got) else "disagree"
    return out


def retry_delay(attempts: int) -> timedelta | None:
    """Wait before the next try after `attempts` failures so far, or None to give up."""
    if attempts >= MAX_ATTEMPTS:
        return None
    return timedelta(hours=RETRY_DELAYS_H[attempts - 1])


def schedule_retry(rec: FeedbackRecord, error: str, now: datetime | None = None) -> None:
    """Count a failure: wait and try again, or mark the row failed. `error` is a short label."""
    now = now or datetime.now(UTC)
    rec.attempts += 1
    rec.last_error = error[:100]
    delay = retry_delay(rec.attempts)
    if delay is None:
        rec.status = "failed"
    else:
        rec.next_attempt_at = now + delay


def claim_due(db, limit: int = 100, now: datetime | None = None) -> list[str]:
    """Pick due `pending` rows and lease them, so a crash or a second instance cannot double up.

    The lease pushes next_attempt_at forward; success or a counted failure overwrites it.
    FOR UPDATE SKIP LOCKED lets two instances claim different rows on Postgres.
    """
    now = now or datetime.now(UTC)
    with db.session() as session:
        rows = session.scalars(
            select(FeedbackRecord)
            .where(FeedbackRecord.status == "pending", FeedbackRecord.next_attempt_at <= now)
            .order_by(FeedbackRecord.next_attempt_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        ).all()
        for rec in rows:
            rec.next_attempt_at = now + LEASE
        return [rec.id for rec in rows]


def process_record(db, geocoder: Geocoder, record_id: str, now: datetime | None = None) -> None:
    """Derive, then cross-check only trusted pins (no need to spend a call otherwise).

    A geocoder outage keeps the offline results and schedules a retry for the cross-check.
    """
    with db.session() as session:
        rec = session.get(FeedbackRecord, record_id)
        if rec is None or rec.status != "pending":
            return
        apply_derived(rec, derive(rec))
        try:
            rec.reverse_check = (
                _reverse_check(rec, geocoder)
                if rec.tier in trust.TRUSTED and rec.fields_right is not None
                else {}
            )
        except (GeocoderUnavailable, GeocoderRateLimited):
            schedule_retry(rec, "geocoder unavailable", now)
            return
        rec.status, rec.last_error = "done", None


def record_error(db, record_id: str, error: str, now: datetime | None = None) -> None:
    """Count an unexpected failure from outside process_record (its own session rolled back)."""
    with db.session() as session:
        rec = session.get(FeedbackRecord, record_id)
        if rec is not None and rec.status == "pending":
            schedule_retry(rec, error, now)


def recompute_all(session: Session) -> int:
    """Re-derive tier, distances and blame for every record after a threshold change."""
    n = 0
    for rec in session.scalars(select(FeedbackRecord)):
        apply_derived(rec, derive(rec))
        n += 1
    return n


def list_feedback(session: Session, tenant: str, owner_ref: str) -> list[FeedbackRecord]:
    return list(
        session.scalars(
            select(FeedbackRecord)
            .where(FeedbackRecord.tenant == tenant, FeedbackRecord.owner_ref == owner_ref)
            .order_by(FeedbackRecord.created_at)
        )
    )


def get_feedback(session: Session, tenant: str, owner_ref: str, record_id: str) -> FeedbackRecord:
    rec = session.scalar(
        select(FeedbackRecord).where(
            FeedbackRecord.id == record_id,
            FeedbackRecord.tenant == tenant,
            FeedbackRecord.owner_ref == owner_ref,
        )
    )
    if rec is None:
        raise FeedbackNotFound("no such feedback record")
    return rec


def delete_feedback(session: Session, tenant: str, owner_ref: str, record_id: str) -> None:
    session.delete(get_feedback(session, tenant, owner_ref, record_id))


def erase_owner_feedback(session: Session, tenant: str, owner_ref: str) -> int:
    ids = list(
        session.scalars(
            select(FeedbackRecord.id).where(
                FeedbackRecord.tenant == tenant, FeedbackRecord.owner_ref == owner_ref
            )
        )
    )
    if ids:
        session.execute(delete(FeedbackRecord).where(FeedbackRecord.id.in_(ids)))
    return len(ids)
