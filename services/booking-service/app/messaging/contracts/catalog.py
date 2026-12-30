from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CatalogSeatV1(BaseModel):
    model_config = ConfigDict(extra="ignore")

    seat_id: UUID
    seat_label: str
    row: str | None = None
    section: str | None = None
    ticket_type_id: UUID


class EventPublishedV1(BaseModel):
    """catalog.event.published.v1 — создать inventory мест."""

    model_config = ConfigDict(extra="ignore")

    event_id: UUID
    title: str
    starts_at: datetime
    published_at: datetime
    seats: list[CatalogSeatV1] = Field(default_factory=list)


class EventCancelledV1(BaseModel):
    """catalog.event.cancelled.v1 — отменить брони события."""

    model_config = ConfigDict(extra="ignore")

    event_id: UUID
    cancelled_at: datetime
    reason: str | None = None