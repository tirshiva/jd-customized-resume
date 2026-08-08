"""Resume management service."""

import uuid
from typing import Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.logging import logger
from app.models.resume import Resume


class ResumeService:
    """Handle resume storage and retrieval."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def upload_resume(
        self,
        user_id: UUID,
        name: str,
        content: str,
        file_name: Optional[str] = None,
    ) -> Resume:
        """Upload or create a new resume for user.
        
        Args:
            user_id: User ID
            name: Display name for resume
            content: Resume text content
            file_name: Original file name if uploaded
            
        Returns:
            Created Resume object
        """
        resume_id = uuid.uuid4()
        resume = Resume(
            id=resume_id,
            user_id=user_id,
            name=name,
            raw_content=content,
            file_name=file_name,
            is_default=False,
        )
        self.db.add(resume)
        await self.db.commit()
        await self.db.refresh(resume)

        logger.info(
            "resume_uploaded",
            resume_id=str(resume_id),
            user_id=str(user_id),
            name=name,
        )
        return resume

    async def list_user_resumes(self, user_id: UUID) -> list[Resume]:
        """List all resumes for a user.
        
        Args:
            user_id: User ID
            
        Returns:
            List of Resume objects
        """
        result = await self.db.execute(
            select(Resume).where(Resume.user_id == user_id).order_by(Resume.created_at.desc())
        )
        return result.scalars().all()

    async def get_resume(self, resume_id: UUID, user_id: UUID) -> Optional[Resume]:
        """Get a specific resume (verify user ownership).
        
        Args:
            resume_id: Resume ID
            user_id: User ID (for authorization)
            
        Returns:
            Resume object or None if not found or unauthorized
        """
        result = await self.db.execute(
            select(Resume).where((Resume.id == resume_id) & (Resume.user_id == user_id))
        )
        return result.scalars().first()

    async def delete_resume(self, resume_id: UUID, user_id: UUID) -> bool:
        """Delete a resume (verify user ownership).
        
        Args:
            resume_id: Resume ID
            user_id: User ID (for authorization)
            
        Returns:
            True if deleted, False if not found
        """
        resume = await self.get_resume(resume_id, user_id)
        if not resume:
            return False

        await self.db.delete(resume)
        await self.db.commit()

        logger.info(
            "resume_deleted",
            resume_id=str(resume_id),
            user_id=str(user_id),
        )
        return True

    async def set_default_resume(self, resume_id: UUID, user_id: UUID) -> Optional[Resume]:
        """Set a resume as default for user (only one per user).
        
        Args:
            resume_id: Resume ID
            user_id: User ID
            
        Returns:
            Updated Resume object or None if not found
        """
        resume = await self.get_resume(resume_id, user_id)
        if not resume:
            return None

        # Unset previous default
        result = await self.db.execute(
            select(Resume).where(
                (Resume.user_id == user_id) & (Resume.is_default == True)
            )
        )
        prev_default = result.scalars().first()
        if prev_default:
            prev_default.is_default = False

        resume.is_default = True
        await self.db.commit()
        await self.db.refresh(resume)

        logger.info(
            "default_resume_set",
            resume_id=str(resume_id),
            user_id=str(user_id),
        )
        return resume

    async def get_default_resume(self, user_id: UUID) -> Optional[Resume]:
        """Get user's default resume.
        
        Args:
            user_id: User ID
            
        Returns:
            Default Resume object or None
        """
        result = await self.db.execute(
            select(Resume).where(
                (Resume.user_id == user_id) & (Resume.is_default == True)
            )
        )
        return result.scalars().first()
