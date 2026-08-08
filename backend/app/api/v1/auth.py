"""Authentication API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from asyncpg import PostgresError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import AuthService
from app.db.session import get_db
from app.logging import logger
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.auth.dependencies import get_current_user
from app.models.user import User

router = APIRouter(prefix="/auth", tags=["authentication"])


def _raise_auth_storage_error() -> None:
    """Raise a consistent service-unavailable error for auth storage failures."""
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Authentication service is temporarily unavailable. Verify database connectivity and credentials.",
    )


@router.post("/register", response_model=TokenResponse)
async def register(
    request: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Register a new user account.
    
    Args:
        request: Registration details
        db: Database session
        
    Returns:
        Token response with access and refresh tokens
    """
    try:
        auth_service = AuthService(db)
        return await auth_service.register(request)
    except ValueError as e:
        logger.warning("registration_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except (SQLAlchemyError, PostgresError) as e:
        logger.exception("registration_db_error", error=str(e))
        _raise_auth_storage_error()
    except Exception as e:
        logger.exception("registration_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Registration failed",
        )


@router.post("/login", response_model=TokenResponse)
async def login(
    request: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Login user and get access tokens.
    
    Args:
        request: Login credentials
        db: Database session
        
    Returns:
        Token response with access and refresh tokens
    """
    try:
        auth_service = AuthService(db)
        return await auth_service.login(request.email, request.password)
    except ValueError as e:
        logger.warning("login_failed", email=request.email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    except (SQLAlchemyError, PostgresError) as e:
        logger.exception("login_db_error", error=str(e))
        _raise_auth_storage_error()
    except Exception as e:
        logger.exception("login_error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Login failed",
        )


@router.get("/me", response_model=UserResponse)
async def get_current_user_profile(
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    """Get current user profile.
    
    Args:
        current_user: Current authenticated user
        
    Returns:
        User profile information
    """
    return UserResponse(
        id=current_user.id,
        username=current_user.username,
        email=current_user.email,
        full_name=current_user.full_name,
        created_at=current_user.created_at.isoformat(),
        updated_at=current_user.updated_at.isoformat(),
    )
