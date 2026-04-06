"""InApp Notification Worker — Kafka consumer that persists events to Postgres
and pushes them via WebSocket to connected users.

Started as an asyncio background task from the FastAPI lifespan.
"""

import asyncio
import json
import logging
import os

from aiokafka import AIOKafkaConsumer
from sqlalchemy.ext.asyncio import AsyncSession

from core.connection_manager import notification_manager
from core.kafka_producer import NOTIFICATION_TOPIC
from db.notification_models import Notification
from db.session import SessionLocal

logger = logging.getLogger(__name__)

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")


class NotificationWorker:
    """Consumes from Kafka ``notifications`` topic, persists each event to
    Postgres, then attempts to deliver it over WebSocket."""

    def __init__(self) -> None:
        self._consumer: AIOKafkaConsumer | None = None
        self._running = False

    async def start(self) -> None:
        """Create consumer and start the consume loop as a background task."""
        max_retries = 5
        retry_delay = 5  # seconds
        for attempt in range(max_retries):
            try:
                self._consumer = AIOKafkaConsumer(
                    NOTIFICATION_TOPIC,
                    bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
                    group_id="notification-inapp-worker",
                    value_deserializer=lambda m: json.loads(m.decode("utf-8")),
                    auto_offset_reset="earliest",
                    enable_auto_commit=True,
                )
                await self._consumer.start()
                self._running = True
                logger.info("Notification worker started")
                return
            except Exception:
                if attempt < max_retries - 1:
                    logger.warning(
                        "Notification worker connection attempt %d/%d failed — retrying in %ds...",
                        attempt + 1, max_retries, retry_delay
                    )
                    await asyncio.sleep(retry_delay)
                else:
                    logger.warning("Notification worker failed to start after %d attempts — will not consume events", max_retries, exc_info=True)
                    self._consumer = None

    async def run(self) -> None:
        """Main consume loop — call after ``start()``."""
        if not self._consumer:
            return

        try:
            async for msg in self._consumer:
                if not self._running:
                    break
                try:
                    await self._process_event(msg.value)
                except Exception:
                    logger.exception("Error processing notification event: %s", msg.value)
        except asyncio.CancelledError:
            logger.info("Notification worker cancelled")
        except Exception:
            logger.exception("Notification worker unexpected error")
        finally:
            await self.stop()

    async def _process_event(self, event: dict) -> None:
        """Persist to Postgres, then push via WebSocket if user is online."""
        recipient = event.get("recipient_user_id")
        if not recipient:
            logger.warning("Notification event missing recipient_user_id: %s", event)
            return

        # 1. Persist to Postgres
        notification_id = None
        try:
            async with SessionLocal() as session:  # type: AsyncSession
                notif = Notification(
                    recipient_user_id=recipient,
                    event_type=event.get("event_type", "unknown"),
                    title=event.get("title", "Notification"),
                    message=event.get("message", ""),
                    meta=event.get("meta"),
                )
                session.add(notif)
                await session.commit()
                await session.refresh(notif)
                notification_id = notif.id
                logger.info("Notification persisted: id=%s user=%s type=%s", notif.id, recipient, notif.event_type)
        except Exception:
            logger.exception("Failed to persist notification for user=%s", recipient)

        # 2. Push via WebSocket
        ws_payload = {
            "type": "notification",
            "id": notification_id,
            "event_type": event.get("event_type"),
            "title": event.get("title"),
            "message": event.get("message"),
            "meta": event.get("meta"),
        }
        delivered = await notification_manager.send_to_user(recipient, ws_payload)
        if delivered:
            logger.info("Notification WS-delivered to user=%s", recipient)
        else:
            logger.debug("User=%s not connected via WS, notification persisted only", recipient)

    async def stop(self) -> None:
        self._running = False
        if self._consumer:
            try:
                await self._consumer.stop()
            except Exception:
                pass
            finally:
                self._consumer = None   # ← clear the reference
        logger.info("Notification worker stopped")


# Module-level singleton
notification_worker = NotificationWorker()
