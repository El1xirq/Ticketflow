from uuid import UUID

from app.core.enums import TicketStatus
from app.crud.ticket_inventory import (
    get_event_availability,
    get_seat_availability,
)
from app.db import SessionDep, TicketInventory


async def get_event_availability_serv(
    session: SessionDep,
    event_id: UUID,
    status: TicketStatus | None = None,
    ticket_type_id: UUID | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[TicketInventory]:
    return await get_event_availability(
        session=session,
        event_id=event_id,
        status=status,
        ticket_type_id=ticket_type_id,
        limit=limit,
        offset=offset,
    )


async def get_seat_availability_serv(
    session: SessionDep,
    event_id: UUID,
    seat_id: UUID,
) -> TicketInventory:
    return await get_seat_availability(
        session=session,
        event_id=event_id,
        seat_id=seat_id,
    )