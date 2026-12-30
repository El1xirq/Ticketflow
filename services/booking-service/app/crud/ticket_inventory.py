from uuid import UUID

from sqlalchemy import select

from app.core.enums import TicketStatus
from app.core.exceptions.domain import NotFoundException
from app.db import SessionDep, TicketInventory


async def get_event_availability(
    session: SessionDep,
    event_id: UUID,
    status: TicketStatus | None = None,
    ticket_type_id: UUID | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[TicketInventory]:
    stmt = (
        select(TicketInventory)
        .where(TicketInventory.event_id == event_id)
        .order_by(TicketInventory.seat_id)
        .limit(limit)
        .offset(offset)
    )

    if status is not None:
        stmt = stmt.where(TicketInventory.status == status.value)

    if ticket_type_id is not None:
        stmt = stmt.where(
            TicketInventory.ticket_type_id == ticket_type_id
        )

    inventories = (await session.execute(stmt)).scalars().all()

    return list(inventories)


async def get_seat_availability(
    session: SessionDep,
    event_id: UUID,
    seat_id: UUID,
) -> TicketInventory:
    stmt = select(TicketInventory).where(
        TicketInventory.event_id == event_id,
        TicketInventory.seat_id == seat_id,
    )

    inventory = (await session.execute(stmt)).scalar_one_or_none()

    if inventory is None:
        raise NotFoundException("Seat not found")

    return inventory


async def create_inventory_for_event(session, *, event_id: UUID, seats: list) -> int:
    rows = [
        TicketInventory(
            event_id=event_id,
            seat_id=s.seat_id,
            ticket_type_id=s.ticket_type_id,
            status=TicketStatus.FREE.value,
        )
        for s in seats
    ]
    session.add_all(rows)
    await session.flush()
    return len(rows)