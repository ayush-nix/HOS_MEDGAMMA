import logging
from fastapi import Depends, HTTPException, Request
from jose import jwt

from config import HOSPITAL_ADMIN_EMAIL, SECRET_KEY, ALGORITHM
from database import get_hospital_pool

logger = logging.getLogger("medical")


# ── User class definition ──────────────────────────────────────
class _User:
    def __init__(self, user_id: str, role: str = "user"):
        self.id = user_id
        self.role = role

    def is_admin(self):
        return self.id == HOSPITAL_ADMIN_EMAIL


# ── Current-user resolver ──────────────────────────────────────
async def get_current_user(request: Request):
    """Get current user from JWT token in cookies"""
    token = request.cookies.get("access_token")

    if not token:
        logger.warning("No access_token found in cookies")
        raise HTTPException(status_code=401, detail="Not authenticated")

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("sub")

        if not user_id:
            logger.warning("JWT token missing 'sub' field")
            raise HTTPException(status_code=401, detail="Invalid token: missing user identifier")

        return _User(user_id=user_id)

    except jwt.JWTError as e:
        logger.warning(f"JWT decode failed: {e}")
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    except Exception as e:
        logger.error(f"Unexpected error during token validation: {e}")
        raise HTTPException(status_code=401, detail="Authentication failed")


# ── Dependency guards ──────────────────────────────────────────
def require_admin(current_user=Depends(get_current_user)):
    """Require admin role"""
    if not current_user.is_admin():
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user


def require_hospital_admin(current_user=Depends(get_current_user)):
    """Require hospital admin permissions"""
    user_id = str(current_user.id)
    logger.info(f"[ADMIN CHECK] user_id={user_id}, required={HOSPITAL_ADMIN_EMAIL}")
    if user_id != HOSPITAL_ADMIN_EMAIL:
        logger.warning(f"[ADMIN CHECK] DENIED for user_id={user_id}")
        raise HTTPException(status_code=403, detail="Hospital admin access required")
    logger.info(f"[ADMIN CHECK] GRANTED for user_id={user_id}")
    return current_user


async def require_hospital_chat_access(current_user=Depends(get_current_user)):
    """Check if user has access to hospital chat"""
    user_id = str(current_user.id)

    # Admin always has access
    if user_id == HOSPITAL_ADMIN_EMAIL:
        logger.info(f"[CHAT ACCESS] Admin user {user_id} - auto-granted")
        return current_user

    async with get_hospital_pool().acquire() as conn:
        row = await conn.fetchrow(
            "SELECT has_access FROM hospital_chat_permissions WHERE user_id = $1",
            user_id,
        )
        if not row or not row["has_access"]:
            logger.warning(f"[CHAT ACCESS] DENIED for user_id={user_id} (row={row})")
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to access the Hospital Chat. "
                "Please contact the Hospital Admin.",
            )
        logger.info(f"[CHAT ACCESS] GRANTED for user_id={user_id}")

    return current_user