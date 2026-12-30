from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class PaymentEventBase(BaseModel):
    model_config = ConfigDict(extra="ignore")

    payment_id: UUID
    booking_id: UUID
    user_id: UUID
    amount: Decimal
    currency: str


class PaymentSucceededV1(PaymentEventBase):
    """payment.payment.succeeded.v1 — подтвердить бронь."""

    paid_at: datetime


class PaymentFailedV1(PaymentEventBase):
    """payment.payment.failed.v1 — освободить место."""

    reason: str
    failed_at: datetime