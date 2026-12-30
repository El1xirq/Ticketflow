import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.booking import expire_pending_bookings
from app.db import session_local
from app.messaging.outbox import emit_booking_expired
from app.workers.celery_app import celery

logger = logging.getLogger(__name__)


async def _expire(session: AsyncSession) -> int:
    async with session.begin():
        expired = await expire_pending_bookings(session)
        for booking in expired:
            await emit_booking_expired(session, booking)
    return len(expired)


@celery.task(name="booking.expire_pending")
def expire_pending_booking_task() -> int:
    async def run() -> int:
        async with session_local() as session:
            return await _expire(session)

    count = asyncio.run(run())
    logger.info("expired %d bookings", count)
    return count