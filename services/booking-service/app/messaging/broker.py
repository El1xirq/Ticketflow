import asyncio
import logging
from collections.abc import Awaitable, Callable

import aio_pika
from aio_pika import DeliveryMode, ExchangeType, Message
from aio_pika.abc import (
    AbstractChannel,
    AbstractConnection,
    AbstractExchange,
    AbstractIncomingMessage,
)

from app.core.config import settings
from app.messaging import topology

logger = logging.getLogger(__name__)


class RabbitBroker:
    """Единая точка работы с RabbitMQ для всего процесса.

    - connect_robust: соединение само переподключается при обрыве.
    - channel пересоздаётся лениво: после reconnect старый channel закрыт.
    - publisher confirms: publish() завершится только когда брокер подтвердил запись.
    """

    def __init__(self, url: str, prefetch: int = 10):
        self._url = url
        self._prefetch = prefetch
        self._connection: AbstractConnection | None = None
        self._channel: AbstractChannel | None = None
        self._exchanges: dict[str, AbstractExchange] = {}
        self._channel_lock = asyncio.Lock()

    async def connect(self) -> None:
        self._connection = await aio_pika.connect_robust(
            self._url,
            reconnect_interval=5,
            client_properties={"service": "booking-service"},
        )
        self._connection.close_callbacks.add(self._on_connection_closed)
        await self._ensure_channel()

    async def close(self) -> None:
        try:
            if self._channel and not self._channel.is_closed:
                await self._channel.close()
        finally:
            if self._connection and not self._connection.is_closed:
                await self._connection.close()

    def _on_connection_closed(self, _conn, exc) -> None:
        logger.warning("rabbitmq connection closed: %s", exc)
        self._channel = None
        self._exchanges.clear()

    async def _ensure_channel(self) -> AbstractChannel:
        async with self._channel_lock:
            if self._channel is not None and not self._channel.is_closed:
                return self._channel
            assert self._connection is not None
            self._exchanges.clear()
            self._channel = await self._connection.channel(publisher_confirms=True)
            await self._channel.set_qos(prefetch_count=self._prefetch)
            await self._declare_topology()
            logger.info("rabbitmq channel ready")
            return self._channel

    async def get_channel(self) -> AbstractChannel:
        if self._channel is None or self._channel.is_closed:
            return await self._ensure_channel()
        return self._channel

    async def _declare_topology(self) -> None:
        ch = self._channel
        assert ch is not None

        for name in (
            topology.EXCHANGE_BOOKING,
            topology.EXCHANGE_PAYMENT,
            topology.EXCHANGE_CATALOG,
        ):
            self._exchanges[name] = await ch.declare_exchange(
                name, ExchangeType.TOPIC, durable=True
            )

        await self._declare_queue_with_dlq(
            topology.QUEUE_PAYMENT_RESULTS,
            topology.QUEUE_PAYMENT_RESULTS_DLQ,
            topology.EXCHANGE_PAYMENT,
            topology.PAYMENT_RESULT_KEYS,
        )
        await self._declare_queue_with_dlq(
            topology.QUEUE_CATALOG_EVENTS,
            topology.QUEUE_CATALOG_EVENTS_DLQ,
            topology.EXCHANGE_CATALOG,
            topology.CATALOG_EVENT_KEYS,
        )

    async def _declare_queue_with_dlq(
        self,
        queue: str,
        dlq: str,
        exchange: str,
        routing_keys: list[str],
    ) -> None:
        ch = self._channel
        assert ch is not None

        await ch.declare_queue(dlq, durable=True)

        main = await ch.declare_queue(
            queue,
            durable=True,
            arguments={
                "x-dead-letter-exchange": "",
                "x-dead-letter-routing-key": dlq,
            },
        )
        for rk in routing_keys:
            await main.bind(self._exchanges[exchange], routing_key=rk)

    async def publish(
        self,
        routing_key: str,
        body: bytes,
        *,
        exchange: str = topology.EXCHANGE_BOOKING,
    ) -> None:
        ch = await self.get_channel()
        ex = self._exchanges.get(exchange)
        if ex is None:
            ex = await ch.get_exchange(exchange)
            self._exchanges[exchange] = ex

        msg = Message(body=body, delivery_mode=DeliveryMode.PERSISTENT)
        await ex.publish(msg, routing_key=routing_key)

    async def consume(
        self,
        queue: str,
        callback: Callable[[AbstractIncomingMessage], Awaitable[None]],
    ) -> None:
        ch = await self.get_channel()
        q = await ch.get_queue(queue)
        await q.consume(callback, no_ack=False)
        logger.info("consuming queue %s", queue)


broker = RabbitBroker(settings.rabbitmq_url, prefetch=settings.rabbitmq_prefetch)
