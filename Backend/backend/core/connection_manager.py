"""Shared WebSocket connection manager for notification delivery.

Used by:
- The notification WebSocket endpoint (to register / unregister connections)
- The notification worker (to push events to connected users)
"""

import logging
from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Track active WebSocket connections keyed by user_id."""

    def __init__(self) -> None:
        self._connections: dict[str, WebSocket] = {}

    async def register(self, user_id: str, websocket: WebSocket) -> None:
        """Register a new connection, closing any existing one for this user."""
        old = self._connections.get(user_id)
        if old:
            try:
                # Close with specific code to indicate it was replaced
                await old.close(code=1000, reason="new_connection")
            except Exception:
                pass
        self._connections[user_id] = websocket
        logger.info("Notification WS registered: user=%s", user_id)

    async def connect(self, user_id: str, websocket: WebSocket) -> None:
        """Deprecated: Use register instead. Accepts then registers."""
        await websocket.accept()
        await self.register(user_id, websocket)

    def disconnect(self, user_id: str) -> None:
        self._connections.pop(user_id, None)
        logger.info("Notification WS disconnected: user=%s", user_id)

    async def send_to_user(self, user_id: str, payload: dict) -> bool:
        """Push a JSON payload to a connected user. Returns True if delivered."""
        ws = self._connections.get(user_id)
        if not ws:
            return False
        try:
            await ws.send_json(payload)
            return True
        except Exception:
            logger.warning("Failed to send WS message to user=%s", user_id, exc_info=True)
            self.disconnect(user_id)
            return False

    def is_connected(self, user_id: str) -> bool:
        return user_id in self._connections


# Module-level singleton
notification_manager = ConnectionManager()
