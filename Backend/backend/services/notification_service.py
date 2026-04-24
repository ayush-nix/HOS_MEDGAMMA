"""Notification service — high-level helpers called from API endpoints.

Each function builds a notification payload and sends it to Kafka.
The InApp worker picks it up, persists it to Postgres, and pushes it
over WebSocket when the recipient is online.
"""

import logging
from typing import List, Optional

from core.kafka_producer import kafka_producer, NOTIFICATION_TOPIC
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from api.v1.auth.models import User

logger = logging.getLogger(__name__)


async def _get_admin_ids(db: AsyncSession) -> List[str]:
    """Return IDs of all admin users."""
    result = await db.execute(select(User.id).where(User.role == "admin"))
    return [row[0] for row in result.fetchall()]


async def _get_all_user_ids(db: AsyncSession) -> List[str]:
    """Return IDs of all active users (excluding admins)."""
    result = await db.execute(select(User.id).where(User.role == "user", User.is_active == True))
    return [row[0] for row in result.fetchall()]


async def _send_to_many(recipients: List[str], event_type: str, title: str, message: str, meta: Optional[dict] = None):
    """Send one Kafka message per recipient."""
    for uid in recipients:
        await kafka_producer.send(NOTIFICATION_TOPIC, {
            "event_type": event_type,
            "recipient_user_id": uid,
            "title": title,
            "message": message,
            "meta": meta or {},
        })


# ── Feedback Notifications ───────────────────────────────────────────────


async def notify_feedback_submitted(db: AsyncSession, feedback_id: int, user_id: str, service_name: str):
    """User submitted new feedback → notify all admins."""
    admin_ids = await _get_admin_ids(db)
    logger.info("Feedback submitted notification triggered: feedback_id=%s user=%s", feedback_id, user_id)
    await _send_to_many(
        recipients=admin_ids,
        event_type="feedback_submitted",
        title="New Feedback Received",
        message=f"User {user_id} submitted feedback for {service_name}.",
        meta={"feedback_id": feedback_id},
    )


async def notify_feedback_reply(feedback_id: int, sender_role: str, sender_id: str, recipient_user_id: str, db: Optional[AsyncSession] = None):
    """Admin or user replied to a feedback thread → notify the other party.

    When a user replies (sender_role == 'user'), recipient_user_id should be 'admin'
    and a db session must be provided so all admin IDs can be resolved.
    When an admin replies (sender_role == 'admin'), recipient_user_id is the specific user ID.
    """
    who = "Admin" if sender_role == "admin" else f"User {sender_id}"
    if sender_role == "user" and db is not None:
        admin_ids = await _get_admin_ids(db)
        await _send_to_many(
            recipients=admin_ids,
            event_type="feedback_reply",
            title="New Reply on Feedback",
            message=f"{who} replied to feedback #{feedback_id}.",
            meta={"feedback_id": feedback_id},
        )
    else:
        await kafka_producer.send(NOTIFICATION_TOPIC, {
            "event_type": "feedback_reply",
            "recipient_user_id": recipient_user_id,
            "title": "New Reply on Your Feedback",
            "message": f"{who} replied to feedback #{feedback_id}.",
            "meta": {"feedback_id": feedback_id},
        })


async def notify_feedback_status_change(feedback_id: int, new_status: str, user_id: str):
    """Admin changed feedback status → notify the feedback author."""
    await kafka_producer.send(NOTIFICATION_TOPIC, {
        "event_type": "feedback_status_changed",
        "recipient_user_id": user_id,
        "title": "Feedback Status Updated",
        "message": f"Your feedback #{feedback_id} status changed to \"{new_status}\".",
        "meta": {"feedback_id": feedback_id, "status": new_status},
    })


# ── AIaaS Notifications ─────────────────────────────────────────────────


async def notify_aiaas_request_submitted(db: AsyncSession, request_id: int, user_id: str, website_name: str):
    """User submitted a new AIaaS request → notify all admins."""
    admin_ids = await _get_admin_ids(db)
    await _send_to_many(
        recipients=admin_ids,
        event_type="aiaas_request_submitted",
        title="New AIaaS Request",
        message=f"User {user_id} requested AIaaS access for \"{website_name}\".",
        meta={"request_id": request_id, "website_name": website_name},
    )


