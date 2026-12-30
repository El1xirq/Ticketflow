from uuid import UUID

from fastapi import APIRouter, Query

from app.core.enums import TicketStatus
from app.db import SessionDep
from app.schemas.ticket_inventory import TicketAvailabilityResponse
from app.services.ticket_inventory import (
    get_event_availability_serv,
    get_seat_availability_serv,
)


router = APIRouter(
    prefix="/events",
    tags=["Availability"],
)


@router.get("/{event_id}/availability", response_model=list[TicketAvailabilityResponse])
async def get_event_availability_api(
    event_id: UUID,
    session: SessionDep,
    status: TicketStatus | None = None,
    ticket_type_id: UUID | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    """Get event ticket availability."""
    return await get_event_availability_serv(
        session=session,
        event_id=event_id,
        status=status,
        ticket_type_id=ticket_type_id,
        limit=limit,
        offset=offset,
    )


@router.get("/{event_id}/availability/{seat_id}", response_model=TicketAvailabilityResponse)
async def get_seat_availability_api(
    event_id: UUID,
    seat_id: UUID,
    session: SessionDep,
):
    """Get availability of a specific seat."""
    return await get_seat_availability_serv(
        session=session,
        event_id=event_id,
        seat_id=seat_id,
    )