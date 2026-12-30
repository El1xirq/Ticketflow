from datetime import datetime, timezone
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


class EventEnvelope(BaseModel):
    """Общий конверт для всех сообщений."""

    event_id: UUID = Field(default_factory=uuid4)
    event_type: str
    version: int = 1
    occurred_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    producer: str = "booking-service"
    payload: dict

    def encode(self) -> bytes:
        return self.model_dump_json().encode("utf-8")

    @classmethod
    def decode(cls, body: bytes) -> "EventEnvelope":
        return cls.model_validate_json(body)


def to_envelope(event_type: str, payload: BaseModel) -> EventEnvelope:
    return EventEnvelope(
        event_type=event_type,
        payload=payload.model_dump(mode="json"),
    )