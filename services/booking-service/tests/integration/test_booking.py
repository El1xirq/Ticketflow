import asyncio
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import BookingStatus, TicketStatus
from app.core.exceptions.domain import ConflictException, NotFoundException
from app.crud.booking import confirm_booking, expire_pending_bookings
from app.db import BookingORM


async def test_create_booking(
    client: AsyncClient,
    session: AsyncSession,
    inventory_factory,
    customer_headers_idem_key,
):
    """POST /v1/bookings создаёт бронь."""

    inventory = await inventory_factory()

    response = await client.post(
        "/v1/bookings",
        headers=customer_headers_idem_key,
        json={
            "event_id": str(inventory.event_id),
            "seat_id": str(inventory.seat_id),
        },
    )

    assert response.status_code == 201, response.text

    body = response.json()

    assert body["event_id"] == str(inventory.event_id)
    assert body["seat_id"] == str(inventory.seat_id)
    assert body["ticket_type_id"] == str(inventory.ticket_type_id)
    assert body["status"] == BookingStatus.PENDING_PAYMENT.value

    booking = await session.get(
        BookingORM,
        UUID(body["id"]),
    )

    assert booking is not None
    assert str(booking.idempotency_key) == str(
        customer_headers_idem_key["Idempotency-Key"]
    )

    await session.refresh(inventory)

    assert inventory.status == TicketStatus.HELD.value
    assert inventory.booking_id == booking.id


async def test_create_booking_without_idempotency_key_returns_422(
    client: AsyncClient,
    inventory_factory,
    customer_headers,
):
    """Idempotency-Key обязателен."""

    inventory = await inventory_factory()

    response = await client.post(
        "/v1/bookings",
        headers=customer_headers,
        json={
            "event_id": str(inventory.event_id),
            "seat_id": str(inventory.seat_id),
        },
    )

    assert response.status_code == 422, response.text


async def test_create_booking_with_invalid_idempotency_key_returns_422(
    client: AsyncClient,
    inventory_factory,
    customer_headers_idem_key,
):
    """Idempotency-Key должен быть UUID."""

    inventory = await inventory_factory()

    headers = {
        **customer_headers_idem_key,
        "Idempotency-Key": "not-a-uuid",
    }

    response = await client.post(
        "/v1/bookings",
        headers=headers,
        json={
            "event_id": str(inventory.event_id),
            "seat_id": str(inventory.seat_id),
        },
    )

    assert response.status_code == 422, response.text


async def test_create_booking_seat_not_found(
    client: AsyncClient,
    customer_headers_idem_key,
):
    """Бронирование несуществующего места возвращает 404."""

    response = await client.post(
        "/v1/bookings",
        headers=customer_headers_idem_key,
        json={
            "event_id": str(uuid4()),
            "seat_id": str(uuid4()),
        },
    )

    assert response.status_code == 404, response.text


async def test_same_idempotency_key_returns_same_booking(
    client: AsyncClient,
    session: AsyncSession,
    inventory_factory,
    customer_headers_idem_key,
):
    """Повтор одного запроса возвращает существующую бронь."""

    inventory = await inventory_factory()

    first_response = await client.post(
        "/v1/bookings",
        headers=customer_headers_idem_key,
        json={
            "event_id": str(inventory.event_id),
            "seat_id": str(inventory.seat_id),
        },
    )

    second_response = await client.post(
        "/v1/bookings",
        headers=customer_headers_idem_key,
        json={
            "event_id": str(inventory.event_id),
            "seat_id": str(inventory.seat_id),
        },
    )

    assert first_response.status_code == 201, first_response.text
    assert second_response.status_code == 201, second_response.text

    assert first_response.json()["id"] == second_response.json()["id"]

    booking_count = await session.scalar(
        select(func.count(BookingORM.id))
    )

    assert booking_count == 1


async def test_same_idempotency_key_for_different_seat_returns_409(
    client: AsyncClient,
    session: AsyncSession,
    inventory_factory,
    customer_headers_idem_key,
):
    """Один ключ нельзя использовать для разных мест."""

    first_inventory = await inventory_factory()
    second_inventory = await inventory_factory()

    first_response = await client.post(
        "/v1/bookings",
        headers=customer_headers_idem_key,
        json={
            "event_id": str(first_inventory.event_id),
            "seat_id": str(first_inventory.seat_id),
        },
    )

    assert first_response.status_code == 201, first_response.text

    second_response = await client.post(
        "/v1/bookings",
        headers=customer_headers_idem_key,
        json={
            "event_id": str(second_inventory.event_id),
            "seat_id": str(second_inventory.seat_id),
        },
    )

    assert second_response.status_code == 409, second_response.text

    await session.refresh(second_inventory)

    assert second_inventory.status == TicketStatus.FREE.value
    assert second_inventory.booking_id is None


