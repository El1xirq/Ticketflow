import asyncio
import logging
from collections.abc import Awaitable, Callable

from aio_pika.abc import AbstractIncomingMessage
from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db import InboxMessageORM, session_local
from app.messaging.broker import broker
from app.messaging.contracts.base import EventEnvelope
from app.messaging.contracts.registry import (
    HANDLERS,
    InvalidPayloadError,
    UnknownEventTypeError,
    parse_inbound,
)

logger = logging.getLogger(__name__)

CONSUMER_NAME = "booking-service"


class ConsumerBase:
    """Базовый consumer: читает очередь, дедуплицирует через inbox,
    вызывает handler и делает ack/nack."""

    def __init__(self, queue: str):
        self.queue = queue

    async def handle_message(self, message: AbstractIncomingMessage) -> None:
        try:
            envelope = EventEnvelope.decode(message.body)
        except Exception:
            logger.exception("cannot decode envelope, message -> DLQ")
            await message.reject(requeue=False)
            return

        logger.info(
            "received event_id=%s type=%s", envelope.event_id, envelope.event_type
        )

        handler: Callable[[EventEnvelope, AsyncSession], Awaitable[None]] | None = (
            HANDLERS.get(envelope.event_type)
        )
        if handler is None:
            logger.error("unknown event_type=%s -> DLQ", envelope.event_type)
            await message.reject(requeue=False)
            return

        try:
            async with session_local.begin() as session:
                result = await session.execute(
                    insert(InboxMessageORM)
                    .values(
                        consumer_name=CONSUMER_NAME,
                        event_id=envelope.event_id,
                        event_type=envelope.event_type,
                    )
                    .on_conflict_do_nothing(
                        constraint="uq_inbox_consumer_event"
                    )
                )
                if result.rowcount == 0:
                    logger.info(
                        "duplicate event_id=%s, skip", envelope.event_id
                    )
                    await message.ack()
                    return

                event = parse_inbound(envelope)
                await handler(event, session, envelope)

            await message.ack()
            logger.info("event_id=%s processed", envelope.event_id)

        except (UnknownEventTypeError, InvalidPayloadError) as exc:
            logger.error("bad message event_id=%s: %s -> DLQ", envelope.event_id, exc)
            await message.reject(requeue=False)
        except Exception:
            logger.exception("handler failed event_id=%s -> DLQ", envelope.event_id)
            await message.reject(requeue=False)

    async def run(self) -> None:
        await broker.consume(self.queue, self.handle_message)
        logger.info("consumer started on queue=%s", self.queue)
        await asyncio.Future()