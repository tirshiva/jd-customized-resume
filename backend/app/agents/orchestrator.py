"""Agent orchestration for resume customization."""

from __future__ import annotations

import re
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.llm import create_llm_provider
from app.llm.base import LLMProvider
from app.logging import logger
from app.models.entities import CustomizationJob, Document
from app.rag.embeddings import EmbeddingService
from app.rag.service import RAGService
from app.schemas.api import JDAnalysis, SkillGapItem


class ResumeAgentOrchestrator:
    """ATS pipeline: analyze JD -> retrieve context -> compute skill gaps."""

    def __init__(self, db: AsyncSession, settings: Settings):
        self.db = db
        self.settings = settings
        self.llm = self._init_llm_provider(settings)
        self.rag = RAGService(db, EmbeddingService(settings))

    def _init_llm_provider(self, settings: Settings) -> LLMProvider:
        """Initialize LLM provider based on configuration."""
        provider_type = settings.llm_provider.lower()
        try:
            if provider_type == "openai":
                if not settings.openai_api_key:
                    logger.warning("openai_api_key_not_set, falling back to ollama")
                    return create_llm_provider(
                        "ollama",
                        ollama_base_url=settings.ollama_base_url,
                        ollama_model=settings.ollama_model,
                    )
                return create_llm_provider(
                    "openai",
                    openai_api_key=settings.openai_api_key,
                    openai_model=settings.openai_model,
                )
            elif provider_type == "azure":
                if not all([settings.azure_api_key, settings.azure_endpoint, settings.azure_deployment]):
                    raise ValueError("Azure configuration incomplete")
                return create_llm_provider(
                    "azure",
                    azure_api_key=settings.azure_api_key,
                    azure_endpoint=settings.azure_endpoint,
                    azure_deployment=settings.azure_deployment,
                    azure_api_version=settings.azure_api_version,
                )
            elif provider_type == "ollama":
                return create_llm_provider(
                    "ollama",
                    ollama_base_url=settings.ollama_base_url,
                    ollama_model=settings.ollama_model,
                )
            else:
                raise ValueError(f"Unknown LLM provider: {provider_type}")
        except Exception as e:
            logger.exception("llm_provider_init_failed", error=str(e))
            return None

    async def run(self, job: CustomizationJob, base_resume_text: str | None = None) -> CustomizationJob:
        trace: list[dict[str, Any]] = []
        logger.info("orchestrator_run_started", job_id=str(job.id), provider=self.settings.llm_provider)

        try:
            job.status = "analyzing"
            await self._persist(job)
            analysis = await self._analyze_jd(job.job_description)
            job.job_title = job.job_title or analysis.get("title")
            job.company = job.company or analysis.get("company")
            trace.append({"step": "analyze_jd", "result": analysis})

            job.status = "retrieving"
            await self._persist(job)
            resume_text = base_resume_text or await self._resolve_base_resume(job.base_resume_id)
            rag_query = f"{job.job_title or ''} {analysis.get('summary', '')} {' '.join(analysis.get('required_skills', []))}"
            retrieved = await self.rag.search(
                rag_query.strip() or job.job_description[:500],
                top_k=self.settings.rag_top_k,
            )
            logger.info("orchestrator_retrieval_completed", job_id=str(job.id), retrieved_count=len(retrieved))
            trace.append({"step": "rag_retrieve", "count": len(retrieved)})

            job.status = "generating"
            await self._persist(job)
            skill_gaps = await self._analyze_gaps(analysis, resume_text, retrieved)
            trace.append({"step": "ats_only_mode", "message": "ATS analysis mode completed"})

            job.status = "completed"
            job.analysis_json = {
                "jd_analysis": analysis,
                "skill_gaps": [g.model_dump() for g in skill_gaps],
                "retrieved_context": retrieved,
            }
            job.agent_trace = trace
            await self._persist(job)
            logger.info("orchestrator_run_completed", job_id=str(job.id), skill_gap_count=len(skill_gaps))
            return job

        except Exception as exc:
            logger.exception("customization_failed", job_id=str(job.id))
            job.status = "failed"
            job.agent_trace = trace + [{"step": "error", "message": str(exc)}]
            await self._persist(job)
            raise

    async def _persist(self, job: CustomizationJob) -> None:
        self.db.add(job)
        await self.db.commit()
        await self.db.refresh(job)

    async def _resolve_base_resume(self, resume_id: uuid.UUID | None) -> str:
        if not resume_id:
            return ""
        doc = await self.db.get(Document, resume_id)
        return doc.raw_content if doc else ""

    async def _analyze_jd(self, job_description: str) -> dict[str, Any]:
        if not self.llm:
            return _mock_jd_analysis(job_description)

        prompt = f"""Analyze this job description and return JSON with keys: 
title, company, required_skills, preferred_skills, keywords, 
responsibilities, qualifications, summary.

JOB DESCRIPTION:
{job_description}"""

        system = "You extract structured hiring requirements from job descriptions."

        try:
            analysis = await self.llm.generate_json(prompt=prompt, system=system, temperature=0.0)
            return _sanitize_jd_analysis(analysis, job_description)
        except Exception as e:
            logger.exception("jd_analysis_failed", error=str(e))
            return _mock_jd_analysis(job_description)

    async def _analyze_gaps(
        self,
        analysis: dict[str, Any],
        resume_text: str,
        retrieved: list[dict],
    ) -> list[SkillGapItem]:
        required = analysis.get("required_skills", [])
        preferred = analysis.get("preferred_skills", [])
        all_skills = list(dict.fromkeys(required + preferred))
        resume_lower = resume_text.lower()
        retrieved_lower = "\n".join(item["content"] for item in retrieved).lower()

        gaps: list[SkillGapItem] = []
        for skill in all_skills:
            evidence = _find_skill_evidence(resume_text, skill)
            if evidence:
                gaps.append(SkillGapItem(skill=skill, status="present", evidence=evidence))
            elif _has_partial_skill_overlap(resume_lower, skill):
                gaps.append(SkillGapItem(skill=skill, status="partial", evidence="Partial overlap in resume wording"))
            elif _has_partial_skill_overlap(retrieved_lower, skill):
                gaps.append(SkillGapItem(skill=skill, status="partial", evidence="Related context found, but missing explicit resume evidence"))
            else:
                gaps.append(SkillGapItem(skill=skill, status="missing", relevance="high" if skill in required else "medium"))
        return gaps


