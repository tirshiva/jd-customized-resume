from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db.mode import is_memory_mode
from app.db.session import get_db
from app.logging import logger
from app.models.entities import DocumentChunk
from app.rag.embeddings import EmbeddingService
from app.rag.memory_service import MemoryRAGService
from app.rag.service import RAGService
from app.schemas.api import DocumentCreate, DocumentResponse, DocumentType, RAGSearchRequest, RAGSearchResult

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("", response_model=DocumentResponse)
async def index_document(body: DocumentCreate, db: AsyncSession = Depends(get_db), settings: Settings = Depends(get_settings)):
    logger.info("document_index_requested", title=body.title, doc_type=body.doc_type.value)
    if is_memory_mode():
        doc = await MemoryRAGService(EmbeddingService(settings)).index_document(
            body.title, body.doc_type, body.content, body.metadata
        )
        logger.info("document_index_completed", document_id=str(doc.id), chunks=len(doc.chunks), mode="memory")
        return DocumentResponse(
            id=doc.id,
            title=doc.title,
            doc_type=doc.doc_type,
            source_format="text",
            created_at=doc.created_at,
            chunk_count=len(doc.chunks),
        )

    rag = RAGService(db, EmbeddingService(settings))
    doc = await rag.index_document(body.title, body.doc_type, body.content, body.metadata)
    logger.info("document_index_completed", document_id=str(doc.id), chunks=len(doc.chunks) if doc.chunks else 0, mode="postgres")
    return DocumentResponse(
        id=doc.id,
        title=doc.title,
        doc_type=doc.doc_type,
        source_format=doc.source_format,
        created_at=doc.created_at,
        chunk_count=len(doc.chunks) if doc.chunks else 0,
    )


@router.get("", response_model=list[DocumentResponse])
async def list_documents(db: AsyncSession = Depends(get_db), settings: Settings = Depends(get_settings)):
    logger.info("document_list_requested")
    if is_memory_mode():
        docs = await MemoryRAGService(EmbeddingService(settings)).list_documents()
        logger.info("document_list_completed", count=len(docs), mode="memory")
        return [
            DocumentResponse(
                id=doc.id,
                title=doc.title,
                doc_type=doc.doc_type,
                source_format="text",
                created_at=doc.created_at,
                chunk_count=len(doc.chunks),
            )
            for doc in docs
        ]

    from app.models.entities import Document

    result = await db.execute(
        select(Document, func.count(DocumentChunk.id))
        .outerjoin(DocumentChunk, DocumentChunk.document_id == Document.id)
        .group_by(Document.id)
        .order_by(Document.created_at.desc())
    )
    rows = result.all()
    logger.info("document_list_completed", count=len(rows), mode="postgres")
    return [
        DocumentResponse(
            id=doc.id,
            title=doc.title,
            doc_type=doc.doc_type,
            source_format=doc.source_format,
            created_at=doc.created_at,
            chunk_count=count,
        )
        for doc, count in rows
    ]


@router.delete("/{document_id}")
async def delete_document(document_id: UUID, db: AsyncSession = Depends(get_db), settings: Settings = Depends(get_settings)):
    logger.info("document_delete_requested", document_id=str(document_id))
    if is_memory_mode():
        deleted = await MemoryRAGService(EmbeddingService(settings)).delete_document(document_id)
    else:
        deleted = await RAGService(db, EmbeddingService(settings)).delete_document(document_id)
    if not deleted:
        logger.warning("document_delete_not_found", document_id=str(document_id))
        raise HTTPException(status_code=404, detail="Document not found")
    logger.info("document_delete_completed", document_id=str(document_id))
    return {"deleted": True}


@router.post("/search", response_model=list[RAGSearchResult])
async def search_documents(
    body: RAGSearchRequest,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    logger.info(
        "document_search_requested",
        query_length=len(body.query),
        top_k=body.top_k or settings.rag_top_k,
        doc_types=[dt.value for dt in body.doc_types] if body.doc_types else None,
    )
    if is_memory_mode():
        results = await MemoryRAGService(EmbeddingService(settings)).search(
            body.query, top_k=body.top_k or settings.rag_top_k, doc_types=body.doc_types
        )
    else:
        results = await RAGService(db, EmbeddingService(settings)).search(
            body.query, top_k=body.top_k or settings.rag_top_k, doc_types=body.doc_types
        )
    logger.info("document_search_completed", result_count=len(results))
    return [RAGSearchResult(**item) for item in results]
