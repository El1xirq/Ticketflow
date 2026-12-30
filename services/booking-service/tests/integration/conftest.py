import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
import jwt
import pytest

from uuid import UUID, uuid4
from datetime import datetime, timezone, timedelta

from app.core.enums import TicketStatus, BookingStatus
from app.db import TicketInventory, BookingORM
from app.core import security


@pytest_asyncio.fixture
async def inventory_factory(
    session: AsyncSession,
):
    async def create_inventory(
        *,
        event_id: UUID | None = None,
        ticket_type_id: UUID | None = None,
        seat_id: UUID | None = None,
        status: TicketStatus = TicketStatus.FREE,
    ) -> TicketInventory:
        inventory = TicketInventory(
            event_id=event_id or uuid4(),
            ticket_type_id=ticket_type_id or uuid4(),
            seat_id=seat_id or uuid4(),
            status=status.value,
        )

        session.add(inventory)

        await session.commit()
        await session.refresh(inventory)

        return inventory

    return create_inventory


@pytest_asyncio.fixture
async def pending_booking_factory(
    session: AsyncSession,
):
    async def create_pending_booking(
        *,
        user_id: UUID | None = None,
        event_id: UUID | None = None,
        ticket_type_id: UUID | None = None,
        seat_id: UUID | None = None,
        idempotency_key: str | None = None,
        expires_at: datetime | None = None,
    ) -> tuple[BookingORM, TicketInventory]:
        booking_user_id = user_id or uuid4()
        booking_event_id = event_id or uuid4()
        booking_ticket_type_id = ticket_type_id or uuid4()
        booking_seat_id = seat_id or uuid4()

        booking = BookingORM(
            user_id=booking_user_id,
            event_id=booking_event_id,
            ticket_type_id=booking_ticket_type_id,
            seat_id=booking_seat_id,
            idempotency_key=idempotency_key or str(uuid4()),
            status=BookingStatus.PENDING_PAYMENT.value,
            expires_at=expires_at
            or datetime.now(timezone.utc) + timedelta(minutes=15),
        )

        session.add(booking)
        await session.flush()

        inventory = TicketInventory(
            event_id=booking_event_id,
            ticket_type_id=booking_ticket_type_id,
            seat_id=booking_seat_id,
            status=TicketStatus.HELD.value,
            booking_id=booking.id,
        )

        session.add(inventory)

        await session.commit()
        await session.refresh(booking)
        await session.refresh(inventory)

        return booking, inventory

    return create_pending_booking


@pytest.fixture(scope="session")
def test_jwt_keys(tmp_path_factory):
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )

    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )

    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )

    public_key_path = tmp_path_factory.mktemp("jwt-keys") / "public.pem"
    public_key_path.write_bytes(public_pem)

    return {
        "private_key": private_pem,
        "public_key": public_pem.decode("utf-8"),
    }



@pytest.fixture(autouse=True)
def configure_test_public_key(test_jwt_keys, monkeypatch):
    public_key = test_jwt_keys["public_key"]
    if isinstance(public_key, bytes):
        public_key = public_key.decode("utf-8")

    monkeypatch.setattr(
        security,
        "_cached_key_data",
        {
            "public_key": public_key,
            "algorithm": "RS256",
        },
    )


@pytest.fixture
def make_access_token(test_jwt_keys):
    def make_token(roles):
        now = datetime.now(timezone.utc)
        user_id = uuid4()
        
        return jwt.encode(
            {
                "sub": str(user_id),
                "roles": roles,
                "type": "access",
                "exp": now + timedelta(minutes=5),
            },
            test_jwt_keys["private_key"],
            algorithm="RS256",
        )

    return make_token


@pytest.fixture
def customer_headers(make_access_token):
    token = make_access_token(['customer'])
    return {'Authorization': f'Bearer {token}'}


@pytest.fixture
def customer_headers_idem_key(make_access_token):
    token = make_access_token(['customer'])
    return {
        'Authorization': f'Bearer {token}',
        "Idempotency-Key": str(uuid4()),
        }


@pytest.fixture
def admin_headers(make_access_token):
    token = make_access_token(['admin'])
    return {'Authorization': f'Bearer {token}'}
