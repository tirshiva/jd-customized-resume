"""LangGraph-ready orchestrator wrapper for resume customization."""

from __future__ import annotations

from typing import Any, TypedDict

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.langgraph_workflow import LangGraphATSWorkflow
from app.agents.orchestrator import ResumeAgentOrchestrator
from app.config import Settings
from app.logging import logger
from app.models.entities import CustomizationJob


class AgentState(TypedDict, total=False):
    job_id: str
    status: str
    analysis: dict[str, Any]
    retrieved: list[dict[str, Any]]
    skill_gaps: list[dict[str, Any]]
    latex_source: str
    pdf_path: str


class LangGraphResumeAgent:
    """LangGraph pipeline facade.

    This class provides a stable integration point for migrating to a full
    LangGraph workflow while preserving current behavior.
    """

    def __init__(self, db: AsyncSession, settings: Settings):
        self.db = db
        self.settings = settings
        self._classic = ResumeAgentOrchestrator(db, settings)
        self._workflow = LangGraphATSWorkflow(self._classic) if self._langgraph_available() else None

    async def run(self, job: CustomizationJob, base_resume_text: str | None = None) -> CustomizationJob:
        if not self._workflow:
            logger.warning("langgraph_not_available_falling_back_to_classic")
            return await self._classic.run(job, base_resume_text=base_resume_text)

        logger.info("langgraph_runtime_enabled", job_id=str(job.id))
        try:
            return await self._workflow.run(job, base_resume_text=base_resume_text)
        except Exception as exc:
            logger.exception("langgraph_runtime_failed_falling_back", job_id=str(job.id), error=str(exc))
            return await self._classic.run(job, base_resume_text=base_resume_text)

    @staticmethod
    def _langgraph_available() -> bool:
        try:
            import langgraph  # noqa: F401

            return True
        except Exception:
            return False
