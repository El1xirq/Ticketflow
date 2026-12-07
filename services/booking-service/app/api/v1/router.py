from fastapi import APIRouter

from .endpoints import booking_router

router = APIRouter(prefix='/v1')

router.include_router(booking_router)