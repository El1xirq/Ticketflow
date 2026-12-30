from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class BookingEventBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    booking_id: UUID
    user_id: UUID
    event_id: UUID
    seat_id: UUID
    ticket_type_id: UUID
    expires_at: datetime


class BookingCreatedV1(BookingEventBase):
    """booking.booking.created.v1 — запускает оплату."""

    status: str = "pending_payment"


class BookingConfirmedV1(BookingEventBase):
    """booking.booking.confirmed.v1 — место продано."""

    status: str = "confirmed"


class BookingCancelledV1(BookingEventBase):
    """booking.booking.cancelled.v1 — отмена пользователем."""

    status: str = "cancelled"
    reason: str | None = None


class BookingExpiredV1(BookingEventBase):
    """booking.booking.expired.v1 — истёк срок оплаты."""

    status: str = "expired"