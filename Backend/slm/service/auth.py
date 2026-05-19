"""JWT auth for the SLM service.

Replicates the core backend's cookie-based auth so the browser's existing
access_token works here without any change on the frontend.
"""
import os

from fastapi import HTTPException, Request, status
from jose import jwt, JWTError

SECRET_KEY = os.getenv("SECRET_KEY", "")
if not SECRET_KEY:
    raise ValueError("SECRET_KEY is not set")
ALGORITHM = os.getenv("ALGORITHM", "HS256")


class AuthUser:
    __slots__ = ("id", "email", "session_id")

    def __init__(self, id: str, email: str | None = None, session_id: str | None = None):
        self.id = id
        self.email = email
        self.session_id = session_id


async def get_current_active_user(request: Request) -> AuthUser:
    token = request.cookies.get("access_token")
    if not token:
        auth_header = request.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header.split(" ", 1)[1].strip()

    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")

    try:
        payload = jwt.decode(
            token, SECRET_KEY, algorithms=[ALGORITHM]
        )
    except JWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token payload")

    return AuthUser(
        id=str(user_id),
        email=payload.get("email"),
        session_id=payload.get("session_id"),
    )
