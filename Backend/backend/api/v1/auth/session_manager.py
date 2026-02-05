# api/v1/auth/session_manager.py
import uuid
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import update
from api.v1.auth.models import User, LoginEvent
import structlog

logger = structlog.get_logger()


class SessionManager:
    @staticmethod
    async def create_user_session(db: AsyncSession, user: User) -> str:
        """Create a new session for user and invalidate previous sessions"""
        session_id = str(uuid.uuid4())
        
        # Update user with new session
        stmt = (
            update(User)
            .where(User.id == user.id)
            .values(
                current_session_id=session_id,
                last_login_at=datetime.now(timezone.utc)
            )
        )
        await db.execute(stmt)
        login_event = LoginEvent(user_id=user.id)    
        db.add(login_event)                          
        await db.commit()
        
        logger.info("New session created", user_id=user.id, session_id=session_id)
        return session_id

    @staticmethod
    async def validate_user_session(db: AsyncSession, user: User, session_id: str) -> bool:
        """Validate if the session is still active"""
        if not user.current_session_id:
            logger.warning("No active session for user", user_id=user.id)
            return False
        
        is_valid = user.current_session_id == session_id
        if not is_valid:
            logger.warning(
                "Session validation failed", 
                user_id=user.id, 
                expected_session=user.current_session_id, 
                provided_session=session_id
            )
        else:
            logger.info("Session validated successfully", user_id=user.id)
        return is_valid

    @staticmethod
    async def invalidate_user_session(db: AsyncSession, user: User):
        """Invalidate user's current session (logout)"""
        stmt = (
            update(User)
            .where(User.id == user.id)
            .values(
                current_session_id=None,
                last_logout_at=datetime.now(timezone.utc)
            )
        )
        await db.execute(stmt)
        await db.commit()
        logger.info("User session invalidated", user_id=user.id)

    @staticmethod
    async def force_logout_user(db: AsyncSession, user_id: int):
        """Force logout a user (admin function)"""
        stmt = (
            update(User)
            .where(User.id == user_id)
            .values(
                current_session_id=None,
                last_logout_at=datetime.now(timezone.utc)
            )
        )
        await db.execute(stmt)
        await db.commit()
        logger.info("User force logged out", user_id=user_id)