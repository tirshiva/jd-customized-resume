"""LangGraph workflow for ATS customization jobs."""

from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from app.agents.orchestrator import ResumeAgentOrchestrator
from app.logging import logger
from app.models.entities import CustomizationJob


class ATSAgentState(TypedDict, total=False):
    job: CustomizationJob
    base_resume_text: str
    analysis: dict[str, Any]
    resume_text: str
    retrieved: list[dict[str, Any]]
    skill_gaps: list[dict[str, Any]]
    trace: list[dict[str, Any]]


class LangGraphATSWorkflow:
    """Compiled LangGraph workflow for ATS scoring pipeline."""

    def __init__(self, classic: ResumeAgentOrchestrator):
        self.classic = classic
        self.graph = self._build_graph()

    def _build_graph(self):
        graph = StateGraph(ATSAgentState)
        graph.add_node("analyze_jd", self._node_analyze_jd)
        graph.add_node("retrieve_context", self._node_retrieve_context)
        graph.add_node("analyze_skill_gaps", self._node_analyze_skill_gaps)
        graph.add_node("finalize", self._node_finalize)

        graph.set_entry_point("analyze_jd")
        graph.add_edge("analyze_jd", "retrieve_context")
        graph.add_edge("retrieve_context", "analyze_skill_gaps")
        graph.add_edge("analyze_skill_gaps", "finalize")
        graph.add_edge("finalize", END)

        return graph.compile()

    async def run(self, job: CustomizationJob, base_resume_text: str | None = None) -> CustomizationJob:
        try:
            state = await self.graph.ainvoke(
                {
                    "job": job,
                    "base_resume_text": base_resume_text or "",
                    "trace": [],
                }
            )
            return state["job"]
        except Exception:
            logger.exception("langgraph_workflow_failed", job_id=str(job.id))
            raise

    async def _node_analyze_jd(self, state: ATSAgentState) -> ATSAgentState:
        job = state["job"]
        trace = list(state.get("trace") or [])

        job.status = "analyzing"
        await self.classic._persist(job)

        analysis = await self.classic._analyze_jd(job.job_description)
        job.job_title = job.job_title or analysis.get("title")
        job.company = job.company or analysis.get("company")

        trace.append({"step": "analyze_jd", "result": analysis})
        return {
            "job": job,
            "analysis": analysis,
            "trace": trace,
        }

    async def _node_retrieve_context(self, state: ATSAgentState) -> ATSAgentState:
        job = state["job"]
        analysis = state["analysis"]
        trace = list(state.get("trace") or [])

        job.status = "retrieving"
        await self.classic._persist(job)

        resume_text = state.get("base_resume_text") or await self.classic._resolve_base_resume(job.base_resume_id)
        rag_query = f"{job.job_title or ''} {analysis.get('summary', '')} {' '.join(analysis.get('required_skills', []))}"
        retrieved = await self.classic.rag.search(
            rag_query.strip() or job.job_description[:500],
            top_k=self.classic.settings.rag_top_k,
        )
        trace.append({"step": "rag_retrieve", "count": len(retrieved)})

        return {
            "job": job,
            "analysis": analysis,
            "resume_text": resume_text,
            "retrieved": retrieved,
            "trace": trace,
        }

    async def _node_analyze_skill_gaps(self, state: ATSAgentState) -> ATSAgentState:
        job = state["job"]
        analysis = state["analysis"]
        resume_text = state.get("resume_text", "")
        retrieved = state.get("retrieved") or []
        trace = list(state.get("trace") or [])

        job.status = "generating"
        await self.classic._persist(job)

        skill_gaps = await self.classic._analyze_gaps(analysis, resume_text, retrieved)
        gap_payload = [item.model_dump() for item in skill_gaps]
        trace.append({"step": "ats_only_mode", "message": "ATS analysis mode completed"})

        return {
            "job": job,
            "analysis": analysis,
            "resume_text": resume_text,
            "retrieved": retrieved,
            "skill_gaps": gap_payload,
            "trace": trace,
        }

    async def _node_finalize(self, state: ATSAgentState) -> ATSAgentState:
        job = state["job"]
        analysis = state["analysis"]
        retrieved = state.get("retrieved") or []
        skill_gaps = state.get("skill_gaps") or []
        trace = list(state.get("trace") or [])

        job.status = "completed"
        job.analysis_json = {
            "jd_analysis": analysis,
            "skill_gaps": skill_gaps,
            "retrieved_context": retrieved,
        }
        job.agent_trace = trace
        await self.classic._persist(job)

        return {"job": job, "trace": trace}
