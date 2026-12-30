from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.enums import UserRole
from app.schemas.booking import BookingCreate
from app.db import SessionDep, BookingORM
from app.api.deps import CurrentActor
from app.crud.booking import (
    create_booking, 
    get_booking_id, 
    confirm_booking, 
    get_bookings, 
    cancel_booking, 
    expire_pending_bookings
)
from app.core.exceptions.domain import PermissionDeniedException, ConflictException, DatabaseException
from app.messaging.outbox import emit_booking_created, emit_booking_confirmed, emit_booking_cancelled

async def create_booking_serv(
        session: SessionDep,
        idempotency_key: str,
        payload: BookingCreate,
        user: CurrentActor,
)-> BookingORM:
    """Create booking"""
    try:
        async with session.begin():
            booking, created = await create_booking(
                session=session,
                user=user,
                event_id=payload.event_id,
                seat_id=payload.seat_id,
                idempotency_key=str(idempotency_key),
            )
            if created:
                await emit_booking_created(session, booking)
    except IntegrityError:
        raise ConflictException('Race condition on idempotency key')
    except SQLAlchemyError:
        raise DatabaseException()
    
    return booking


async def confirm_booking_serv(
        session: SessionDep,
        user: CurrentActor,
        booking_id: UUID,
)-> BookingORM:
    """Confirm booking, check user and role admin"""
    booking = await get_booking_id(session, booking_id)
    if UserRole.ADMIN.value not in user.roles:
        if booking.user_id != user.user_id:
            raise PermissionDeniedException('This is not your booking. You do not have sufficient permissions to confirm it')
        
    try:
        async with session.begin():
            confirmed_booking, created = await confirm_booking(session, booking_id)
            if created:
                await emit_booking_confirmed(session, confirmed_booking)
    except SQLAlchemyError:
        raise DatabaseException()
    
    return confirmed_booking


async def get_bookings_serv(
        session: SessionDep,
        user: CurrentActor,
)-> list[BookingORM]:
    """get list booking by user"""
    return await get_bookings(session, user.user_id)


async def get_booking_id_serv(
        session: SessionDep,
        user: CurrentActor,
        booking_id: UUID,
)-> BookingORM:
    """Get booking by id, check user and role admin"""
    booking = await get_booking_id(session, booking_id)
    if UserRole.ADMIN.value not in user.roles:
        if booking.user_id != user.user_id:
            raise PermissionDeniedException('This is not your booking')
    return booking


async def cancel_booking_serv(
        session: SessionDep,
        user: CurrentActor,
        booking_id: UUID,
)-> BookingORM:
    """Cancel booking by id, check user and role admin"""
    booking = await get_booking_id(session, booking_id)
    if UserRole.ADMIN.value not in user.roles:
        if booking.user_id != user.user_id:
            raise PermissionDeniedException('This is not your booking')
    try:
        async with session.begin():
            cancelled_booking, created = await cancel_booking(session, booking_id)
            if created:
                await emit_booking_cancelled(session, cancelled_booking)
    except SQLAlchemyError:
        raise DatabaseException()
    return cancelled_booking


async def expire_pending_bookings_serv(session: SessionDep) -> int:
    async with session.begin():
        bookings = await expire_pending_bookings(session)
    return len(bookings)