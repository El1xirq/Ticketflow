import asyncio
import logging
import signal
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db import OutboxEventORM, session_local
from app.messaging.broker import broker
from app.messaging.contracts.base import EventEnvelope

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 10
BATCH_SIZE = 100
BASE_DELAY_SECONDS = 2
MAX_DELAY_SECONDS = 300
IDLE_SLEEP_SECONDS = 0.5
ERROR_SLEEP_SECONDS = 2.0


async def process_outbox_batch(session: AsyncSession) -> int:
    now = datetime.now(timezone.utc)
    stmt = (
        select(OutboxEventORM)
        .where(
            OutboxEventORM.published_at.is_(None),
            OutboxEventORM.attempts < MAX_ATTEMPTS,
            or_(
                OutboxEventORM.next_attempt_at.is_(None),
                OutboxEventORM.next_attempt_at <= now,
            ),
        )
        .order_by(OutboxEventORM.created_at)
        .limit(BATCH_SIZE)
        .with_for_update(skip_locked=True)
    )
    events = (await session.execute(stmt)).scalars().all()
    if not events:
        return 0

    for event in events:
        envelope = EventEnvelope(
            event_id=event.id,
            event_type=event.event_type,
            occurred_at=event.created_at,
            payload=event.payload,
        )
        try:
            await broker.publish(
                routing_key=event.routing_key,
                body=envelope.encode(),
            )
            event.published_at = datetime.now(timezone.utc)
            event.last_error = None
            event.next_attempt_at = None
        except Exception as exc:
            event.attempts += 1
            event.last_error = str(exc)[:1000]
            if event.attempts >= MAX_ATTEMPTS:
                logger.error(
                    "Outbox event %s permanently failed after %d attempts: %s",
                    event.id, event.attempts, exc,
                )
            else:
                delay = min(BASE_DELAY_SECONDS ** event.attempts, MAX_DELAY_SECONDS)
                event.next_attempt_at = datetime.now(timezone.utc) + timedelta(seconds=delay)
                logger.warning(
                    "Outbox event %s publish failed (attempt %d), retry in %ds: %s",
                    event.id, event.attempts, delay, exc,
                )

    return len(events)


async def outbox_worker_loop(stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        try:
            async with session_local.begin() as session:
                processed = await process_outbox_batch(session)
            if processed < BATCH_SIZE:
                await asyncio.sleep(IDLE_SLEEP_SECONDS)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Outbox worker loop error")
            await asyncio.sleep(ERROR_SLEEP_SECONDS)


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    await broker.connect()
    logger.info("Outbox relay started")

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop_event.set)

    try:
        await outbox_worker_loop(stop_event)
    finally:
        await broker.close()
        logger.info("Outbox relay stopped")


if __name__ == "__main__":
    asyncio.run(main())