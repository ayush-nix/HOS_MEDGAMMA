"""Celery worker configuration and task scheduling."""
from celery import Celery
import os
from celery.schedules import crontab

CELERY_BROKER_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")

celery_app = Celery(
    "worker",
    broker=CELERY_BROKER_URL,
    backend=CELERY_BROKER_URL
)

celery_app.conf.timezone = "Asia/Kolkata"

celery_app.conf.beat_schedule = {
    "delete-old-chats-every-night": {
        "task": "tasks.delete_old_chats",
        "schedule": crontab(hour=23, minute=59),
    },
    "delete-neutral-feedback-every-2-hours": {
        "task": "tasks.delete_neutral_feedback",
        "schedule": crontab(minute=0, hour="*/2"),
    },
    "cleanup-inactive-sessions-10-minutes": {
        "task": "tasks.cleanup_inactive_sessions",
        "schedule": crontab(minute="*/10"),
    },
    "delete-resolved-feedback-attachments-daily": {
        "task": "tasks.delete_resolved_feedback_attachments",
        "schedule": crontab(hour=2, minute=0),  # Run daily at 2 AM
    },
    "delete-old-aiaas-files-daily": {
        "task": "tasks.delete_old_aiaas_files",
        "schedule": crontab(hour=3, minute=0),  # Run daily at 3 AM
    },
    "delete-old-slm-chats-daily": {
        "task": "tasks.delete_old_slm_chats",
        "schedule": crontab(hour=4, minute=0),  # Run daily at 4 AM IST
    },
    "delete-old-notifications-daily": {
        "task": "tasks.delete_old_notifications",
        "schedule": crontab(hour=1, minute=0),  # Run daily at 1 AM
    },
}

celery_app.conf.task_routes = {
    "tasks.*": {"queue": "celery"}
}

celery_app.conf.update(
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_reject_on_worker_lost=True,
    task_track_started=True,
)

from . import tasks