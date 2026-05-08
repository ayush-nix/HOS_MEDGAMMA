"""REST API for notification history and management.

Endpoints:
    GET    /api/v1/notifications            — list notifications (paginated)
    GET    /api/v1/notifications/unread-count — unread count
    PATCH  /api/v1/notifications/{id}/read  — mark one as read
    PATCH  /api/v1/notifications/read-all   — mark all as read
    DELETE /api/v1/notifications/{id}       — delete specific notification (admin only)
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import desc, func, update, delete

from db.session import get_db
from db.notification_models import Notification
from api.v1.auth.models import User
from api.v1.auth.dependencies import get_current_active_user, admin_required

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/notifications")


@router.get("/all")
async def list_notifications(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    unread_only: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """List notifications for the current user, newest first."""
    query = select(Notification).where(
        Notification.recipient_user_id == current_user.id
    )
    if unread_only:
        query = query.where(Notification.is_read == False)

    query = query.order_by(desc(Notification.created_at)).offset(offset).limit(limit)
    result = await db.execute(query)
    notifications = result.scalars().all()

    # Also get total count for pagination
    count_query = select(func.count(Notification.id)).where(
        Notification.recipient_user_id == current_user.id
    )
    if unread_only:
        count_query = count_query.where(Notification.is_read == False)
    total = (await db.execute(count_query)).scalar() or 0

    return {
        "total": total,
        "notifications": [
            {
                "id": n.id,
                "event_type": n.event_type,
                "title": n.title,
                "message": n.message,
                "meta": n.meta,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat().replace("+00:00", "Z") if n.created_at else None,
            }
            for n in notifications
        ],
    }


@router.get("/unread-count")
async def unread_count(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Return the number of unread notifications for the current user."""
    result = await db.execute(
        select(func.count(Notification.id)).where(
            Notification.recipient_user_id == current_user.id,
            Notification.is_read == False,
        )
    )
    count = result.scalar() or 0
    return {"unread_count": count}


@router.patch("/{notification_id}/read")
async def mark_as_read(
    notification_id: int = Path(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Mark a single notification as read."""
    result = await db.execute(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.recipient_user_id == current_user.id,
        )
    )
    notif = result.scalar_one_or_none()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")

    notif.is_read = True
    await db.commit()
    return {"message": "Notification marked as read"}


@router.patch("/read-all")
async def mark_all_as_read(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Mark all notifications as read for the current user."""
    await db.execute(
        update(Notification)
        .where(
            Notification.recipient_user_id == current_user.id,
            Notification.is_read == False,
        )
        .values(is_read=True)
    )
    await db.commit()
    return {"message": "All notifications marked as read"}


@router.delete("/{notification_id}")
async def delete_notification(
    notification_id: int = Path(...),
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(admin_required),
):
    """Delete a specific notification. Admin only."""
    result = await db.execute(
        select(Notification).where(Notification.id == notification_id)
    )
    notification = result.scalar_one_or_none()
    
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")
    
    await db.execute(
        delete(Notification).where(Notification.id == notification_id)
    )
    await db.commit()
    
    logger.info(
        f"Admin {current_admin.id} deleted notification {notification_id} "
        f"for user {notification.recipient_user_id}"
    )
    
    return {"message": f"Notification {notification_id} deleted successfully"}
