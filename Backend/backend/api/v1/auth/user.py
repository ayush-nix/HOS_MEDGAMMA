from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from api.v1.auth.models import User
from api.v1.auth.security import hash_password, verify_password_hash,hash_password
from api.v1.auth.login_security import LoginSecurity
import structlog

logger = structlog.get_logger()


class UserCRUD:
    async def get_by_id(self, db: AsyncSession, user_id: str) -> User | None:
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if user:
            logger.info("User fetched by ID", user_id=user_id)
        else:
            logger.warning("No user found by ID", user_id=user_id)
        return user

    async def create_user(self, db: AsyncSession, data) -> User:
        """Create user with SHA256 hash from frontend"""
        # Check if user with this ID already exists
        existing_user = await self.get_by_id(db, data.id)
        if existing_user:
            logger.warning("User with ID already exists", user_id=data.id)
            raise ValueError(f"User with ID {data.id} already exists")
        
        user = User(
            id=data.id,
            password=hash_password(data.password),  # Store SHA256 directly
            role=data.role,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        logger.info("User created", user_id=user.id, role=user.role)
        return user

    async def update_password(
        self, db: AsyncSession, user_id: str, new_password_hash: str
    ) -> User | None:
        """Update password with SHA256 hash from frontend"""
        user = await self.get_by_id(db, user_id)
        if not user:
            logger.warning("Password update failed - user not found", user_id=user_id)
            return None
        user.password = hash_password(new_password_hash)
        await db.commit()
        await db.refresh(user)
        logger.info("User password updated", user_id=user_id)
        return user

    async def update_role(
        self, db: AsyncSession, user_id: str, new_role: str
    ) -> User | None:
        """Update user role (e.g., when SAML provides different role)"""
        user = await self.get_by_id(db, user_id)
        if not user:
            logger.warning("Role update failed - user not found", user_id=user_id)
            return None
        if user.role != new_role:
            old_role = user.role
            user.role = new_role
            await db.commit()
            await db.refresh(user)
            logger.info("User role updated", user_id=user_id, old_role=old_role, new_role=new_role)
        return user

    async def authenticate(
        self, db: AsyncSession, user_id: str, password_hash: str
    ) -> User | None:
        """Authenticate user with SHA256 hash and lockout checks"""
        user = await self.get_by_id(db, user_id)
        if not user:
            logger.warning("Authentication failed - user not found", user_id=user_id)
            return None

        # Check if account is locked
        is_locked, lock_message = await LoginSecurity.check_account_lockout(db, user)
        if is_locked:
            logger.warning(
                "Login attempt blocked - account locked",
                user_id=user.id,
                message=lock_message
            )
            return None

        # Verify SHA256 hash from frontend
        if not verify_password_hash(password_hash, user.password):
            await LoginSecurity.record_failed_attempt(db, user)
            logger.warning(
                "Authentication failed - incorrect password",
                user_id=user.id
            )
            return None

        # Reset failed attempts on successful login
        await LoginSecurity.reset_failed_attempts(db, user)
        logger.info("Authentication successful", user_id=user.id)
        return user

    async def get_all_users(self, db: AsyncSession) -> list[User]:
        result = await db.execute(select(User))
        users = result.scalars().all()
        logger.info("Fetched all users", count=len(users))
        return users

    async def delete_user(self, db: AsyncSession, user_id: str) -> str:
        user = await self.get_by_id(db, user_id)
        if not user:
            logger.warning("User deletion failed - user not found", user_id=user_id)
            return "User not found"
        if user.role == "admin":
            logger.warning(
                "Attempted to delete admin user", user_id=user_id
            )
            return "Cannot delete an admin user"
        await db.delete(user)
        await db.commit()
        logger.info("User deleted", user_id=user_id)
        return "User deleted successfully"


user_crud = UserCRUD()