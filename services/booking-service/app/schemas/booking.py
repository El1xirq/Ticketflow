from pydantic import BaseModel, ConfigDict

from uuid import UUID
from datetime import datetime

from app.core.enums import BookingStatus

class BookingCreate(BaseModel):
    event_id: UUID
    seat_id: UUID


class BookingResponse(BaseModel):
    id: UUID
    user_id: UUID
    event_id: UUID
    ticket_type_id: UUID
    seat_id: UUID
    status: BookingStatus
    expires_at: datetime
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)