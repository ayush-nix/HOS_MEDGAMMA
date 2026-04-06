"""Async Kafka producer singleton for the notification pipeline.

Usage
-----
In the FastAPI lifespan:
    await kafka_producer.start()
    ...
    await kafka_producer.stop()

From any async endpoint:
    from core.kafka_producer import kafka_producer
    await kafka_producer.send("notifications", {"event_type": "...", ...})
"""

import asyncio
import json
import logging
import os

from aiokafka import AIOKafkaProducer

logger = logging.getLogger(__name__)

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
NOTIFICATION_TOPIC = "notifications"


class KafkaProducerWrapper:
    """Thin wrapper around AIOKafkaProducer with graceful fallback."""

    def __init__(self) -> None:
        self._producer: AIOKafkaProducer | None = None

    async def start(self) -> None:
        max_retries = 5
        retry_delay = 5  # seconds
        for attempt in range(max_retries):
            try:
                self._producer = AIOKafkaProducer(
                    bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
                    value_serializer=lambda v: json.dumps(v).encode("utf-8"),
                    acks="all",
                )
                await self._producer.start()
                logger.info("Kafka producer started (bootstrap=%s)", KAFKA_BOOTSTRAP_SERVERS)
                return
            except Exception:
                if attempt < max_retries - 1:
                    logger.warning(
                        "Kafka producer connection attempt %d/%d failed — retrying in %ds...",
                        attempt + 1, max_retries, retry_delay
                    )
                    await asyncio.sleep(retry_delay)
                else:
                    logger.warning("Kafka producer failed to start after %d attempts — notifications will be unavailable", max_retries, exc_info=True)
                    self._producer = None

    async def stop(self) -> None:
        if self._producer:
            await self._producer.stop()
            logger.info("Kafka producer stopped")

    async def send(self, topic: str, value: dict) -> None:
        """Publish a message. Silently logs on failure so endpoints never break."""
        if not self._producer:
            logger.warning("Kafka producer not available — dropping event: %s", value.get("event_type"))
            return
        try:
            await self._producer.send_and_wait(topic, value)
            logger.info("Kafka event sent: topic=%s type=%s", topic, value.get("event_type"))
        except Exception:
            logger.warning("Failed to send Kafka event", exc_info=True)


# Module-level singleton
kafka_producer = KafkaProducerWrapper()