def _mock_jd_analysis(job_description: str) -> dict[str, Any]:
    normalized = _sanitize_jd_analysis({}, job_description)
    skills = normalized["required_skills"] + normalized["preferred_skills"]
    return {
        "title": _guess_title(job_description) or "Software Engineer",
        "company": None,
        "required_skills": normalized["required_skills"],
        "preferred_skills": normalized["preferred_skills"],
        "keywords": normalized["keywords"] or skills,
        "responsibilities": normalized["responsibilities"] or ["Deliver features", "Collaborate with cross-functional teams"],
        "qualifications": ["Bachelor's degree or equivalent experience"],
        "summary": job_description[:280],
    }


def _guess_title(job_description: str) -> str | None:
    lines = [line.strip() for line in job_description.splitlines() if line.strip()]
    if not lines:
        return None
    first = lines[0]
    if len(first) <= 90 and any(token in first.lower() for token in ["engineer", "developer", "manager", "scientist", "analyst"]):
        return first
    return None


def _sanitize_jd_analysis(analysis: dict[str, Any], job_description: str) -> dict[str, Any]:
    raw_required = _to_list(analysis.get("required_skills"))
    raw_preferred = _to_list(analysis.get("preferred_skills"))
    raw_keywords = _to_list(analysis.get("keywords"))
    raw_responsibilities = _to_list(analysis.get("responsibilities"))
    raw_qualifications = _to_list(analysis.get("qualifications"))

    fallback_skills = _extract_skills_from_jd(job_description)
    required = _clean_skill_list(raw_required) or fallback_skills[:8]
    preferred = [skill for skill in _clean_skill_list(raw_preferred) if skill not in required][:8]

    merged_keywords = _clean_skill_list(raw_keywords + required + preferred)
    if not merged_keywords:
        merged_keywords = fallback_skills[:12]

    summary = str(analysis.get("summary") or "").strip() or job_description[:280]
    title = str(analysis.get("title") or "").strip() or _guess_title(job_description)
    company = str(analysis.get("company") or "").strip() or None

    return {
        "title": title,
        "company": company,
        "required_skills": required,
        "preferred_skills": preferred,
        "keywords": merged_keywords[:16],
        "responsibilities": _clean_sentence_list(raw_responsibilities)[:8],
        "qualifications": _clean_sentence_list(raw_qualifications)[:8],
        "summary": summary,
    }


