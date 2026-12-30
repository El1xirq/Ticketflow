import pytest
from httpx import AsyncClient

from uuid import uuid4

from app.core.enums import TicketStatus


pytestmark = pytest.mark.asyncio


async def test_get_event_availability(
    client: AsyncClient,
    inventory_factory,
    customer_headers_idem_key,
):
    """Возвращает места только указанного события."""

    event_id = uuid4()

    first_inventory = await inventory_factory(event_id=event_id)
    second_inventory = await inventory_factory(event_id=event_id)

    await inventory_factory(event_id=uuid4())

    response = await client.get(
        f"/v1/events/{event_id}/availability",
        headers=customer_headers_idem_key,
    )

    assert response.status_code == 200

    body = response.json()

    assert len(body) == 2

    seat_ids = {
        item["seat_id"]
        for item in body
    }

    assert str(first_inventory.seat_id) in seat_ids
    assert str(second_inventory.seat_id) in seat_ids


async def test_empty_event_availability_returns_empty_list(
    client: AsyncClient,
    customer_headers_idem_key,
):
    """Для события без inventory возвращается пустой список."""

    response = await client.get(
        f"/v1/events/{uuid4()}/availability",
        headers=customer_headers_idem_key,
    )

    assert response.status_code == 200
    assert response.json() == []


async def test_filter_availability_by_status(
    client: AsyncClient,
    inventory_factory,
    customer_headers_idem_key,
):
    """Фильтрация availability по статусу."""

    event_id = uuid4()

    free_inventory = await inventory_factory(
        event_id=event_id,
        status=TicketStatus.FREE,
    )
    held_inventory = await inventory_factory(
        event_id=event_id,
        status=TicketStatus.HELD,
    )

    response = await client.get(
        f"/v1/events/{event_id}/availability",
        params={
            "status": TicketStatus.FREE.value,
        },
        headers=customer_headers_idem_key,
    )

    assert response.status_code == 200

    body = response.json()

    assert len(body) == 1
    assert body[0]["seat_id"] == str(free_inventory.seat_id)
    assert body[0]["seat_id"] != str(held_inventory.seat_id)


async def test_filter_availability_by_ticket_type(
    client: AsyncClient,
    inventory_factory,
    customer_headers_idem_key,
):
    """Фильтрация мест по типу билета."""

    event_id = uuid4()
    required_ticket_type_id = uuid4()

    expected_inventory = await inventory_factory(
        event_id=event_id,
        ticket_type_id=required_ticket_type_id,
    )
    await inventory_factory(
        event_id=event_id,
        ticket_type_id=uuid4(),
    )

    response = await client.get(
        f"/v1/events/{event_id}/availability",
        params={
            "ticket_type_id": str(required_ticket_type_id),
        },
        headers=customer_headers_idem_key,
    )

    assert response.status_code == 200

    body = response.json()

    assert len(body) == 1
    assert body[0]["seat_id"] == str(expected_inventory.seat_id)
    assert body[0]["ticket_type_id"] == str(required_ticket_type_id)


async def test_get_specific_seat_availability(
    client: AsyncClient,
    inventory_factory,
    customer_headers_idem_key,
):
    """Получение состояния конкретного места."""

    inventory = await inventory_factory()

    response = await client.get(
        (
            f"/v1/events/{inventory.event_id}"
            f"/availability/{inventory.seat_id}"
        ),
        headers=customer_headers_idem_key,
    )

    assert response.status_code == 200

    body = response.json()

    assert body["event_id"] == str(inventory.event_id)
    assert body["seat_id"] == str(inventory.seat_id)
    assert body["ticket_type_id"] == str(inventory.ticket_type_id)
    assert body["status"] == TicketStatus.FREE.value

    assert "booking_id" not in body


async def test_get_unknown_seat_availability_returns_404(
    client: AsyncClient,
    customer_headers_idem_key,
):
    """Несуществующее место возвращает 404."""

    response = await client.get(
        f"/v1/events/{uuid4()}/availability/{uuid4()}",
        headers=customer_headers_idem_key,
    )

    assert response.status_code == 404


async def test_availability_pagination_limit(
    client: AsyncClient,
    inventory_factory,
    customer_headers_idem_key,
):
    """Параметр limit ограничивает количество результатов."""

    event_id = uuid4()

    for _ in range(5):
        await inventory_factory(event_id=event_id)

    response = await client.get(
        f"/v1/events/{event_id}/availability",
        params={
            "limit": 2,
            "offset": 0,
        },
        headers=customer_headers_idem_key,
    )

    assert response.status_code == 200
    assert len(response.json()) == 2


async def test_invalid_availability_limit_returns_422(
    client: AsyncClient,
    customer_headers_idem_key,
):
    """Некорректный limit отклоняется FastAPI."""

    response = await client.get(
        f"/v1/events/{uuid4()}/availability",
        params={
            "limit": 0,
        },
        headers=customer_headers_idem_key,
    )

    assert response.status_code == 422