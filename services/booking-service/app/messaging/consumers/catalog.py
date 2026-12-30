import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.ticket_inventory import create_inventory_for_event
from app.messaging.contracts.base import EventEnvelope
from app.messaging.contracts.catalog import (
    CatalogEventCancelledV1,
    CatalogEventPublishedV1,
)
from app.messaging.contracts.registry import register
from app.messaging.topology import RK_CATALOG_CANCELLED, RK_CATALOG_PUBLISHED

logger = logging.getLogger(__name__)


@register(RK_CATALOG_PUBLISHED)
async def handle_event_published(
    event: CatalogEventPublishedV1, session: AsyncSession, envelope: EventEnvelope
) -> None:
    """Создаём ticket_inventory для всех мест события со status=free."""
    count = await create_inventory_for_event(
        session,
        event_id=event.event_id,
        seats=event.seats,
    )
    logger.info("created %d inventory rows for event_id=%s", count, event.event_id)


@register(RK_CATALOG_CANCELLED)
async def handle_event_cancelled(
    event: CatalogEventCancelledV1, session: AsyncSession, envelope: EventEnvelope
) -> None:
    """Событие отменено: отменяем все pending брони этого события, освобождаем места,
    и emитим booking.cancelled для каждой — чтобы Notification разослал письма."""
    from app.crud.booking import cancel_bookings_for_event
    from app.messaging.outbox import emit_booking_cancelled

    bookings = await cancel_bookings_for_event(session, event.event_id, reason="event_cancelled")
    for booking in bookings:
        await emit_booking_cancelled(session, booking, reason="event_cancelled")
    logger.info("cancelled %d bookings for event_id=%s", len(bookings), event.event_id)