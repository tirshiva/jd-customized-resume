from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.models.base import Base

# Import models so Base.metadata includes all tables at startup.
from app.models import entities, resume, user  # noqa: F401


async def init_db(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)