async def notify_aiaas_approved(request_id: int, user_id: str, website_name: str):
    """Admin approved an AIaaS request → notify the requester."""
    await kafka_producer.send(NOTIFICATION_TOPIC, {
        "event_type": "aiaas_approved",
        "recipient_user_id": user_id,
        "title": "AIaaS Request Approved",
        "message": f"Your request for \"{website_name}\" has been approved!",
        "meta": {"request_id": request_id},
    })


async def notify_aiaas_rejected(request_id: int, user_id: str, admin_notes: Optional[str] = None):
    """Admin rejected an AIaaS request → notify the requester."""
    msg = f"Your AIaaS request #{request_id} was rejected."
    if admin_notes:
        msg += f" Note: {admin_notes}"
    await kafka_producer.send(NOTIFICATION_TOPIC, {
        "event_type": "aiaas_rejected",
        "recipient_user_id": user_id,
        "title": "AIaaS Request Rejected",
        "message": msg,
        "meta": {"request_id": request_id},
    })


async def notify_aiaas_revoked(request_id: int, user_id: str):
    """Admin revoked AIaaS access → notify the user."""
    await kafka_producer.send(NOTIFICATION_TOPIC, {
        "event_type": "aiaas_revoked",
        "recipient_user_id": user_id,
        "title": "AIaaS Access Revoked",
        "message": f"Your AIaaS access (request #{request_id}) has been revoked.",
        "meta": {"request_id": request_id},
    })


async def notify_aiaas_comment(db: AsyncSession, request_id: int, user_id: str, website_name: str):
    """User added a comment on their AIaaS request → notify all admins."""
    admin_ids = await _get_admin_ids(db)
    await _send_to_many(
        recipients=admin_ids,
        event_type="aiaas_comment",
        title="New Comment on AIaaS Request",
        message=f"User {user_id} commented on AIaaS request for \"{website_name}\".",
        meta={"request_id": request_id, "website_name": website_name},
    )


async def notify_aiaas_admin_reply(request_id: int, user_id: str, website_name: str):
    """Admin replied to an AIaaS request → notify the requester."""
    await kafka_producer.send(NOTIFICATION_TOPIC, {
        "event_type": "aiaas_admin_reply",
        "recipient_user_id": user_id,
        "title": "Admin Replied to Your AIaaS Request",
        "message": f"An admin replied to your AIaaS request for \"{website_name}\".",
        "meta": {"request_id": request_id},
    })


async def notify_aiaas_report_ready(report_id: int, user_id: str, filename: str):
    """AIaaS report generation completed → notify the uploader."""
    await kafka_producer.send(NOTIFICATION_TOPIC, {
        "event_type": "aiaas_report_ready",
        "recipient_user_id": user_id,
        "title": "Analysis Report Ready",
        "message": f"Your report for \"{filename}\" is ready to download.",
        "meta": {"report_id": report_id},
    })


# ── Admin Messages ───────────────────────────────────────────────────────


async def notify_admin_message(db: AsyncSession, message_text: str):
    """Admin created a broadcast message → notify all users."""
    user_ids = await _get_all_user_ids(db)
    await _send_to_many(
        recipients=user_ids,
        event_type="admin_message",
        title="Admin Announcement",
        message=message_text,
    )


# ── Domain Publish ───────────────────────────────────────────────────────


async def notify_domain_published(db: AsyncSession, domain_name: str):
    """SOP domain published successfully → notify all admins."""
    admin_ids = await _get_admin_ids(db)
    await _send_to_many(
        recipients=admin_ids,
        event_type="domain_published",
        title="Domain Published",
        message=f"The domain \"{domain_name}\" has been published successfully.",
        meta={"domain_name": domain_name, "success": True},
    )


async def notify_domain_publish_failed(db: AsyncSession, domain_name: str, error: str):
    """SOP domain publish failed → notify all admins."""
    admin_ids = await _get_admin_ids(db)
    await _send_to_many(
        recipients=admin_ids,
        event_type="domain_publish_failed",
        title="Domain Publish Failed",
        message=f"Publishing the domain \"{domain_name}\" failed. Error: {error}",
        meta={"domain_name": domain_name, "success": False, "error": error},
    )
