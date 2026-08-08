import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.logging import logger
from app.models.entities import Document, DocumentChunk
from app.rag.chunker import chunk_text, infer_section, normalize_whitespace
from app.rag.embeddings import EmbeddingService
from app.schemas.api import DocumentType


class RAGService:
    def __init__(self, db: AsyncSession, embeddings: EmbeddingService):
        self.db = db
        self.embeddings = embeddings

    async def index_document(
        self,
        title: str,
        doc_type: DocumentType,
        content: str,
        metadata: dict | None = None,
    ) -> Document:
        normalized = normalize_whitespace(content)
        chunks = chunk_text(content)
        if not chunks:
            chunks = [normalized[:4000]]

        doc = Document(
            title=title,
            doc_type=doc_type.value,
            raw_content=content,
            metadata_json=metadata or {},
        )
        self.db.add(doc)
        await self.db.flush()

        vectors = await self.embeddings.embed_texts(chunks)
        for idx, (chunk, vector) in enumerate(zip(chunks, vectors)):
            self.db.add(
                DocumentChunk(
                    document_id=doc.id,
                    chunk_index=idx,
                    content=chunk,
                    section=infer_section(chunk),
                    embedding=vector,
                    metadata_json={"doc_type": doc_type.value},
                )
            )

        await self.db.commit()
        await self.db.refresh(doc)
        logger.info("indexed_document", document_id=str(doc.id), chunks=len(chunks))
        return doc

    async def search(
        self,
        query: str,
        top_k: int = 8,
        doc_types: list[DocumentType] | None = None,
    ) -> list[dict]:
        query_vector = await self.embeddings.embed_query(query)
        stmt = select(DocumentChunk, Document).join(Document, DocumentChunk.document_id == Document.id)

        if doc_types:
            type_values = [dt.value for dt in doc_types]
            stmt = stmt.where(Document.doc_type.in_(type_values))

        result = await self.db.execute(stmt)
        rows = result.all()
        if not rows:
            return []

        scored: list[tuple[float, DocumentChunk, Document]] = []
        for chunk, doc in rows:
            if chunk.embedding is None:
                continue
            score = _cosine_similarity(query_vector, list(chunk.embedding))
            scored.append((score, chunk, doc))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            {
                "chunk_id": str(chunk.id),
                "document_id": str(doc.id),
                "document_title": doc.title,
                "doc_type": doc.doc_type,
                "section": chunk.section,
                "content": chunk.content,
                "score": round(score, 4),
            }
            for score, chunk, doc in scored[:top_k]
        ]

    async def list_documents(self) -> list[Document]:
        result = await self.db.execute(select(Document).order_by(Document.created_at.desc()))
        return list(result.scalars().all())

    async def get_document(self, document_id: uuid.UUID) -> Document | None:
        return await self.db.get(Document, document_id)

    async def delete_document(self, document_id: uuid.UUID) -> bool:
        doc = await self.get_document(document_id)
        if not doc:
            return False
        await self.db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
        await self.db.delete(doc)
        await self.db.commit()
        return True


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(x * x for x in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)
