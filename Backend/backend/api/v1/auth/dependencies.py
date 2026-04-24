from fastapi import Depends, HTTPException, Request, status, WebSocket
from jose import jwt, JWTError
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi.security import OAuth2PasswordBearer
from datetime import datetime, timezone, timedelta

from db.session import get_db
from api.v1.auth.models import User
from api.v1.auth.user import user_crud
from api.v1.auth.session_manager import SessionManager
from core.config import settings
import structlog

logger = structlog.get_logger()

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

# In-memory cache for last activity updates (user_id -> last_update_time)
_last_activity_cache: dict[str, datetime] = {}
_ACTIVITY_UPDATE_THRESHOLD_SECONDS = 300  # Only update DB if last update was >5m ago


async def get_current_user(
    request: Request, db: AsyncSession = Depends(get_db)
) -> User:
    """Get current user and validate session"""
    token = request.cookies.get("access_token")
    if not token:
        logger.warning("Missing access token in cookie")
        raise HTTPException(status_code=401, detail="Not authenticated")

    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
        user_id = payload.get("sub")  # User ID is now a string
        session_id = payload.get("session_id")
        
        if not user_id:
            logger.warning("JWT payload missing subject", payload=payload)
            raise HTTPException(status_code=401, detail="Invalid token")
    except JWTError as e:
        logger.warning("JWT decoding failed", error=str(e))
        raise HTTPException(status_code=401, detail="Invalid token")

    user = await user_crud.get_by_id(db, user_id)
    if not user:
        logger.warning("User not found for token", user_id=user_id)
        raise HTTPException(status_code=404, detail="User not found")

    # Validate session if session_id exists in token
    if session_id:
        is_valid = await SessionManager.validate_user_session(db, user, session_id)
        if not is_valid:
            logger.warning("Invalid session", user_id=user.id)
            raise HTTPException(
                status_code=401, 
                detail="Session invalid. Please login again."
            )

    logger.info("Authenticated user", user_id=user.id)
    
    # Debounced update of last activity timestamp
    # Only update DB if last update was more than threshold seconds ago
    now = datetime.now(timezone.utc)
    last_update = _last_activity_cache.get(user.id)
    
    if last_update is None or (now - last_update).total_seconds() > _ACTIVITY_UPDATE_THRESHOLD_SECONDS:
        user.last_activity_at = now
        try:
            await db.commit()
            _last_activity_cache[user.id] = now
        except Exception:
            await db.rollback()
    
    return user


async def get_current_user_ws(
    websocket: WebSocket, db: AsyncSession = Depends(get_db)
) -> User:
    """Get current user for WebSockets from cookies"""
    token = websocket.cookies.get("access_token")
    if not token:
        logger.warning("Missing access token in WS cookie")
        # For WebSockets, we close instead of raising HTTPException if we are inside the endpoint,
        # but as a dependency, raising is fine too if we handle it.
        # However, FastAPI handles HTTPExceptions in WS deps by closing the connection.
        raise HTTPException(status_code=401, detail="Not authenticated")

    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
        user_id = payload.get("sub")
        session_id = payload.get("session_id")
        
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid token")
    except JWTError as e:
        logger.warning("JWT decoding failed for WS", error=str(e))
        raise HTTPException(status_code=401, detail="Invalid token")

    user = await user_crud.get_by_id(db, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if session_id:
        is_valid = await SessionManager.validate_user_session(db, user, session_id)
        if not is_valid:
            raise HTTPException(status_code=401, detail="Session invalid")

    return user


async def get_current_active_user_ws(
    current_user: User = Depends(get_current_user_ws),
) -> User:
    if not current_user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    return current_user


async def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    if not current_user.is_active:
        logger.warning(
            "Inactive user attempted access",
            user_id=current_user.id,
        )
        raise HTTPException(status_code=400, detail="Inactive user")
    return current_user


async def admin_required(current_user: User = Depends(get_current_active_user)) -> User:
    if not current_user.is_admin():
        logger.warning(
            "Non-admin user tried to access admin route",
            user_id=current_user.id,
        )
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user


async def admin_or_subadmin_required(
    current_user: User = Depends(get_current_active_user),
) -> User:
    """
    Allow access to both admins and subadmins.
    """
    if current_user.role not in ("admin", "user"):
        logger.warning(
            "Non-admin/non-subadmin user tried to access restricted route",
            user_id=current_user.id,
            role=current_user.role,
        )
        raise HTTPException(
            status_code=403, detail="Admin or subadmin access required"
        )
    return current_user