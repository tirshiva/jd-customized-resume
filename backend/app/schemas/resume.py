"""Resume-related API schemas."""

from uuid import UUID

from pydantic import BaseModel, Field


class ResumeUploadRequest(BaseModel):
    """Resume upload request."""

    name: str = Field(..., min_length=1, max_length=255, description="Display name for resume")
    content: str = Field(..., min_length=10, description="Resume text content")


class ResumeResponse(BaseModel):
    """Resume response."""

    id: UUID
    user_id: UUID
    name: str
    file_name: str | None
    is_default: bool
    created_at: str
    updated_at: str

    class Config:
        from_attributes = True


class ResumeDetailResponse(ResumeResponse):
    """Resume with full content."""

    raw_content: str
