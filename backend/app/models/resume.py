"""Resume storage model."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID

from app.models.base import Base


class Resume(Base):
    """User's uploaded resume."""

    __tablename__ = "resumes"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, index=True)
    user_id = Column(PG_UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)  # Display name (e.g., "Senior Engineer Resume")
    raw_content = Column(Text, nullable=False)  # Resume text content
    file_name = Column(String(255), nullable=True)  # Original file name if uploaded
    is_default = Column(Boolean, default=False, nullable=False)  # Mark default resume for user
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    def __repr__(self) -> str:
        return f"<Resume(id={self.id}, user_id={self.user_id}, name={self.name})>"
