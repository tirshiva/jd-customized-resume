from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db.session import get_db
from app.mcp.registry import MCPRegistry
from app.models.entities import CustomizationJob, WorkflowAction
from app.schemas.api import WorkflowActionRequest, WorkflowActionResponse

router = APIRouter(prefix="/mcp", tags=["mcp"])


@router.get("/connectors")
async def list_connectors(settings: Settings = Depends(get_settings)):
    registry = MCPRegistry(settings)
    return {"connectors": registry.list_connectors(), "approval_required": True}


@router.post("/jobs/{job_id}/actions", response_model=WorkflowActionResponse)
async def create_workflow_action(
    job_id: UUID,
    body: WorkflowActionRequest,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    job = await db.get(CustomizationJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Customization job not found")

    registry = MCPRegistry(settings)
    try:
        result = await registry.dispatch(body.connector, body.action_type, body.payload, body.approved)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    status = "completed" if body.approved and result.get("status") != "pending_approval" else "pending_approval"
    action = WorkflowAction(
        customization_job_id=job_id,
        connector=body.connector,
        action_type=body.action_type,
        payload=body.payload,
        status=status,
        requires_approval=not body.approved,
        result=result,
    )
    db.add(action)
    await db.commit()
    await db.refresh(action)
    return WorkflowActionResponse(
        id=action.id,
        connector=action.connector,
        action_type=action.action_type,
        status=action.status,
        requires_approval=action.requires_approval,
        result=action.result,
    )


@router.get("/jobs/{job_id}/actions", response_model=list[WorkflowActionResponse])
async def list_workflow_actions(job_id: UUID, db: AsyncSession = Depends(get_db)):
    from sqlalchemy import select

    result = await db.execute(
        select(WorkflowAction).where(WorkflowAction.customization_job_id == job_id).order_by(WorkflowAction.created_at.desc())
    )
    actions = result.scalars().all()
    return [
        WorkflowActionResponse(
            id=a.id,
            connector=a.connector,
            action_type=a.action_type,
            status=a.status,
            requires_approval=a.requires_approval,
            result=a.result,
        )
        for a in actions
    ]
