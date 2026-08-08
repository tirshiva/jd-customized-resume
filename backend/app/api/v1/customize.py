from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.orchestrator import ResumeAgentOrchestrator
from app.agents.langgraph_orchestrator import LangGraphResumeAgent
from app.auth.dependencies import get_current_user
from app.config import Settings, get_settings
from app.db.mode import is_memory_mode
from app.db.session import get_db
from app.logging import logger
from app.models.entities import CustomizationJob
from app.models.user import User
from app.schemas.api import CustomizeRequest, CustomizeResponse, CustomizationResult, JDAnalysis, SkillGapItem
from app.services.ats_enrichment import ATSEnrichmentService
from app.services.memory_customization import MemoryCustomizationService
from app.services.resume_service import ResumeService

router = APIRouter(prefix="/customize", tags=["customize"])


def _result_from_memory(job) -> CustomizationResult:
    analysis_data = job.analysis_json or {}
    jd = analysis_data.get("jd_analysis")
    gaps = analysis_data.get("skill_gaps", [])
    retrieved = analysis_data.get("retrieved_context", [])
    semantic_score = analysis_data.get("semantic_score")
    semantic_details = analysis_data.get("semantic_details")
    ats_score = analysis_data.get("ats_score")
    role_match_score = analysis_data.get("role_match_score")
    ats_confidence = analysis_data.get("ats_confidence")
    ats_details = analysis_data.get("ats_details")
    suggested_improvements = []
    if isinstance(ats_details, dict):
        suggested_improvements = ats_details.get("suggestions", []) or []
    elif isinstance(semantic_details, dict):
        suggested_improvements = semantic_details.get("suggestions", []) or []
    pdf_url = f"/api/v1/customize/{job.id}/pdf" if job.pdf_path else None
    return CustomizationResult(
        id=job.id,
        status=job.status,
        job_title=job.job_title,
        company=job.company,
        analysis=JDAnalysis(**jd) if jd else None,
        skill_gaps=[SkillGapItem(**g) for g in gaps],
        retrieved_context=retrieved,
        latex_source=job.latex_source,
        semantic_score=semantic_score,
        semantic_details=semantic_details,
        ats_score=ats_score,
        role_match_score=role_match_score,
        ats_confidence=ats_confidence,
        ats_details=ats_details,
        suggested_improvements=suggested_improvements,
        pdf_url=pdf_url,
        agent_trace=job.agent_trace or [],
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


@router.post("", response_model=CustomizeResponse)
async def start_customization(
    body: CustomizeRequest,
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    logger.info(
        "customization_requested",
        user_id=str(current_user.id),
        runtime=settings.agent_runtime,
        has_resume_id=bool(body.resume_id),
        has_inline_resume=bool(body.base_resume_text),
    )
    resume_text = body.base_resume_text
    if body.resume_id:
        selected = await ResumeService(db).get_resume(body.resume_id, current_user.id)
        if not selected:
            raise HTTPException(status_code=404, detail="Selected resume not found")
        resume_text = selected.raw_content
    elif not resume_text:
        default_resume = await ResumeService(db).get_default_resume(current_user.id)
        if default_resume:
            resume_text = default_resume.raw_content

    if is_memory_mode():
        logger.info("customization_memory_mode_start", user_id=str(current_user.id))
        job = await MemoryCustomizationService(settings).run(
            CustomizeRequest(
                job_description=body.job_description,
                job_title=body.job_title,
                company=body.company,
                base_resume_id=body.base_resume_id,
                base_resume_text=resume_text,
                resume_id=body.resume_id,
            )
        )
        analysis_json = job.analysis_json or {}
        analysis_json = await ATSEnrichmentService(settings).enrich(
            analysis_json=analysis_json,
            resume_text=resume_text or "",
            job_description=body.job_description,
        )
        job.analysis_json = analysis_json
        logger.info("customization_memory_mode_completed", job_id=str(job.id), status=job.status)
        return CustomizeResponse(job_id=job.id, status=job.status)

    job = CustomizationJob(
        job_description=body.job_description,
        job_title=body.job_title,
        company=body.company,
        base_resume_id=body.base_resume_id,
        status="pending",
        analysis_json={"user_id": str(current_user.id)},
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)
    logger.info("customization_job_created", job_id=str(job.id), user_id=str(current_user.id))

    orchestrator = (
        LangGraphResumeAgent(db, settings)
        if settings.agent_runtime.lower() == "langgraph"
        else ResumeAgentOrchestrator(db, settings)
    )
    try:
        await orchestrator.run(job, base_resume_text=resume_text)
    except Exception as exc:
        logger.exception("customization_orchestration_failed", job_id=str(job.id), error=str(exc))
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    refreshed = await db.get(CustomizationJob, job.id)
    if refreshed:
        analysis_json = await ATSEnrichmentService(settings).enrich(
            analysis_json=refreshed.analysis_json or {},
            resume_text=resume_text or "",
            job_description=body.job_description,
        )
        refreshed.analysis_json = analysis_json
        db.add(refreshed)
        await db.commit()
        await db.refresh(refreshed)
        logger.info("customization_completed", job_id=str(refreshed.id), status=refreshed.status)
    return CustomizeResponse(job_id=refreshed.id, status=refreshed.status)


@router.get("/{job_id}", response_model=CustomizationResult)
async def get_customization(
    job_id: UUID,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    current_user: User = Depends(get_current_user),
):
    logger.info("customization_fetch_requested", job_id=str(job_id), user_id=str(current_user.id))
    if is_memory_mode():
        job = MemoryCustomizationService(settings).get(job_id)
        if not job:
            logger.warning("customization_not_found_memory_mode", job_id=str(job_id))
            raise HTTPException(status_code=404, detail="Job not found")
        return _result_from_memory(job)

    job = await db.get(CustomizationJob, job_id)
    if not job:
        logger.warning("customization_not_found", job_id=str(job_id))
        raise HTTPException(status_code=404, detail="Job not found")
    owner = (job.analysis_json or {}).get("user_id")
    if owner and owner != str(current_user.id):
        logger.warning("customization_access_denied", job_id=str(job_id), owner=owner, requester=str(current_user.id))
        raise HTTPException(status_code=403, detail="Not allowed to access this customization job")
    return _result_from_memory(job)


@router.get("/{job_id}/pdf")
async def download_pdf(
    job_id: UUID,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    current_user: User = Depends(get_current_user),
):
    logger.info("customization_pdf_requested", job_id=str(job_id), user_id=str(current_user.id))
    if settings.ats_only_mode:
        raise HTTPException(status_code=404, detail="PDF preview is disabled in ATS-only mode")

    if is_memory_mode():
        job = MemoryCustomizationService(settings).get(job_id)
    else:
        job = await db.get(CustomizationJob, job_id)

    if not job or not job.pdf_path:
        raise HTTPException(status_code=404, detail="PDF not found")
    owner = (job.analysis_json or {}).get("user_id")
    if owner and owner != str(current_user.id):
        raise HTTPException(status_code=403, detail="Not allowed to access this PDF")
    path = Path(job.pdf_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="PDF file missing on disk")
    return FileResponse(path, media_type="application/pdf", filename=f"resume-{job_id}.pdf")


@router.get("/{job_id}/latex")
async def get_latex(
    job_id: UUID,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    current_user: User = Depends(get_current_user),
):
    logger.info("customization_latex_requested", job_id=str(job_id), user_id=str(current_user.id))
    if settings.ats_only_mode:
        raise HTTPException(status_code=404, detail="LaTeX source is disabled in ATS-only mode")

    if is_memory_mode():
        job = MemoryCustomizationService(settings).get(job_id)
    else:
        job = await db.get(CustomizationJob, job_id)

    if not job or not job.latex_source:
        raise HTTPException(status_code=404, detail="LaTeX source not found")
    owner = (job.analysis_json or {}).get("user_id")
    if owner and owner != str(current_user.id):
        raise HTTPException(status_code=403, detail="Not allowed to access this LaTeX source")
    return {"latex_source": job.latex_source}
