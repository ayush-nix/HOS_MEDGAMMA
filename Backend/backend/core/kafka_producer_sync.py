"""Synchronous Kafka producer for Celery workers.

Usage
-----
from core.kafka_producer_sync import sync_kafka_producer
sync_kafka_producer.send("notifications", {"event_type": "...", ...})
"""

import json
import logging
import os
from kafka import KafkaProducer

logger = logging.getLogger(__name__)

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")


class SyncKafkaProducerWrapper:
    """Thin wrapper around kafka-python Producer."""

    def __init__(self) -> None:
        self._producer: KafkaProducer | None = None

    def _get_producer(self) -> KafkaProducer | None:
        if self._producer is None:
            try:
                self._producer = KafkaProducer(
                    bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
                    value_serializer=lambda v: json.dumps(v).encode("utf-8"),
                    acks="all",
                    retries=3
                )
                logger.info("Sync Kafka producer initialized")
            except Exception:
                logger.warning("Failed to initialize sync Kafka producer", exc_info=True)
                return None
        return self._producer

    def send(self, topic: str, value: dict) -> None:
        """Publish a message synchronously."""
        producer = self._get_producer()
        if not producer:
            logger.warning("Sync Kafka producer not available — dropping event: %s", value.get("event_type"))
            return
        try:
            future = producer.send(topic, value)
            future.get(timeout=10)  # Wait for send to complete
            logger.info("Sync Kafka event sent: topic=%s type=%s", topic, value.get("event_type"))
        except Exception:
            logger.warning("Failed to send sync Kafka event", exc_info=True)


# Module-level singleton
sync_kafka_producer = SyncKafkaProducerWrapper()
