from celery import Celery
from celery.schedules import crontab

from app.core.config import settings

celery = Celery(
    "booking",
    broker=settings.rabbitmq_url,
    include=['app.workers.expire']
)

celery.conf.update(
    task_ignore_result=True,
    task_track_started=False,
    task_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    broker_connection_retry_on_startup=True,
)

celery.conf.beat_schedule = {
    "expire-pending-bookings-every-minute": {
        "task": "booking.expire_pending",
        "schedule": crontab(minute="*"),
    },
}