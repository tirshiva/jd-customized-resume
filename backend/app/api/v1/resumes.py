"""Resume management API endpoints."""

import io
from pathlib import Path

from docx import Document as DocxDocument
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pypdf import PdfReader
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.db.session import get_db
from app.logging import logger
from app.models.user import User
from app.schemas.resume import ResumeDetailResponse, ResumeResponse, ResumeUploadRequest
from app.services.resume_service import ResumeService

router = APIRouter(prefix="/resumes", tags=["resumes"])


def _extract_text_from_uploaded_file(file_name: str, content: bytes) -> str:
    suffix = Path(file_name).suffix.lower()

    if suffix == ".txt":
        return content.decode("utf-8")

    if suffix == ".pdf":
        reader = PdfReader(io.BytesIO(content))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages)

    if suffix == ".docx":
        document = DocxDocument(io.BytesIO(content))
        return "\n".join(paragraph.text for paragraph in document.paragraphs)

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Unsupported file type. Use .txt, .pdf, or .docx",
    )


@router.post("", response_model=ResumeResponse)
async def upload_resume(
    request: ResumeUploadRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ResumeResponse:
    """Upload a new resume for user.
    
    Args:
        request: Resume upload details
        current_user: Authenticated user
        db: Database session
        
    Returns:
        Created resume information
    """
    try:
        resume_service = ResumeService(db)
        resume = await resume_service.upload_resume(
            user_id=current_user.id,
            name=request.name,
            content=request.content,
        )
        return ResumeResponse(
            id=resume.id,
            user_id=resume.user_id,
            name=resume.name,
            file_name=resume.file_name,
            is_default=resume.is_default,
            created_at=resume.created_at.isoformat(),
            updated_at=resume.updated_at.isoformat(),
        )
    except Exception as e:
        logger.exception("resume_upload_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to upload resume",
        )


@router.post("/upload", response_model=ResumeResponse)
async def upload_resume_file(
    name: str = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ResumeResponse:
    """Upload resume from file.
    
    Args:
        name: Display name for resume
        file: Resume file (txt, pdf, docx)
        current_user: Authenticated user
        db: Database session
        
    Returns:
        Created resume information
    """
    try:
        if not file.filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file must include a filename",
            )

        content = await file.read()
        if not content:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty",
            )

        try:
            text_content = _extract_text_from_uploaded_file(file.filename, content)
        except UnicodeDecodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Text files must be UTF-8 encoded",
            ) from exc
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to extract text from uploaded file",
            ) from exc

        if len(text_content.strip()) < 10:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Extracted resume text is too short",
            )

        resume_service = ResumeService(db)
        resume = await resume_service.upload_resume(
            user_id=current_user.id,
            name=name,
            content=text_content,
            file_name=file.filename,
        )

        logger.info(
            "resume_file_uploaded",
            user_id=str(current_user.id),
            filename=file.filename,
        )

        return ResumeResponse(
            id=resume.id,
            user_id=resume.user_id,
            name=resume.name,
            file_name=resume.file_name,
            is_default=resume.is_default,
            created_at=resume.created_at.isoformat(),
            updated_at=resume.updated_at.isoformat(),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("resume_file_upload_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to upload resume file",
        )


@router.get("", response_model=list[ResumeResponse])
async def list_resumes(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ResumeResponse]:
    """List all resumes for authenticated user.
    
    Args:
        current_user: Authenticated user
        db: Database session
        
    Returns:
        List of user's resumes
    """
    try:
        resume_service = ResumeService(db)
        resumes = await resume_service.list_user_resumes(current_user.id)
        return [
            ResumeResponse(
                id=r.id,
                user_id=r.user_id,
                name=r.name,
                file_name=r.file_name,
                is_default=r.is_default,
                created_at=r.created_at.isoformat(),
                updated_at=r.updated_at.isoformat(),
            )
            for r in resumes
        ]
    except Exception as e:
        logger.exception("list_resumes_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list resumes",
        )


@router.get("/{resume_id}", response_model=ResumeDetailResponse)
async def get_resume(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ResumeDetailResponse:
    """Get specific resume with full content.
    
    Args:
        resume_id: Resume ID
        current_user: Authenticated user
        db: Database session
        
    Returns:
        Resume with full content
    """
    try:
        from uuid import UUID
        resume_service = ResumeService(db)
        resume = await resume_service.get_resume(UUID(resume_id), current_user.id)
        if not resume:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Resume not found",
            )
        return ResumeDetailResponse(
            id=resume.id,
            user_id=resume.user_id,
            name=resume.name,
            file_name=resume.file_name,
            is_default=resume.is_default,
            raw_content=resume.raw_content,
            created_at=resume.created_at.isoformat(),
            updated_at=resume.updated_at.isoformat(),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("get_resume_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve resume",
        )


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_resume(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a resume.
    
    Args:
        resume_id: Resume ID
        current_user: Authenticated user
        db: Database session
    """
    try:
        from uuid import UUID
        resume_service = ResumeService(db)
        deleted = await resume_service.delete_resume(UUID(resume_id), current_user.id)
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Resume not found",
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("delete_resume_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete resume",
        )


@router.post("/{resume_id}/set-default", response_model=ResumeResponse)
async def set_default_resume(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ResumeResponse:
    """Set resume as default for user.
    
    Args:
        resume_id: Resume ID
        current_user: Authenticated user
        db: Database session
        
    Returns:
        Updated resume
    """
    try:
        from uuid import UUID
        resume_service = ResumeService(db)
        resume = await resume_service.set_default_resume(UUID(resume_id), current_user.id)
        if not resume:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Resume not found",
            )
        return ResumeResponse(
            id=resume.id,
            user_id=resume.user_id,
            name=resume.name,
            file_name=resume.file_name,
            is_default=resume.is_default,
            created_at=resume.created_at.isoformat(),
            updated_at=resume.updated_at.isoformat(),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("set_default_resume_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to set default resume",
        )
