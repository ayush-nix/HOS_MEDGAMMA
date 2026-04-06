"""SQLAlchemy model for the in-app notification system."""
from sqlalchemy import Column, String, Integer, DateTime, Text, Boolean, func, JSON
from db.session import Base


class Notification(Base):
    """Persisted notifications for every user.

    Created by the InApp worker when it consumes a Kafka event so that
    notifications survive even if the WebSocket delivery fails.
    """
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    recipient_user_id = Column(String, nullable=False, index=True)

    # Event classification
    event_type = Column(String, nullable=False, index=True)
    # Values: feedback_reply, feedback_status_changed,
    #         aiaas_request_submitted, aiaas_approved, aiaas_rejected,
    #         aiaas_revoked, aiaas_report_ready, admin_message,
    #         domain_published

    title = Column(String, nullable=False)
    message = Column(Text, nullable=False)
    meta = Column(JSON, nullable=True)  # e.g. {"feedback_id": 5, "request_id": 3}

    is_read = Column(Boolean, default=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
