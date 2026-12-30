# app/messaging/contracts/registry.py
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, ValidationError

from app.messaging.contracts.base import EventEnvelope
from app.messaging.contracts.booking import (
    BookingCancelledV1,
    BookingConfirmedV1,
    BookingCreatedV1,
    BookingExpiredV1,
)
from app.messaging.contracts.catalog import (
    CatalogEventCancelledV1,
    CatalogEventPublishedV1,
)
from app.messaging.contracts.payment import (
    PaymentFailedV1,
    PaymentSucceededV1,
    ProcessPaymentCommandV1,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from sqlalchemy.ext.asyncio import AsyncSession

    Handler = Callable[[BaseModel, AsyncSession, EventEnvelope], Awaitable[None]]


class UnknownEventTypeError(Exception):
    """event_type нет в реестре — сообщение уезжает в DLQ."""


class InvalidPayloadError(Exception):
    """event_type известен, но payload не валиден под модель."""



INBOUND_MODELS: dict[str, type[BaseModel]] = {
    "catalog.event.published.v1": CatalogEventPublishedV1,
    "catalog.event.cancelled.v1": CatalogEventCancelledV1,
    "payment.payment.succeeded.v1": PaymentSucceededV1,
    "payment.payment.failed.v1": PaymentFailedV1,
}


OUTBOUND_MODELS: dict[str, type[BaseModel]] = {
    "booking.booking.created.v1": BookingCreatedV1,
    "booking.booking.confirmed.v1": BookingConfirmedV1,
    "booking.booking.cancelled.v1": BookingCancelledV1,
    "booking.booking.expired.v1": BookingExpiredV1,
    "payment.command.process.v1": ProcessPaymentCommandV1,
}


HANDLERS: dict[str, Handler] = {}


def register(event_type: str):
    """Декоратор регистрации consumer-handler'а.

    @register("payment.payment.succeeded.v1")
    async def on_payment_succeeded(event: PaymentSucceededV1, session) -> None:
        ...
    """
    def decorator(fn: Handler) -> Handler:
        if event_type in HANDLERS:
            raise ValueError(f"Handler for {event_type!r} already registered")
        if event_type not in INBOUND_MODELS:
            raise ValueError(f"Unknown inbound event_type {event_type!r}")
        HANDLERS[event_type] = fn
        return fn
    return decorator


def parse_inbound(envelope: EventEnvelope) -> BaseModel:
    """Распарсить payload конверта в конкретную модель по event_type."""
    model = INBOUND_MODELS.get(envelope.event_type)
    if model is None:
        raise UnknownEventTypeError(envelope.event_type)
    try:
        return model.model_validate(envelope.payload)
    except ValidationError as exc:
        raise InvalidPayloadError(
            f"{envelope.event_type}: {exc}"
        ) from exc


def build_outbound(event: BaseModel) -> dict[str, Any]:
    """Превратить исходящую модель в payload для конверта/outbox."""
    event_type = getattr(event, "event_type", None)
    if event_type is None or event_type not in OUTBOUND_MODELS:
        raise UnknownEventTypeError(type(event).__name__)
    if not isinstance(event, OUTBOUND_MODELS[event_type]):
        raise InvalidPayloadError(
            f"{type(event).__name__} is not registered as {event_type}"
        )
    return event.model_dump(mode="json")


async def dispatch_inbound(envelope: EventEnvelope, session: AsyncSession) -> None:
    """Найти handler по event_type, распарсить payload и вызвать handler."""
    handler = HANDLERS.get(envelope.event_type)
    if handler is None:
        raise UnknownEventTypeError(
            f"no handler for {envelope.event_type!r}"
        )
    event = parse_inbound(envelope)
    await handler(event, session)