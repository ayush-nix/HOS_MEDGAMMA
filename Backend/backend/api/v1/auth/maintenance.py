from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel

from db.session import get_db
from api.v1.auth.models import SystemSettings, User
from api.v1.auth.dependencies import admin_required
from api.v1.utils.timezone import utc_now, utc_now_iso
import structlog

logger = structlog.get_logger()

router = APIRouter(prefix="/api/v1/auth")

_DEFAULT_MESSAGE = (
    "We are currently performing scheduled maintenance. "
    "Please check back shortly."
)

# In-memory cache — avoids a DB round-trip on every request
_maintenance_cache: dict = {
    "enabled": False,
    "message": _DEFAULT_MESSAGE,
    "updated_by": None,
    "updated_at": None,
}


class MaintenanceConfig(BaseModel):
    maintenance_mode: bool
    message: str = _DEFAULT_MESSAGE


async def load_maintenance_state_from_db(db: AsyncSession) -> None:
    """Called once on application startup to populate the in-memory cache."""
    try:
        result = await db.execute(
            select(SystemSettings).where(SystemSettings.key == "maintenance_mode")
        )
        setting = result.scalar_one_or_none()
        if setting:
            _maintenance_cache["enabled"] = setting.value == "true"
            _maintenance_cache["message"] = setting.message or _DEFAULT_MESSAGE
            _maintenance_cache["updated_by"] = setting.updated_by
            _maintenance_cache["updated_at"] = setting.updated_at
        logger.info(
            "Maintenance state loaded from DB",
            enabled=_maintenance_cache["enabled"],
        )
    except Exception as exc:
        logger.error(f"Failed to load maintenance state from DB: {exc}")


def is_maintenance_enabled() -> bool:
    """Fast in-memory check used by the backend middleware."""
    return _maintenance_cache["enabled"]


@router.get("/maintenance/status")
async def get_maintenance_status():
    """
    Public endpoint — no auth required.
    Returns the current maintenance mode flag and the message shown to users.
    """
    return {
        "maintenance_mode": _maintenance_cache["enabled"],
        "message": _maintenance_cache["message"],
        "updated_by": _maintenance_cache["updated_by"],
        "updated_at": (
            _maintenance_cache["updated_at"].isoformat().replace("+00:00", "Z")
            if _maintenance_cache["updated_at"]
            else None
        ),
    }


@router.post("/maintenance/configure")
async def configure_maintenance(
    config: MaintenanceConfig,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(admin_required),
):
    """
    Admin-only endpoint — enables or disables maintenance mode and sets
    the message displayed to users on the maintenance page.
    """
    now = utc_now()

    result = await db.execute(
        select(SystemSettings).where(SystemSettings.key == "maintenance_mode")
    )
    setting = result.scalar_one_or_none()

    if setting:
        setting.value = "true" if config.maintenance_mode else "false"
        setting.message = config.message
        setting.updated_by = current_user.id
        setting.updated_at = now
    else:
        setting = SystemSettings(
            key="maintenance_mode",
            value="true" if config.maintenance_mode else "false",
            message=config.message,
            updated_by=current_user.id,
            updated_at=now,
        )
        db.add(setting)

    await db.commit()

    # Immediately update in-memory cache so new requests see the change at once
    _maintenance_cache["enabled"] = config.maintenance_mode
    _maintenance_cache["message"] = config.message
    _maintenance_cache["updated_by"] = current_user.id
    _maintenance_cache["updated_at"] = now

    logger.info(
        "Maintenance mode updated",
        enabled=config.maintenance_mode,
        updated_by=current_user.id,
    )

    return {
        "maintenance_mode": config.maintenance_mode,
        "message": config.message,
        "updated_by": current_user.id,
        "updated_at": now.isoformat().replace("+00:00", "Z"),
    }
