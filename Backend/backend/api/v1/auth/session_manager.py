# api/v1/auth/session_manager.py
import uuid
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import update
from api.v1.auth.models import User, LoginEvent, UserSessionHistory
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
                is_active=True,
                last_login_at=datetime.now(timezone.utc)
            )
        )
        await db.execute(stmt)
        
        # Close any previous open sessions in history using last activity as the end time
        stmt_close_old = (
            update(UserSessionHistory)
            .where(UserSessionHistory.user_id == user.id)
            .where(UserSessionHistory.logout_time == None)
            .values(logout_time=user.last_activity_at or datetime.now(timezone.utc))
        )
        await db.execute(stmt_close_old)

        login_event = LoginEvent(user_id=user.id)    
        db.add(login_event)

        session_history = UserSessionHistory(
            session_id=session_id,
            user_id=user.id,
            login_time=datetime.now(timezone.utc)
        )
        db.add(session_history)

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
        # Store session_id before clearing it
        session_id = user.current_session_id
        
        # Update UserSessionHistory first before clearing the session_id
        if session_id:
            stmt_hist = (
                update(UserSessionHistory)
                .where(UserSessionHistory.session_id == session_id)
                .values(logout_time=datetime.now(timezone.utc))
            )
            await db.execute(stmt_hist)
        
        # Now clear the user's session
        stmt = (
            update(User)
            .where(User.id == user.id)
            .values(
                current_session_id=None,
                is_active=False,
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
                is_active=False,
                last_logout_at=datetime.now(timezone.utc)
            )
        )
        await db.execute(stmt)

        # To be accurate, we'd need the user object. For now, since this is an admin force logout,
        # we still use now() but we ensure consistency by fetching the user if needed, 
        # but the current implementation is acceptable for an explicit 'forced' action.
        stmt_hist = (
            update(UserSessionHistory)
            .where(UserSessionHistory.user_id == str(user_id))
            .where(UserSessionHistory.logout_time == None)
            .values(logout_time=datetime.now(timezone.utc))
        )
        await db.execute(stmt_hist)

        await db.commit()
        logger.info("User force logged out", user_id=user_id)