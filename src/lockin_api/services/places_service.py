"""Saved places: a named place tied to a DIGIPIN, owned through an opaque reference.

Every query is scoped by (tenant, owner_ref), so one business can never read another's data.
Share links are random tokens, stored only as a hash, expiring, and revocable.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from lockin_api.core.errors import PlaceLimitReached, PlaceNotFound, ShareNotFound
from lockin_api.services import digipin_service
from lockin_api.storage.models import SavedPlace, ShareLink

MAX_PLACES_PER_OWNER = 200
MAX_SHARES_PER_PLACE = 10


@dataclass(frozen=True)
class NewShare:
    link: ShareLink
    token: str  # shown once, never stored


def _now() -> datetime:
    return datetime.now(UTC)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _locate(
    digipin: str | None, latitude: float | None, longitude: float | None
) -> tuple[str, float, float]:
    """Resolve whichever form the caller sent to (formatted-free code, lat, lng)."""
    if digipin is not None:
        point = digipin_service.decode_point(digipin)
    else:
        point = digipin_service.encode_point(latitude, longitude)
    return point.digipin, point.latitude, point.longitude


def create_place(
    session: Session,
    tenant: str,
    owner_ref: str,
    label: str,
    notes: str | None,
    digipin: str | None,
    latitude: float | None,
    longitude: float | None,
) -> SavedPlace:
    count = len(
        session.scalars(
            select(SavedPlace.id).where(
                SavedPlace.tenant == tenant, SavedPlace.owner_ref == owner_ref
            )
        ).all()
    )
    if count >= MAX_PLACES_PER_OWNER:
        raise PlaceLimitReached("too many saved places or share links, delete some first")
    code, lat, lng = _locate(digipin, latitude, longitude)
    place = SavedPlace(
        id=uuid.uuid4().hex,
        tenant=tenant,
        owner_ref=owner_ref,
        label=label,
        notes=notes,
        digipin=code,
        latitude=lat,
        longitude=lng,
    )
    session.add(place)
    session.flush()
    session.refresh(place)
    return place


def list_places(session: Session, tenant: str, owner_ref: str) -> list[SavedPlace]:
    return list(
        session.scalars(
            select(SavedPlace)
            .where(SavedPlace.tenant == tenant, SavedPlace.owner_ref == owner_ref)
            .order_by(SavedPlace.created_at)
        )
    )


def get_place(session: Session, tenant: str, owner_ref: str, place_id: str) -> SavedPlace:
    place = session.scalar(
        select(SavedPlace).where(
            SavedPlace.id == place_id,
            SavedPlace.tenant == tenant,
            SavedPlace.owner_ref == owner_ref,
        )
    )
    if place is None:
        raise PlaceNotFound("no such saved place")
    return place


def update_place(
    session: Session,
    tenant: str,
    owner_ref: str,
    place_id: str,
    fields: dict,
) -> SavedPlace:
    """`fields` holds only what the caller sent: label, notes, and one way to move the pin."""
    place = get_place(session, tenant, owner_ref, place_id)
    if "label" in fields:
        place.label = fields["label"]
    if "notes" in fields:
        place.notes = fields["notes"]
    if fields.get("digipin") is not None or fields.get("latitude") is not None:
        place.digipin, place.latitude, place.longitude = _locate(
            fields.get("digipin"), fields.get("latitude"), fields.get("longitude")
        )
    session.flush()
    session.refresh(place)
    return place


def delete_place(session: Session, tenant: str, owner_ref: str, place_id: str) -> None:
    place = get_place(session, tenant, owner_ref, place_id)
    session.delete(place)


def erase_owner(session: Session, tenant: str, owner_ref: str) -> int:
    """Delete everything stored for one owner reference (right to erasure). Returns the count."""
    ids = list(
        session.scalars(
            select(SavedPlace.id).where(
                SavedPlace.tenant == tenant, SavedPlace.owner_ref == owner_ref
            )
        )
    )
    if ids:
        session.execute(delete(ShareLink).where(ShareLink.place_id.in_(ids)))
        session.execute(delete(SavedPlace).where(SavedPlace.id.in_(ids)))
    return len(ids)


def create_share(
    session: Session, tenant: str, owner_ref: str, place_id: str, expires_in_hours: int
) -> NewShare:
    place = get_place(session, tenant, owner_ref, place_id)
    active = [s for s in list_shares(session, tenant, owner_ref, place_id) if is_live(s)]
    if len(active) >= MAX_SHARES_PER_PLACE:
        raise PlaceLimitReached("too many saved places or share links, delete some first")
    token = secrets.token_urlsafe(32)
    link = ShareLink(
        id=uuid.uuid4().hex,
        place_id=place.id,
        token_hash=_hash(token),
        expires_at=_now() + timedelta(hours=expires_in_hours),
    )
    session.add(link)
    session.flush()
    session.refresh(link)
    return NewShare(link, token)


def list_shares(session: Session, tenant: str, owner_ref: str, place_id: str) -> list[ShareLink]:
    place = get_place(session, tenant, owner_ref, place_id)
    return list(
        session.scalars(
            select(ShareLink).where(ShareLink.place_id == place.id).order_by(ShareLink.created_at)
        )
    )


def revoke_share(
    session: Session, tenant: str, owner_ref: str, place_id: str, share_id: str
) -> None:
    place = get_place(session, tenant, owner_ref, place_id)
    link = session.scalar(
        select(ShareLink).where(ShareLink.id == share_id, ShareLink.place_id == place.id)
    )
    if link is None:
        raise ShareNotFound("no such share link")
    if link.revoked_at is None:
        link.revoked_at = _now()


def is_live(link: ShareLink) -> bool:
    return link.revoked_at is None and _as_utc(link.expires_at) > _now()


def resolve_share(session: Session, token: str) -> tuple[SavedPlace, ShareLink]:
    """The place behind a share token. Unknown, revoked and expired all look the same."""
    link = session.scalar(select(ShareLink).where(ShareLink.token_hash == _hash(token)))
    if link is None or not is_live(link):
        raise ShareNotFound("this link does not exist or is no longer valid")
    place = session.get(SavedPlace, link.place_id)
    if place is None:
        raise ShareNotFound("this link does not exist or is no longer valid")
    return place, link
