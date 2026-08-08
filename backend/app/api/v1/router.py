from fastapi import APIRouter

from app.api.v1 import auth, customize, documents, mcp, resumes

router = APIRouter()
router.include_router(auth.router)
router.include_router(resumes.router)
router.include_router(documents.router)
router.include_router(customize.router)
router.include_router(mcp.router)


@router.get("/health")
async def health():
    from app.db.mode import is_memory_mode

    return {
        "status": "ok",
        "service": "resume-ai",
        "phase": 1,
        "storage": "memory" if is_memory_mode() else "postgres",
    }
