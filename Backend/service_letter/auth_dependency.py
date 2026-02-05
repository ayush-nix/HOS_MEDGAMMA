"""
JWT authentication dependency for service_letter service.
Extracts user_id from JWT token without calling auth service.
"""
from fastapi import Depends, HTTPException, Request, status
from jose import jwt, JWTError
from typing import Dict, Any
import os


def get_token_from_request(request: Request) -> str:
    """Extract JWT token from request cookies or Authorization header."""
    # Try cookie first (your current setup)
    token = request.cookies.get("access_token")
    if token:
        return token
    
    # Try Authorization header (Bearer token)
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        return auth_header.split(" ")[1]
    
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="No authentication token provided"
    )


def decode_jwt_payload(token: str) -> Dict[str, Any]:
    """Decode and validate JWT token."""
    # Read directly from environment variables (must match auth service SECRET_KEY and ALGORITHM)
    secret_key = os.getenv("SECRET_KEY", "")
    algorithm = os.getenv("ALGORITHM", "HS256")
    
    if not secret_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="SECRET_KEY not configured"
        )
    
    try:
        payload = jwt.decode(token, secret_key, algorithms=[algorithm])
        return payload
    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {str(e)}"
        )


async def get_current_user_id(request: Request) -> str:
    """
    FastAPI dependency that extracts user_id from JWT token.
    Use this in your endpoints instead of passing user_id as parameter.
    
    Example:
        @router.post("/sender-info")
        async def create_sender_info(
            name: str = Form(...),
            user_id: int = Depends(get_current_user_id)
        ):
            ...
    """
    token = get_token_from_request(request)
    payload = decode_jwt_payload(token)
    
    # In the new auth system, 'sub' contains the user_id (as string)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing user_id"
        )
    
    return user_id







