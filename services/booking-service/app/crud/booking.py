from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from uuid import UUID
from datetime import datetime, timedelta, timezone

from app.core.exceptions.domain import ConflictException, NotFoundException, DatabaseException
from app.api.deps import CurrentActor
from app.db import SessionDep, BookingORM, TicketInventory
from app.core.enums import TicketStatus, BookingStatus
from app.core.config import settings
from app.messaging.outbox import emit_booking_expired

async def create_booking(
        session: SessionDep, 
        user: CurrentActor, 
        event_id: UUID, 
        seat_id: UUID, 
        idempotency_key: str
) -> tuple[BookingORM, bool]:
    """Return (booking, created), created=false indicates a duplicate request by idempotency_key"""
    stmt = select(BookingORM).where(BookingORM.user_id==user.user_id, BookingORM.idempotency_key==idempotency_key)
    existing = (await session.execute(stmt)).scalar_one_or_none()
    if existing:
        if existing.event_id != event_id or existing.seat_id != seat_id:
            raise ConflictException("idempotency_key already used for different seat")
        return existing, False

    inventory = (await session.execute(
        select(TicketInventory)
        .where(TicketInventory.event_id==event_id, TicketInventory.seat_id==seat_id)
        .with_for_update())
        ).scalar_one_or_none()
    if not inventory:
        raise NotFoundException("Seat not found")

    existing = (await session.execute(stmt)).scalar_one_or_none()
    if existing:
        if existing.event_id != event_id or existing.seat_id != seat_id:
            raise ConflictException("idempotency_key already used for different seat")
        return existing, False

    if inventory.status != TicketStatus.FREE.value:
        raise ConflictException("Seat already held/sold")

    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.booking_ttl)
    booking = BookingORM(
        user_id=user.user_id, 
        event_id=event_id, 
        seat_id=seat_id, 
        ticket_type_id=inventory.ticket_type_id, 
        idempotency_key=idempotency_key, 
        status=BookingStatus.PENDING_PAYMENT.value, 
        expires_at=expires_at
        )

    session.add(booking)
    await session.flush()

    inventory.booking_id = booking.id
    inventory.status = TicketStatus.HELD.value
    await session.flush()
    return booking, True


async def get_booking_id(
        session: SessionDep,
        booking_id: UUID,
)-> BookingORM:
    """Get booking by id"""
    stmt = select(BookingORM).where(BookingORM.id==booking_id)
    booking = (await session.execute(stmt)).scalar_one_or_none()
    if not booking:
        raise NotFoundException('Booking not found')
    return booking


async def get_bookings(
        session: SessionDep,
        user_id: UUID,
)-> list[BookingORM]:
    """Get all booking by user"""
    stmt = select(BookingORM).where(BookingORM.user_id == user_id).order_by(BookingORM.created_at)
    bookings = (await session.execute(stmt)).scalars().all()
    return list(bookings)


async def confirm_booking(
    session: SessionDep,
    booking_id: UUID,
) -> tuple[BookingORM, bool]:
    """Confirm booking."""
    stmt_booking = (
        select(BookingORM)
        .where(BookingORM.id == booking_id)
        .with_for_update()
    )

    booking = (
        await session.execute(stmt_booking)
    ).scalar_one_or_none()

    if booking is None:
        raise NotFoundException("Booking not found")

    if booking.status == BookingStatus.CONFIRMED.value:
        return booking, False

    if booking.status != BookingStatus.PENDING_PAYMENT.value:
        raise ConflictException(
            f"Cannot confirm booking with status: {booking.status}"
        )

    if booking.expires_at <= datetime.now(timezone.utc):
        raise ConflictException("Booking expired")

    stmt_inventory = (
        select(TicketInventory)
        .where(TicketInventory.booking_id == booking_id)
        .with_for_update()
    )

    inventory = (
        await session.execute(stmt_inventory)
    ).scalar_one_or_none()

    if inventory is None:
        raise NotFoundException("Inventory not found")

    if inventory.status != TicketStatus.HELD.value:
        raise ConflictException(
            f"Cannot confirm inventory with status: {inventory.status}"
        )

    booking.status = BookingStatus.CONFIRMED.value
    inventory.status = TicketStatus.SOLD.value

    await session.flush()
    await session.refresh(booking)
    return booking, True


async def cancel_booking(
        session: SessionDep,
        booking_id: UUID,
)-> BookingORM:
    """Cancel booking by id"""
    stmt_booking = select(BookingORM).where(BookingORM.id==booking_id).with_for_update()
    booking = (await session.execute(stmt_booking)).scalar_one_or_none()
    if not booking:
        raise NotFoundException('Booking not found')

    if booking.status == BookingStatus.CANCELLED.value:
        return booking, False

    if booking.status != BookingStatus.PENDING_PAYMENT.value:
        raise ConflictException('Booking status not pending')
    
    stmt_inventory = select(TicketInventory).where(TicketInventory.booking_id == booking_id).with_for_update()
    inventory = (await session.execute(stmt_inventory)).scalar_one_or_none()
    if not inventory:
        raise NotFoundException('Inventory not found')

    booking.status = BookingStatus.CANCELLED.value
    inventory.status = TicketStatus.FREE.value
    inventory.booking_id = None

    await session.flush()
    await session.refresh(booking)
    return booking, True


async def expire_pending_bookings(session) -> list[BookingORM]:
    now = datetime.now(timezone.utc)
    expired = (await session.execute(
        select(BookingORM)
        .where(
            BookingORM.status == BookingStatus.PENDING_PAYMENT.value,
            BookingORM.expires_at <= now, 
        )
        .with_for_update(skip_locked=True)
    )).scalars().all()

    result = []
    for booking in expired:
        inventory = (await session.execute(
            select(TicketInventory)
            .where(TicketInventory.booking_id == booking.id)
            .with_for_update()
        )).scalar_one_or_none()
        booking.status = BookingStatus.EXPIRED.value
        if inventory:
            inventory.status = TicketStatus.FREE.value
            inventory.booking_id = None
    await session.flush()
    return expired


async def fail_booking(session, booking_id: UUID, reason: str) -> tuple[BookingORM, bool]:
    booking = await session.scalar(select(BookingORM).where(BookingORM.id == booking_id).with_for_update())
    if booking is None:
        raise NotFoundException("Booking not found")
    if booking.status == BookingStatus.CANCELLED.value:
        return booking, False
    if booking.status != BookingStatus.PENDING_PAYMENT.value:
        raise ConflictException("Booking status not pending")
    inventory = await session.scalar(
        select(TicketInventory).where(TicketInventory.booking_id == booking_id).with_for_update()
    )
    booking.status = BookingStatus.CANCELLED.value
    if inventory:
        inventory.status = TicketStatus.FREE.value
        inventory.booking_id = None
    await session.flush()
    return booking, True


async def cancel_bookings_for_event(session, event_id: UUID, reason: str) -> list[BookingORM]:
    bookings = (await session.execute(
        select(BookingORM)
        .where(BookingORM.event_id == event_id,
               BookingORM.status == BookingStatus.PENDING_PAYMENT.value)
        .with_for_update()
    )).scalars().all()
    for b in bookings:
        inv = await session.scalar(
            select(TicketInventory).where(TicketInventory.booking_id == b.id).with_for_update()
        )
        b.status = BookingStatus.CANCELLED.value
        if inv:
            inv.status = TicketStatus.FREE.value
            inv.booking_id = None
    await session.flush()
    return bookings