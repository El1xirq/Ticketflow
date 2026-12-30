from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.core.enums import TicketStatus


class TicketAvailabilityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    event_id: UUID
    ticket_type_id: UUID
    seat_id: UUID
    status: TicketStatus
    updated_at: datetime