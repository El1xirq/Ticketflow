from fastapi import APIRouter, Header, Depends

from uuid import UUID

from app.schemas.booking import BookingResponse, BookingCreate
from app.db import SessionDep
from app.api.deps import get_current_actor, CurrentActor
from app.services.booking import (
    create_booking_serv, 
    get_bookings_serv, 
    get_booking_id_serv, 
    cancel_booking_serv
)

router = APIRouter(
    prefix='/bookings',
    tags=['Bookings'],
    )

@router.post('', response_model=BookingResponse, status_code=201)
async def create_booking_api(
    session: SessionDep,
    payload: BookingCreate,
    idempotency_key: UUID = Header(alias="Idempotency-Key"),
    user: CurrentActor = Depends(get_current_actor),
):
    """Create booking"""
    booking = await create_booking_serv(
        session=session,
        idempotency_key=str(idempotency_key),
        payload=payload,
        user=user,
    )
    return booking


@router.get('', response_model=list[BookingResponse])
async def get_booking_api(
    session: SessionDep,
    user: CurrentActor = Depends(get_current_actor),
):
    """Get bookings list"""
    return await get_bookings_serv(session, user)


@router.get('/{booking_id}', response_model=BookingResponse)
async def get_booking_id_api(
    booking_id: UUID,
    session: SessionDep,
    user: CurrentActor = Depends(get_current_actor),
): 
    """get booking by id"""
    return await get_booking_id_serv(session, user, booking_id)


@router.post('/{booking_id}/cancel', response_model=BookingResponse)
async def cancel_booking_api(
    booking_id: UUID,
    session: SessionDep,
    user: CurrentActor = Depends(get_current_actor),
):
    """Cancel booking"""
    return await cancel_booking_serv(session, user, booking_id)