"""In-memory fallback when PostgreSQL is unavailable (local demo mode)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class MemoryDocument:
    id: uuid.UUID
    title: str
    doc_type: str
    raw_content: str
    metadata_json: dict
    created_at: datetime
    chunks: list[dict] = field(default_factory=list)


@dataclass
class MemoryJob:
    id: uuid.UUID
    status: str
    job_title: str | None
    company: str | None
    job_description: str
    base_resume_id: uuid.UUID | None
    analysis_json: dict
    agent_trace: list
    created_at: datetime
    updated_at: datetime


class MemoryStore:
    memory_mode: bool = False
    documents: dict[uuid.UUID, MemoryDocument] = {}
    jobs: dict[uuid.UUID, MemoryJob] = {}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
