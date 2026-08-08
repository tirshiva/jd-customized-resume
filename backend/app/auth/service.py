"""Authentication service for user registration and login."""

import uuid
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.auth.jwt import create_access_token, create_refresh_token
from app.auth.password import hash_password, verify_password
from app.logging import logger
from app.models.user import User
from app.schemas.auth import RegisterRequest, TokenResponse


class AuthService:
    """Handle user authentication operations."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def register(self, request: RegisterRequest) -> TokenResponse:
        """Register a new user.
        
        Args:
            request: Registration request with username, email, password
            
        Returns:
            Token response with access/refresh tokens
            
        Raises:
            ValueError: If username or email already exists
        """
        # Check if user exists
        existing = await self.db.execute(
            select(User).where(
                (User.username == request.username) | (User.email == request.email)
            )
        )
        if existing.scalars().first():
            raise ValueError("Username or email already exists")

        # Create new user
        user_id = uuid.uuid4()
        user = User(
            id=user_id,
            username=request.username,
            email=request.email,
            password_hash=hash_password(request.password),
            full_name=request.full_name,
        )
        self.db.add(user)
        await self.db.commit()
        await self.db.refresh(user)

        logger.info("user_registered", user_id=str(user_id), username=request.username)

        # Generate tokens
        access_token = create_access_token(str(user_id))
        refresh_token = create_refresh_token(str(user_id))

        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            user_id=str(user_id),
            username=user.username,
            email=user.email,
            full_name=user.full_name,
        )

    async def login(self, email: str, password: str) -> TokenResponse:
        """Authenticate user and generate tokens.
        
        Args:
            email: User email
            password: Plain text password
            
        Returns:
            Token response with access/refresh tokens
            
        Raises:
            ValueError: If credentials are invalid
        """
        # Find user by email
        result = await self.db.execute(select(User).where(User.email == email))
        user = result.scalars().first()

        if not user or not verify_password(password, user.password_hash):
            logger.warning("login_failed", email=email)
            raise ValueError("Invalid email or password")

        logger.info("user_login", user_id=str(user.id), email=email)

        # Generate tokens
        access_token = create_access_token(str(user.id))
        refresh_token = create_refresh_token(str(user.id))

        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            user_id=str(user.id),
            username=user.username,
            email=user.email,
            full_name=user.full_name,
        )

    async def get_user_by_id(self, user_id: str) -> Optional[User]:
        """Get user by ID.
        
        Args:
            user_id: User UUID as string
            
        Returns:
            User object or None if not found
        """
        try:
            result = await self.db.execute(
                select(User).where(User.id == uuid.UUID(user_id))
            )
            return result.scalars().first()
        except (ValueError, TypeError):
            return None
