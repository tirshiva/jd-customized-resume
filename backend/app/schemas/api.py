from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field


class DocumentType(StrEnum):
    RESUME = "resume"
    JOB_DESCRIPTION = "job_description"


class JobStatus(StrEnum):
    PENDING = "pending"
    ANALYZING = "analyzing"
    RETRIEVING = "retrieving"
    GENERATING = "generating"
    COMPILING = "compiling"
    COMPLETED = "completed"
    FAILED = "failed"


class DocumentCreate(BaseModel):
    title: str
    doc_type: DocumentType
    content: str
    metadata: dict = Field(default_factory=dict)


class DocumentResponse(BaseModel):
    id: UUID
    title: str
    doc_type: str
    source_format: str
    created_at: datetime
    chunk_count: int = 0

    model_config = {"from_attributes": True}


class SkillGapItem(BaseModel):
    skill: str
    status: str  # present | missing | partial
    evidence: str | None = None
    relevance: str = "medium"


class JDAnalysis(BaseModel):
    title: str | None = None
    company: str | None = None
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    qualifications: list[str] = Field(default_factory=list)
    summary: str = ""


class CustomizeRequest(BaseModel):
    job_description: str
    job_title: str | None = None
    company: str | None = None
    base_resume_id: UUID | None = None
    base_resume_text: str | None = None
    resume_id: UUID | None = None  # Use uploaded resume from user account


class CustomizeResponse(BaseModel):
    job_id: UUID
    status: str


class CustomizationResult(BaseModel):
    id: UUID
    status: str
    job_title: str | None
    company: str | None
    analysis: JDAnalysis | None = None
    skill_gaps: list[SkillGapItem] = Field(default_factory=list)
    retrieved_context: list[dict] = Field(default_factory=list)
    latex_source: str | None = None
    semantic_score: float | None = None  # Relevance score 0-1
    semantic_details: dict | None = None  # Per-section scores
    ats_score: float | None = None  # ATS-style aggregate score 0-1
    role_match_score: float | None = None  # Role relevance score 0-1
    ats_confidence: dict | None = None  # Confidence and agreement metadata
    ats_details: dict | None = None  # Component breakdown, evidence, suggestions
    suggested_improvements: list[str] = Field(default_factory=list)
    pdf_url: str | None = None
    agent_trace: list[dict] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime | None = None


class RAGSearchRequest(BaseModel):
    query: str
    doc_types: list[DocumentType] | None = None
    top_k: int | None = None


class RAGSearchResult(BaseModel):
    chunk_id: str
    document_id: str
    document_title: str
    doc_type: str
    section: str | None
    content: str
    score: float


class WorkflowActionRequest(BaseModel):
    connector: str
    action_type: str
    payload: dict = Field(default_factory=dict)
    approved: bool = False


class WorkflowActionResponse(BaseModel):
    id: UUID
    connector: str
    action_type: str
    status: str
    requires_approval: bool
    result: dict | None = None
