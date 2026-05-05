# api/v1/auth/login_security.py
from datetime import datetime, timedelta, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import update
from api.v1.auth.models import User
import structlog

logger = structlog.get_logger()

class LoginSecurity:
    MAX_ATTEMPTS = 5
    LOCKOUT_DURATION = timedelta(minutes=15)

    @staticmethod
    async def check_account_lockout(db: AsyncSession, user: User) -> tuple[bool, str]:
        """Check if account is locked due to failed attempts"""
        if not user.locked_until:
            return False, ""
        
        now = datetime.now(timezone.utc)
        if now < user.locked_until:
            remaining = (user.locked_until - now).total_seconds() / 60
            message = f"Account locked. Try again in {int(remaining)} minutes."
            return True, message
        
        # Lockout period expired, reset
        await LoginSecurity.reset_failed_attempts(db, user)
        return False, ""

    @staticmethod
    async def record_failed_attempt(db: AsyncSession, user: User):
        """Record a failed login attempt and lock if needed"""
        new_attempts = (user.failed_login_attempts or 0) + 1
        
        update_values = {"failed_login_attempts": new_attempts}
        
        if new_attempts >= LoginSecurity.MAX_ATTEMPTS:
            update_values["locked_until"] = datetime.now(timezone.utc) + LoginSecurity.LOCKOUT_DURATION
            logger.warning(
                "Account locked due to failed attempts",
                user_id=user.id,
                attempts=new_attempts
            )
        
        stmt = update(User).where(User.id == user.id).values(**update_values)
        await db.execute(stmt)
        await db.commit()

    @staticmethod
    async def reset_failed_attempts(db: AsyncSession, user: User):
        """Reset failed attempts after successful login"""
        stmt = (
            update(User)
            .where(User.id == user.id)
            .values(failed_login_attempts=0, locked_until=None)
        )
        await db.execute(stmt)
        await db.commit()