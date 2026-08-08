"""ATS enrichment pipeline for semantic and deterministic scoring."""

from __future__ import annotations

from typing import Any

from app.config import Settings
from app.llm import create_llm_provider
from app.logging import logger
from app.rag.embeddings import EmbeddingService
from app.services.ats_scoring import ATSScoringService
from app.services.semantic_similarity import SemanticSimilarityService


class ATSEnrichmentService:
    """Compute ATS scoring, semantic scoring, and actionable suggestions."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.semantic = SemanticSimilarityService(EmbeddingService(settings))
        self.ats = ATSScoringService()

    async def enrich(
        self,
        *,
        analysis_json: dict[str, Any],
        resume_text: str,
        job_description: str,
    ) -> dict[str, Any]:
        analysis_copy = dict(analysis_json or {})
        jd_analysis = analysis_copy.get("jd_analysis") or {}
        skill_gaps = analysis_copy.get("skill_gaps") or []

        semantic_score = await self.semantic.calculate_similarity(resume_text, job_description)
        sections = {
            "summary": jd_analysis.get("summary", ""),
            "resume": resume_text,
        }
        section_scores = await self.semantic.calculate_section_similarity(sections, job_description)

        ats = await self.ats.score(
            resume_text=resume_text,
            job_description=job_description,
            jd_analysis=jd_analysis,
            skill_gaps=skill_gaps,
            semantic_score=semantic_score,
        )

        llm_suggestions = await self._generate_llm_suggestions(
            resume_text=resume_text,
            job_description=job_description,
            jd_analysis=jd_analysis,
            skill_gaps=skill_gaps,
            component_scores=ats.component_scores,
            fallback=ats.suggestions,
        )

        analysis_copy["semantic_score"] = round(semantic_score, 3)
        analysis_copy["semantic_details"] = {
            "sections": section_scores,
            "suggestions": self._build_resume_suggestions(skill_gaps),
        }
        analysis_copy["ats_score"] = ats.ats_score
        analysis_copy["role_match_score"] = ats.role_match_score
        analysis_copy["ats_confidence"] = ats.confidence
        analysis_copy["ats_details"] = {
            "component_scores": ats.component_scores,
            "evidence_map": ats.evidence_map,
            "suggestions": llm_suggestions,
        }

        return analysis_copy

    def _build_resume_suggestions(self, gaps: list[dict[str, Any]]) -> list[str]:
        missing = [g.get("skill") for g in gaps if g.get("status") == "missing" and g.get("skill")]
        partial = [g.get("skill") for g in gaps if g.get("status") == "partial" and g.get("skill")]

        suggestions: list[str] = []
        if missing:
            top = ", ".join(missing[:5])
            suggestions.append(f"Add measurable project bullets demonstrating: {top}.")
            suggestions.append("Include keywords from the JD in summary and experience bullets for ATS relevance.")
        if partial:
            top = ", ".join(partial[:4])
            suggestions.append(f"Strengthen partial matches with quantified outcomes for: {top}.")
        if not suggestions:
            suggestions.append("Resume is strongly aligned; refine impact metrics and leadership outcomes.")
        return suggestions

    def _init_suggestion_llm(self):
        provider_type = self.settings.llm_provider.lower()
        try:
            if provider_type == "openai":
                if not self.settings.openai_api_key:
                    return None
                return create_llm_provider(
                    "openai",
                    openai_api_key=self.settings.openai_api_key,
                    openai_model=self.settings.openai_model,
                )
            if provider_type == "azure":
                if not all([
                    self.settings.azure_api_key,
                    self.settings.azure_endpoint,
                    self.settings.azure_deployment,
                ]):
                    return None
                return create_llm_provider(
                    "azure",
                    azure_api_key=self.settings.azure_api_key,
                    azure_endpoint=self.settings.azure_endpoint,
                    azure_deployment=self.settings.azure_deployment,
                    azure_api_version=self.settings.azure_api_version,
                )
            if provider_type == "ollama":
                return create_llm_provider(
                    "ollama",
                    ollama_base_url=self.settings.ollama_base_url,
                    ollama_model=self.settings.ollama_model,
                )
        except Exception as exc:
            logger.exception("suggestion_llm_init_failed", error=str(exc))
        return None

    async def _generate_llm_suggestions(
        self,
        *,
        resume_text: str,
        job_description: str,
        jd_analysis: dict[str, Any],
        skill_gaps: list[dict[str, Any]],
        component_scores: dict[str, float],
        fallback: list[str],
    ) -> list[str]:
        llm = self._init_suggestion_llm()
        if not llm:
            return fallback

        missing = [g.get("skill") for g in skill_gaps if g.get("status") == "missing" and g.get("skill")]
        partial = [g.get("skill") for g in skill_gaps if g.get("status") == "partial" and g.get("skill")]
        prompt = f"""
You are a senior technical recruiter.
Generate actionable resume improvement suggestions for ATS alignment.
Return strict JSON with key: suggestions (array of 3-6 strings).

Each suggestion must:
- Start with an action verb.
- Mention where to edit (Summary, Experience, Skills, etc.).
- Be specific and concise.

JD analysis: {jd_analysis}
Missing skills: {missing[:10]}
Partial skills: {partial[:10]}
Score components: {component_scores}

Resume excerpt:
{resume_text[:3000]}

Job description excerpt:
{job_description[:2000]}
"""
        system = "You produce ATS-focused resume editing suggestions with no fluff."

        try:
            data = await llm.generate_json(prompt=prompt, system=system, temperature=0.1)
            items = data.get("suggestions", []) if isinstance(data, dict) else []
            cleaned = [str(item).strip() for item in items if str(item).strip()]
            return cleaned[:6] or fallback
        except Exception as exc:
            logger.exception("llm_suggestion_generation_failed", error=str(exc))
            return fallback
