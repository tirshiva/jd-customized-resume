"""JWT token utilities for authentication."""

from datetime import datetime, timedelta
from typing import Any, Optional
from uuid import UUID

from jose import JWTError, jwt

from app.config import Settings
from app.logging import logger


def create_access_token(
    subject: str | UUID,
    expires_delta: Optional[timedelta] = None,
    settings: Optional[Settings] = None,
) -> str:
    """Create a JWT access token.
    
    Args:
        subject: User ID to encode in token
        expires_delta: Optional custom expiration time
        settings: Settings object with secret key
        
    Returns:
        Encoded JWT token
    """
    if settings is None:
        from app.config import get_settings
        settings = get_settings()

    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(hours=24)

    to_encode = {"exp": expire, "sub": str(subject)}
    encoded_jwt = jwt.encode(
        to_encode,
        settings.jwt_secret_key,
        algorithm="HS256",
    )
    return encoded_jwt


def decode_access_token(
    token: str,
    settings: Optional[Settings] = None,
) -> Optional[str]:
    """Decode and validate a JWT access token.
    
    Args:
        token: JWT token to decode
        settings: Settings object with secret key
        
    Returns:
        Decoded subject (user ID) or None if invalid
    """
    if settings is None:
        from app.config import get_settings
        settings = get_settings()

    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=["HS256"],
        )
        subject: str = payload.get("sub")
        if subject is None:
            return None
        return subject
    except JWTError as e:
        logger.warning("jwt_decode_failed", error=str(e))
        return None


def create_refresh_token(
    subject: str | UUID,
    settings: Optional[Settings] = None,
) -> str:
    """Create a JWT refresh token (longer expiration).
    
    Args:
        subject: User ID to encode in token
        settings: Settings object with secret key
        
    Returns:
        Encoded JWT refresh token
    """
    return create_access_token(
        subject=subject,
        expires_delta=timedelta(days=30),
        settings=settings,
    )
