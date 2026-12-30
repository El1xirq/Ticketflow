from fastapi import APIRouter

from .endpoints import booking_router, inventory_router

router = APIRouter(prefix='/v1')

router.include_router(booking_router)
router.include_router(inventory_router)