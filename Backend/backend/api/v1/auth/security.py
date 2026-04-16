from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any
from jose import jwt
from core.config import settings
import structlog
from passlib.context import CryptContext

logger = structlog.get_logger()

import hashlib
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    hashed = pwd_context.hash(password)
    print("hashed password:", hashed)
    logger.info("Password hashed")
    return hashed


def verify_password_hash(frontend_hash: str, stored_hash: str) -> bool:
    """Verify SHA256 hash from frontend matches stored hash"""
    valid = pwd_context.verify(frontend_hash, stored_hash)
    if valid:
        logger.info("Password hash verified successfully")
    else:
        logger.warning("Password hash verification failed")
    return valid


def _create_token(data: Dict[str, Any], expires_in: timedelta) -> str:
    to_encode = data.copy()
    to_encode["exp"] = datetime.now(timezone.utc) + expires_in
    token = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    logger.info(
        "JWT token created",
        data={k: v for k, v in data.items() if k != "password"},
        expires_in=str(expires_in),
    )
    return token


def create_access_token(
    data: Dict[str, Any], expires: Optional[timedelta] = None
) -> str:
    return _create_token(data, expires or timedelta(minutes=60))


def create_refresh_token(
    data: Dict[str, Any], expires: Optional[timedelta] = None
) -> str:
    return _create_token(data, expires or timedelta(days=7))