async def test_held_seat_cannot_be_booked_with_another_key(
    client: AsyncClient,
    inventory_factory,
    customer_headers_idem_key,
):
    """Занятое место нельзя забронировать с другим ключом."""

    inventory = await inventory_factory()

    first_headers = {
        **customer_headers_idem_key,
        "Idempotency-Key": str(uuid4()),
    }
    second_headers = {
        **customer_headers_idem_key,
        "Idempotency-Key": str(uuid4()),
    }

    first_response = await client.post(
        "/v1/bookings",
        headers=first_headers,
        json={
            "event_id": str(inventory.event_id),
            "seat_id": str(inventory.seat_id),
        },
    )

    assert first_response.status_code == 201, first_response.text

    second_response = await client.post(
        "/v1/bookings",
        headers=second_headers,
        json={
            "event_id": str(inventory.event_id),
            "seat_id": str(inventory.seat_id),
        },
    )

    assert second_response.status_code == 409, second_response.text


async def test_concurrent_requests_cannot_book_same_seat(
    client: AsyncClient,
    session: AsyncSession,
    inventory_factory,
    customer_headers_idem_key,
):
    """Из двух параллельных запросов успешен только один."""

    inventory = await inventory_factory()

    first_headers = {
        **customer_headers_idem_key,
        "Idempotency-Key": str(uuid4()),
    }
    second_headers = {
        **customer_headers_idem_key,
        "Idempotency-Key": str(uuid4()),
    }

    first_response, second_response = await asyncio.gather(
        client.post(
            "/v1/bookings",
            headers=first_headers,
            json={
                "event_id": str(inventory.event_id),
                "seat_id": str(inventory.seat_id),
            },
        ),
        client.post(
            "/v1/bookings",
            headers=second_headers,
            json={
                "event_id": str(inventory.event_id),
                "seat_id": str(inventory.seat_id),
            },
        ),
    )

    assert sorted(
        [
            first_response.status_code,
            second_response.status_code,
        ]
    ) == [201, 409]

    booking_count = await session.scalar(
        select(func.count(BookingORM.id))
    )

    assert booking_count == 1

    await session.refresh(inventory)

    assert inventory.status == TicketStatus.HELD.value
    assert inventory.booking_id is not None


async def test_concurrent_same_idempotency_key_returns_same_booking(
    client: AsyncClient,
    session: AsyncSession,
    inventory_factory,
    customer_headers_idem_key,
):
    """Два одинаковых параллельных запроса возвращают одну бронь."""

    inventory = await inventory_factory()

    headers = {
        **customer_headers_idem_key,
        "Idempotency-Key": str(uuid4()),
    }

    first_response, second_response = await asyncio.gather(
        client.post(
            "/v1/bookings",
            headers=headers,
            json={
                "event_id": str(inventory.event_id),
                "seat_id": str(inventory.seat_id),
            },
        ),
        client.post(
            "/v1/bookings",
            headers=headers,
            json={
                "event_id": str(inventory.event_id),
                "seat_id": str(inventory.seat_id),
            },
        ),
    )

    assert first_response.status_code == 201, first_response.text
    assert second_response.status_code == 201, second_response.text

    assert first_response.json()["id"] == second_response.json()["id"]

    booking_count = await session.scalar(
        select(func.count(BookingORM.id))
    )

    assert booking_count == 1


async def test_get_bookings(
    client: AsyncClient,
    inventory_factory,
    customer_headers_idem_key,
):
    """GET /v1/bookings возвращает список броней пользователя."""

    first_inventory = await inventory_factory()
    second_inventory = await inventory_factory()

    first_headers = {
        **customer_headers_idem_key,
        "Idempotency-Key": str(uuid4()),
    }
    second_headers = {
        **customer_headers_idem_key,
        "Idempotency-Key": str(uuid4()),
    }

    first_response = await client.post(
        "/v1/bookings",
        headers=first_headers,
        json={
            "event_id": str(first_inventory.event_id),
            "seat_id": str(first_inventory.seat_id),
        },
    )

    second_response = await client.post(
        "/v1/bookings",
        headers=second_headers,
        json={
            "event_id": str(second_inventory.event_id),
            "seat_id": str(second_inventory.seat_id),
        },
    )

    assert first_response.status_code == 201, first_response.text
    assert second_response.status_code == 201, second_response.text

    response = await client.get(
        "/v1/bookings",
        headers=customer_headers_idem_key,
    )

    assert response.status_code == 200, response.text

    body = response.json()

    assert len(body) == 2

    booking_ids = {
        booking["id"]
        for booking in body
    }

    assert first_response.json()["id"] in booking_ids
    assert second_response.json()["id"] in booking_ids


