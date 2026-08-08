import uuid

from app.agents.orchestrator import ResumeAgentOrchestrator
from app.config import Settings
from app.db.memory_store import MemoryJob, MemoryStore, utcnow
from app.rag.embeddings import EmbeddingService
from app.rag.memory_service import MemoryRAGService
from app.schemas.api import CustomizeRequest


class MemoryCustomizationService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.rag = MemoryRAGService(EmbeddingService(settings))

    async def run(self, body: CustomizeRequest) -> MemoryJob:
        job = MemoryJob(
            id=uuid.uuid4(),
            status="pending",
            job_title=body.job_title,
            company=body.company,
            job_description=body.job_description,
            base_resume_id=body.base_resume_id,
            analysis_json={},
            agent_trace=[],
            created_at=utcnow(),
            updated_at=utcnow(),
        )
        MemoryStore.jobs[job.id] = job

        base_resume_text = body.base_resume_text or ""
        if body.base_resume_id and body.base_resume_id in MemoryStore.documents:
            base_resume_text = MemoryStore.documents[body.base_resume_id].raw_content

        # Reuse orchestrator logic via a lightweight inline agent
        from app.agents.orchestrator import (
            _find_skill_evidence,
            _has_partial_skill_overlap,
            _mock_jd_analysis,
        )
        from app.schemas.api import SkillGapItem

        analysis = _mock_jd_analysis(body.job_description)
        if self.settings.openai_api_key:
            # Use OpenAI path through a ephemeral orchestrator helper
            class _FakeDB:
                async def get(self, _model, _id):
                    doc = MemoryStore.documents.get(_id)
                    if not doc:
                        return None

                    class _Doc:
                        raw_content = doc.raw_content

                    return _Doc()

            orch = ResumeAgentOrchestrator(_FakeDB(), self.settings)  # type: ignore[arg-type]
            analysis = await orch._analyze_jd(body.job_description)

        job.status = "retrieving"
        rag_query = f"{job.job_title or ''} {analysis.get('summary', '')}"
        retrieved = await self.rag.search(rag_query or body.job_description[:500], top_k=self.settings.rag_top_k)

        required = analysis.get("required_skills", [])
        preferred = analysis.get("preferred_skills", [])
        resume_lower = base_resume_text.lower()
        retrieved_lower = "\n".join(item["content"] for item in retrieved).lower()
        skill_gaps = []
        for skill in list(dict.fromkeys(required + preferred)):
            evidence = _find_skill_evidence(base_resume_text, skill)
            if evidence:
                skill_gaps.append(SkillGapItem(skill=skill, status="present", evidence=evidence))
            elif _has_partial_skill_overlap(resume_lower, skill):
                skill_gaps.append(SkillGapItem(skill=skill, status="partial", evidence="Partial overlap in resume wording"))
            elif _has_partial_skill_overlap(retrieved_lower, skill):
                skill_gaps.append(SkillGapItem(skill=skill, status="partial", evidence="Related context found, but missing explicit resume evidence"))
            else:
                skill_gaps.append(
                    SkillGapItem(skill=skill, status="missing", relevance="high" if skill in required else "medium")
                )

        job.status = "completed"
        job.analysis_json = {
            "jd_analysis": analysis,
            "skill_gaps": [g.model_dump() for g in skill_gaps],
            "retrieved_context": retrieved,
        }
        job.agent_trace = [
            {"step": "analyze_jd", "mode": "memory"},
            {"step": "rag_retrieve", "count": len(retrieved)},
            {"step": "ats_only_mode", "message": "ATS analysis mode completed"},
            {"step": "finalize", "status": "completed"},
        ]
        job.updated_at = utcnow()
        return job

    def get(self, job_id: uuid.UUID) -> MemoryJob | None:
        return MemoryStore.jobs.get(job_id)
