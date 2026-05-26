import logging

from fastapi import APIRouter, Depends, HTTPException

from auth import require_hospital_admin
from config import HOSPITAL_ADMIN_EMAIL
from database import get_hospital_pool, get_users_pool

logger = logging.getLogger("medical")
router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/users")
async def get_all_users(current_user=Depends(require_hospital_admin)):
    """Return all users from the users DB (read-only, admin view)."""
    try:
        async with get_users_pool().acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT id, role, is_active, created_at, last_login_at
                FROM users
                ORDER BY created_at DESC
                """
            )
        logger.info(f"[ADMIN] Fetched {len(rows)} users")
        return {"users": [dict(r) for r in rows]}
    except Exception as e:
        logger.error(f"[ADMIN] Error fetching users: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to fetch users")


@router.get("/permissions")
async def get_hospital_permissions(current_user=Depends(require_hospital_admin)):
    """Return hospital chat permissions for all users."""
    try:
        async with get_hospital_pool().acquire() as conn:
            rows = await conn.fetch(
                "SELECT user_id, has_access, granted_by, granted_at FROM hospital_chat_permissions"
            )
        return {"permissions": [dict(r) for r in rows]}
    except Exception as e:
        logger.error(f"Error fetching permissions: {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch permissions")


@router.post("/permissions/grant/{user_id}")
async def grant_hospital_access(
    user_id: str, current_user=Depends(require_hospital_admin)
):
    """Grant hospital chat access to a user."""
    try:
        async with get_hospital_pool().acquire() as conn:
            await conn.execute(
                """
                INSERT INTO hospital_chat_permissions
                    (user_id, has_access, granted_by, granted_at, updated_at)
                VALUES ($1, TRUE, $2, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                ON CONFLICT (user_id) DO UPDATE
                    SET has_access  = TRUE,
                        granted_by  = EXCLUDED.granted_by,
                        updated_at  = CURRENT_TIMESTAMP
                """,
                user_id, str(current_user.id),
            )
        return {"message": "Access granted successfully"}
    except Exception as e:
        logger.error(f"Error granting access: {e}")
        raise HTTPException(status_code=500, detail="Failed to grant access")


@router.post("/permissions/revoke/{user_id}")
async def revoke_hospital_access(
    user_id: str, current_user=Depends(require_hospital_admin)
):
    """Revoke hospital chat access from a user."""
    if user_id == HOSPITAL_ADMIN_EMAIL:
        raise HTTPException(status_code=400, detail="Cannot revoke admin access")

    try:
        async with get_hospital_pool().acquire() as conn:
            await conn.execute(
                "DELETE FROM hospital_chat_permissions WHERE user_id = $1",
                user_id,
            )
        return {"message": "Access revoked successfully"}
    except Exception as e:
        logger.error(f"Error revoking access: {e}")
        raise HTTPException(status_code=500, detail="Failed to revoke access")