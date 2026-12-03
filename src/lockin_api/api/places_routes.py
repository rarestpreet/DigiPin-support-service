"""Saved places and share links. Needs DATABASE_URL, otherwise every route answers PLACES_DISABLED.

The business sends its own opaque user reference in the X-Owner-Ref header (a header, not the
URL, so it never reaches access logs). Nothing here identifies a person.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy.orm import Session

from lockin_api.api.routes import ERRORS, _map, require_key
from lockin_api.api.security import RateLimited, SlidingWindowLimiter
from lockin_api.core.errors import PlacesDisabled
from lockin_api.schemas.models import (
    ErasedOut,
    ErrorOut,
    PlaceCreate,
    PlaceOut,
    PlaceUpdate,
    ShareCreate,
    ShareCreatedOut,
    SharedPlaceOut,
    ShareOut,
)
from lockin_api.services import digipin_service, places_service
from lockin_api.storage.models import SavedPlace, ShareLink

PREFIX = "/api/v1"
SHARED_LOOKUPS_PER_MINUTE = 120

places = APIRouter(
    prefix=f"{PREFIX}/places",
    tags=["saved places"],
    dependencies=[Depends(require_key)],
    responses=ERRORS,
)
shared = APIRouter(prefix=f"{PREFIX}/shared", tags=["saved places"])


def get_session(request: Request) -> Iterator[Session]:
    db = request.app.state.db
    if db is None:
        raise PlacesDisabled("saved places are not enabled on this server (no DATABASE_URL)")
    with db.session() as session:
        yield session


Db = Annotated[Session, Depends(get_session)]


def tenant_of(request: Request) -> str:
    return getattr(request.state, "api_key_name", "dev")  # "dev" only when auth is switched off


OwnerRef = Annotated[
    str,
    Header(alias="X-Owner-Ref", min_length=1, max_length=128, description="your opaque user id"),
]
Tenant = Annotated[str, Depends(tenant_of)]


def _place_out(place: SavedPlace) -> PlaceOut:
    point = digipin_service.decode_point(place.digipin)
    return PlaceOut(
        id=place.id,
        label=place.label,
        notes=place.notes,
        digipin=place.digipin,
        formatted=point.formatted,
        latitude=place.latitude,
        longitude=place.longitude,
        map=_map(point.map),
        created_at=place.created_at,
        updated_at=place.updated_at,
    )


def _share_out(link: ShareLink) -> ShareOut:
    revoked = link.revoked_at is not None
    return ShareOut(
        id=link.id,
        created_at=link.created_at,
        expires_at=link.expires_at,
        revoked=revoked,
        active=places_service.is_live(link),
    )


@places.post("", response_model=PlaceOut, status_code=201)
def create(body: PlaceCreate, session: Db, tenant: Tenant, owner: OwnerRef) -> PlaceOut:
    """Save a named place. `consent` must be true."""
    place = places_service.create_place(
        session, tenant, owner, body.label, body.notes, body.digipin, body.latitude, body.longitude
    )
    return _place_out(place)


@places.get("", response_model=list[PlaceOut])
def list_all(session: Db, tenant: Tenant, owner: OwnerRef) -> list[PlaceOut]:
    """Everything stored for this owner (also serves as the data export)."""
    return [_place_out(p) for p in places_service.list_places(session, tenant, owner)]


@places.delete("", response_model=ErasedOut)
def erase_all(session: Db, tenant: Tenant, owner: OwnerRef) -> ErasedOut:
    """Delete every place and share link for this owner (erasure on request)."""
    return ErasedOut(deleted=places_service.erase_owner(session, tenant, owner))


@places.get("/{place_id}", response_model=PlaceOut)
def read(place_id: str, session: Db, tenant: Tenant, owner: OwnerRef) -> PlaceOut:
    return _place_out(places_service.get_place(session, tenant, owner, place_id))


@places.patch("/{place_id}", response_model=PlaceOut)
def update(
    place_id: str, body: PlaceUpdate, session: Db, tenant: Tenant, owner: OwnerRef
) -> PlaceOut:
    """Change the label, notes or pin. Only the fields you send change."""
    fields = body.model_dump(exclude_unset=True)
    return _place_out(places_service.update_place(session, tenant, owner, place_id, fields))


@places.delete("/{place_id}", status_code=204)
def remove(place_id: str, session: Db, tenant: Tenant, owner: OwnerRef) -> Response:
    places_service.delete_place(session, tenant, owner, place_id)
    return Response(status_code=204)


@places.post("/{place_id}/shares", response_model=ShareCreatedOut, status_code=201)
def share(
    place_id: str, body: ShareCreate, session: Db, tenant: Tenant, owner: OwnerRef
) -> ShareCreatedOut:
    """Make a read-only link for a rider. The token is shown once."""
    created = places_service.create_share(session, tenant, owner, place_id, body.expires_in_hours)
    return ShareCreatedOut(
        **_share_out(created.link).model_dump(),
        token=created.token,
        path=f"{PREFIX}/shared/{created.token}",
    )


@places.get("/{place_id}/shares", response_model=list[ShareOut])
def shares(place_id: str, session: Db, tenant: Tenant, owner: OwnerRef) -> list[ShareOut]:
    return [_share_out(s) for s in places_service.list_shares(session, tenant, owner, place_id)]


@places.delete("/{place_id}/shares/{share_id}", status_code=204)
def revoke(place_id: str, share_id: str, session: Db, tenant: Tenant, owner: OwnerRef) -> Response:
    places_service.revoke_share(session, tenant, owner, place_id, share_id)
    return Response(status_code=204)


@shared.get(
    "/{token}",
    response_model=SharedPlaceOut,
    responses={404: {"model": ErrorOut}, 429: {"model": ErrorOut}},
)
def read_shared(token: str, request: Request, session: Db) -> SharedPlaceOut:
    """What a rider sees: the place, never the owner. No API key, the token is the credential."""
    limiter: SlidingWindowLimiter = request.app.state.shared_limiter
    _, retry_after = limiter.hit("shared", SHARED_LOOKUPS_PER_MINUTE)
    if retry_after is not None:
        raise RateLimited("too many link lookups, retry shortly", retry_after)
    place, link = places_service.resolve_share(session, token)
    point = digipin_service.decode_point(place.digipin)
    return SharedPlaceOut(
        label=place.label,
        notes=place.notes,
        digipin=place.digipin,
        formatted=point.formatted,
        latitude=place.latitude,
        longitude=place.longitude,
        map=_map(point.map),
        expires_at=link.expires_at,
    )
