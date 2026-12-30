from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import OutboxEventORM, BookingORM
from app.messaging.contracts.base import EventEnvelope
from app.messaging.contracts.booking import (
    BookingCancelledV1,
    BookingConfirmedV1,
    BookingCreatedV1,
    BookingExpiredV1,
)
from app.messaging.topology import (
    EXCHANGE_BOOKING,
    RK_BOOKING_CANCELLED,
    RK_BOOKING_CONFIRMED,
    RK_BOOKING_CREATED,
    RK_BOOKING_EXPIRED,
)


async def create_outbox_event(
    session: AsyncSession,
    *,
    aggregate_type: str,
    aggregate_id: UUID,
    event_type: str,
    routing_key: str,
    payload: dict,
    event_id: UUID | None = None,
) -> OutboxEventORM:
    """Записать событие в outbox в рамках текущей транзакции.

    НЕ коммитит — коммит делает вызывающий сервис.
    Возвращает строку, чтобы relay знал event_id для конверта.
    """
    event = OutboxEventORM(
        id=event_id or uuid4(),
        event_type=event_type,
        routing_key=routing_key,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        payload=payload,
    )
    session.add(event)
    await session.flush()
    return event


async def emit_booking_created(
    session: AsyncSession, booking: BookingORM,
) -> OutboxEventORM:
    payload = BookingCreatedV1(
        booking_id=booking.id,
        user_id=booking.user_id,
        event_id=booking.event_id,
        seat_id=booking.seat_id,
        ticket_type_id=booking.ticket_type_id,
        expires_at=booking.expires_at,
    )
    return await create_outbox_event(
        session,
        aggregate_type="booking",
        aggregate_id=booking.id,
        event_type=RK_BOOKING_CREATED,
        routing_key=RK_BOOKING_CREATED,
        payload=payload.model_dump(mode="json"),
    )


async def emit_booking_confirmed(
    session: AsyncSession, booking: "BookingORM"
) -> OutboxEventORM:
    payload = BookingConfirmedV1(
        booking_id=booking.id,
        user_id=booking.user_id,
        event_id=booking.event_id,
        seat_id=booking.seat_id,
        ticket_type_id=booking.ticket_type_id,
        expires_at=booking.expires_at,
    )
    return await create_outbox_event(
        session,
        aggregate_type="booking",
        aggregate_id=booking.id,
        event_type=RK_BOOKING_CONFIRMED,
        routing_key=RK_BOOKING_CONFIRMED,
        payload=payload.model_dump(mode="json"),
    )


async def emit_booking_cancelled(
    session: AsyncSession, booking: "BookingORM", reason: str | None = None
) -> OutboxEventORM:
    payload = BookingCancelledV1(
        booking_id=booking.id,
        user_id=booking.user_id,
        event_id=booking.event_id,
        seat_id=booking.seat_id,
        ticket_type_id=booking.ticket_type_id,
        expires_at=booking.expires_at,
        reason=reason,
    )
    return await create_outbox_event(
        session,
        aggregate_type="booking",
        aggregate_id=booking.id,
        event_type=RK_BOOKING_CANCELLED,
        routing_key=RK_BOOKING_CANCELLED,
        payload=payload.model_dump(mode="json"),
    )


async def emit_booking_expired(
    session: AsyncSession, booking: "BookingORM"
) -> OutboxEventORM:
    payload = BookingExpiredV1(
        booking_id=booking.id,
        user_id=booking.user_id,
        event_id=booking.event_id,
        seat_id=booking.seat_id,
        ticket_type_id=booking.ticket_type_id,
        expires_at=booking.expires_at,
    )
    return await create_outbox_event(
        session,
        aggregate_type="booking",
        aggregate_id=booking.id,
        event_type=RK_BOOKING_EXPIRED,
        routing_key=RK_BOOKING_EXPIRED,
        payload=payload.model_dump(mode="json"),
    )