def _to_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    if isinstance(value, str):
        return [v.strip() for v in re.split(r",|\n|;", value) if v.strip()]
    return [str(value).strip()]


def _clean_sentence_list(items: list[str]) -> list[str]:
    out: list[str] = []
    for item in items:
        cleaned = re.sub(r"\s+", " ", item).strip(" -:\t")
        if cleaned and cleaned.lower() not in {"n/a", "none", "null"}:
            out.append(cleaned)
    return list(dict.fromkeys(out))


_SKILL_STOPWORDS = {
    "looking",
    "developer",
    "engineer",
    "senior",
    "junior",
    "required",
    "requirements",
    "experience",
    "ability",
    "strong",
    "excellent",
    "role",
    "team",
    "work",
    "apply",
    "candidate",
    "design",
}

_KNOWN_SKILLS = {
    "python",
    "fastapi",
    "django",
    "flask",
    "javascript",
    "typescript",
    "react",
    "node",
    "java",
    "spring",
    "sql",
    "postgresql",
    "mysql",
    "mongodb",
    "redis",
    "docker",
    "kubernetes",
    "aws",
    "gcp",
    "azure",
    "rag",
    "mcp",
    "langchain",
    "langgraph",
    "llm",
    "openai",
    "ollama",
    "vector search",
    "pgvector",
    "latex",
    "terraform",
    "git",
    "ci/cd",
}


def _clean_skill_list(skills: list[str]) -> list[str]:
    cleaned: list[str] = []
    for skill in skills:
        normalized = re.sub(r"\s+", " ", skill).strip(" -:\t").lower()
        if not normalized:
            continue
        if normalized in _SKILL_STOPWORDS:
            continue
        if len(normalized) < 3:
            continue
        if re.fullmatch(r"[a-z]{1,2}", normalized):
            continue
        cleaned.append(normalized)
    return [s.title() if s not in {"llm", "rag", "mcp", "aws", "gcp"} else s.upper() for s in dict.fromkeys(cleaned)]


def _extract_skills_from_jd(job_description: str) -> list[str]:
    text = job_description.lower()
    found: list[str] = []

    for skill in _KNOWN_SKILLS:
        if skill in text:
            found.append(skill)

    bullet_skills: list[str] = []
    for line in job_description.splitlines():
        stripped = line.strip().lstrip("-•* ").strip()
        if not stripped:
            continue
        if len(stripped) > 120:
            continue
        if ":" in stripped and stripped.lower().startswith(("requirements", "responsibilities", "qualifications")):
            continue
        tokens = [t for t in re.findall(r"[a-zA-Z0-9+#./-]+", stripped) if len(t) > 2]
        for token in tokens:
            normalized = token.lower()
            if normalized in _SKILL_STOPWORDS:
                continue
            if normalized in _KNOWN_SKILLS:
                bullet_skills.append(normalized)

    merged = list(dict.fromkeys(found + bullet_skills))
    formatted = [s.title() if s not in {"llm", "rag", "mcp", "aws", "gcp"} else s.upper() for s in merged]
    return formatted


def _find_skill_evidence(resume_text: str, skill: str) -> str | None:
    skill_lower = skill.lower().strip()
    if not skill_lower:
        return None
    for line in resume_text.splitlines():
        stripped = line.strip()
        if stripped and skill_lower in stripped.lower():
            return stripped[:180]
    return None


def _has_partial_skill_overlap(corpus_lower: str, skill: str) -> bool:
    tokens = [token for token in skill.lower().split() if len(token) > 3]
    if not tokens:
        return False
    hits = sum(1 for token in tokens if token in corpus_lower)
    return hits > 0
