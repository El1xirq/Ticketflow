import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.messaging.contracts.base import EventEnvelope
from app.messaging.contracts.payment import PaymentFailedV1, PaymentSucceededV1
from app.messaging.contracts.registry import parse_inbound, register
from app.messaging.topology import RK_PAYMENT_FAILED, RK_PAYMENT_SUCCEEDED
from app.crud.booking import confirm_booking, fail_booking
from app.messaging.outbox import emit_booking_confirmed, emit_booking_cancelled

logger = logging.getLogger(__name__)
CONSUMER_NAME = "booking-payment-consumer"


@register(RK_PAYMENT_SUCCEEDED)
async def handle_payment_succeeded(envelope: EventEnvelope, session: AsyncSession) -> None:
    event: PaymentSucceededV1 = parse_inbound(envelope)
    booking, changed = await confirm_booking(session, event.booking_id)
    if changed:
        await emit_booking_confirmed(session, booking)



@register(RK_PAYMENT_FAILED)
async def handle_payment_failed(envelope: EventEnvelope, session: AsyncSession) -> None:
    event: PaymentFailedV1 = parse_inbound(envelope)
    booking, changed = await fail_booking(session, event.booking_id, reason=event.reason)
    if changed:
        await emit_booking_cancelled(session, booking, reason="payment_failed")