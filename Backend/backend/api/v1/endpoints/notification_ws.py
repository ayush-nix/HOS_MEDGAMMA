"""WebSocket endpoint for real-time notification delivery.

Clients connect after login and receive push notifications in real time.
"""

import json
import logging

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from api.v1.auth.dependencies import get_current_active_user_ws
from api.v1.auth.models import User
from core.connection_manager import notification_manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/notifications")


@router.websocket("/ws")
async def notification_websocket(
    websocket: WebSocket,
    current_user: User = Depends(get_current_active_user_ws),
):
    """Notification WebSocket endpoint.
    
    Authentication is handled via JWT in cookies.
    """
    user_id = str(current_user.id)
    try:
        # Accept the connection
        await websocket.accept()
        
        # Register with connection manager (handles closing old connections)
        await notification_manager.register(user_id, websocket)

        # Keep alive loop
        while True:
            msg = await websocket.receive_text()
            try:
                parsed = json.loads(msg)
                if parsed.get("type") == "ping":
                    await websocket.send_json({"type": "pong"})
            except (json.JSONDecodeError, Exception):
                pass

    except WebSocketDisconnect:
        notification_manager.disconnect(user_id)
    except Exception as e:
        logger.error("Notification WS error for user %s: %s", user_id, str(e))
        notification_manager.disconnect(user_id)