async def test_get_booking_by_id(
    client: AsyncClient,
    inventory_factory,
    customer_headers_idem_key,
):
    """GET /v1/bookings/{booking_id} возвращает бронь."""

    inventory = await inventory_factory()

    create_response = await client.post(
        "/v1/bookings",
        headers=customer_headers_idem_key,
        json={
            "event_id": str(inventory.event_id),
            "seat_id": str(inventory.seat_id),
        },
    )

    assert create_response.status_code == 201, create_response.text

    booking_id = create_response.json()["id"]

    response = await client.get(
        f"/v1/bookings/{booking_id}",
        headers=customer_headers_idem_key,
    )

    assert response.status_code == 200, response.text
    assert response.json()["id"] == booking_id


async def test_get_unknown_booking_returns_404(
    client: AsyncClient,
    customer_headers_idem_key,
):
    """Получение несуществующей брони возвращает 404."""

    response = await client.get(
        f"/v1/bookings/{uuid4()}",
        headers=customer_headers_idem_key,
    )

    assert response.status_code == 404, response.text


async def test_cancel_booking_releases_inventory(
    client: AsyncClient,
    session: AsyncSession,
    inventory_factory,
    customer_headers_idem_key,
):
    """Отмена брони освобождает место."""

    inventory = await inventory_factory()

    create_response = await client.post(
        "/v1/bookings",
        headers=customer_headers_idem_key,
        json={
            "event_id": str(inventory.event_id),
            "seat_id": str(inventory.seat_id),
        },
    )

    assert create_response.status_code == 201, create_response.text

    booking_id = create_response.json()["id"]

    response = await client.post(
        f"/v1/bookings/{booking_id}/cancel",
        headers=customer_headers_idem_key,
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == BookingStatus.CANCELLED.value

    await session.refresh(inventory)

    assert inventory.status == TicketStatus.FREE.value
    assert inventory.booking_id is None


async def test_cancel_booking_twice_returns_409(
    client: AsyncClient,
    inventory_factory,
    customer_headers_idem_key,
):
    """Повторная отмена возвращает 409."""

    inventory = await inventory_factory()

    create_response = await client.post(
        "/v1/bookings",
        headers=customer_headers_idem_key,
        json={
            "event_id": str(inventory.event_id),
            "seat_id": str(inventory.seat_id),
        },
    )

    assert create_response.status_code == 201, create_response.text

    booking_id = create_response.json()["id"]

    first_response = await client.post(
        f"/v1/bookings/{booking_id}/cancel",
        headers=customer_headers_idem_key,
    )

    assert first_response.status_code == 200, first_response.text

    second_response = await client.post(
        f"/v1/bookings/{booking_id}/cancel",
        headers=customer_headers_idem_key,
    )

    assert second_response.status_code == 409, second_response.text


async def test_confirm_booking_sells_inventory(
    client: AsyncClient,
    session: AsyncSession,
    inventory_factory,
    customer_headers_idem_key,
):
    """Подтверждение брони переводит место в sold."""

    inventory = await inventory_factory()

    create_response = await client.post(
        "/v1/bookings",
        headers=customer_headers_idem_key,
        json={
            "event_id": str(inventory.event_id),
            "seat_id": str(inventory.seat_id),
        },
    )

    assert create_response.status_code == 201, create_response.text

    booking_id = UUID(create_response.json()["id"])

    session.expire_all()

    booking = await confirm_booking(
        session=session,
        booking_id=booking_id,
    )

    assert booking.status == BookingStatus.CONFIRMED.value

    await session.refresh(inventory)

    assert inventory.status == TicketStatus.SOLD.value
    assert inventory.booking_id == booking_id


async def test_expired_booking_cannot_be_confirmed(
    client: AsyncClient,
    session: AsyncSession,
    inventory_factory,
    customer_headers_idem_key,
):
    """Просроченную бронь нельзя подтвердить."""

    inventory = await inventory_factory()

    create_response = await client.post(
        "/v1/bookings",
        headers=customer_headers_idem_key,
        json={
            "event_id": str(inventory.event_id),
            "seat_id": str(inventory.seat_id),
        },
    )

    assert create_response.status_code == 201, create_response.text

    booking_id = UUID(create_response.json()["id"])

    booking = await session.get(
        BookingORM,
        booking_id,
    )

    assert booking is not None

    booking.expires_at = (
        datetime.now(timezone.utc) - timedelta(minutes=1)
    )

    await session.commit()

    session.expire_all()

    with pytest.raises(ConflictException):
        await confirm_booking(
            session=session,
            booking_id=booking_id,
        )

    await session.rollback()


async def test_cancelled_booking_cannot_be_confirmed(
    client: AsyncClient,
    session: AsyncSession,
    inventory_factory,
    customer_headers_idem_key,
):
    """Отменённую бронь нельзя подтвердить."""

    inventory = await inventory_factory()

    create_response = await client.post(
        "/v1/bookings",
        headers=customer_headers_idem_key,
        json={
            "event_id": str(inventory.event_id),
            "seat_id": str(inventory.seat_id),
        },
    )

    assert create_response.status_code == 201, create_response.text

    booking_id = UUID(create_response.json()["id"])

    cancel_response = await client.post(
        f"/v1/bookings/{booking_id}/cancel",
        headers=customer_headers_idem_key,
    )

    assert cancel_response.status_code == 200, cancel_response.text

    session.expire_all()

    with pytest.raises(ConflictException):
        await confirm_booking(
            session=session,
            booking_id=booking_id,
        )

    await session.rollback()


async def test_confirmed_booking_cannot_be_cancelled(
    client: AsyncClient,
    session: AsyncSession,
    inventory_factory,
    customer_headers_idem_key,
):
    """Подтверждённую бронь нельзя отменить."""

    inventory = await inventory_factory()

    create_response = await client.post(
        "/v1/bookings",
        headers=customer_headers_idem_key,
        json={
            "event_id": str(inventory.event_id),
            "seat_id": str(inventory.seat_id),
        },
    )

    assert create_response.status_code == 201, create_response.text

    booking_id = UUID(create_response.json()["id"])

    session.expire_all()

    booking = await confirm_booking(
        session=session,
        booking_id=booking_id,
    )

    assert booking.status == BookingStatus.CONFIRMED.value

    cancel_response = await client.post(
        f"/v1/bookings/{booking_id}/cancel",
        headers=customer_headers_idem_key,
    )

    assert cancel_response.status_code == 409, cancel_response.text


async def test_expire_pending_bookings_releases_expired_inventory(
    client: AsyncClient,
    session: AsyncSession,
    inventory_factory,
    customer_headers_idem_key,
):
    """Worker освобождает просроченную бронь."""

    expired_inventory = await inventory_factory()
    active_inventory = await inventory_factory()

    expired_headers = {
        **customer_headers_idem_key,
        "Idempotency-Key": str(uuid4()),
    }
    active_headers = {
        **customer_headers_idem_key,
        "Idempotency-Key": str(uuid4()),
    }

    expired_response = await client.post(
        "/v1/bookings",
        headers=expired_headers,
        json={
            "event_id": str(expired_inventory.event_id),
            "seat_id": str(expired_inventory.seat_id),
        },
    )

    active_response = await client.post(
        "/v1/bookings",
        headers=active_headers,
        json={
            "event_id": str(active_inventory.event_id),
            "seat_id": str(active_inventory.seat_id),
        },
    )

    assert expired_response.status_code == 201, expired_response.text
    assert active_response.status_code == 201, active_response.text

    expired_booking = await session.get(
        BookingORM,
        UUID(expired_response.json()["id"]),
    )
    active_booking = await session.get(
        BookingORM,
        UUID(active_response.json()["id"]),
    )

    assert expired_booking is not None
    assert active_booking is not None

    expired_booking.expires_at = (
        datetime.now(timezone.utc) - timedelta(minutes=1)
    )
    active_booking.expires_at = (
        datetime.now(timezone.utc) + timedelta(minutes=10)
    )

    await session.commit()

    session.expire_all()

    await expire_pending_bookings(session)

    await session.refresh(expired_booking)
    await session.refresh(active_booking)
    await session.refresh(expired_inventory)
    await session.refresh(active_inventory)

    assert expired_booking.status == BookingStatus.EXPIRED.value
    assert expired_inventory.status == TicketStatus.FREE.value
    assert expired_inventory.booking_id is None

    assert active_booking.status == BookingStatus.PENDING_PAYMENT.value
    assert active_inventory.status == TicketStatus.HELD.value
    assert active_inventory.booking_id == active_booking.id