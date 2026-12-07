from enum import Enum

class BookingStatus(str, Enum):
    PENDING_PAYMENT = "pending_payment"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class TicketStatus(str, Enum):
    FREE = "free"
    HELD = "held"
    SOLD = "sold"


class UserRole(str, Enum):
    CUSTOMER = 'customer'
    ORGANIZER = 'organizer'
    ADMIN = 'admin'