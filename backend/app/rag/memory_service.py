import uuid

from app.db.memory_store import MemoryDocument, MemoryStore, utcnow
from app.rag.chunker import chunk_text, infer_section, normalize_whitespace
from app.rag.embeddings import EmbeddingService
from app.schemas.api import DocumentType


class MemoryRAGService:
    def __init__(self, embeddings: EmbeddingService):
        self.embeddings = embeddings

    async def index_document(
        self,
        title: str,
        doc_type: DocumentType,
        content: str,
        metadata: dict | None = None,
    ) -> MemoryDocument:
        normalized = normalize_whitespace(content)
        chunks = chunk_text(content) or [normalized[:4000]]
        doc_id = uuid.uuid4()
        vectors = await self.embeddings.embed_texts(chunks)
        chunk_rows = []
        for idx, (chunk, vector) in enumerate(zip(chunks, vectors)):
            chunk_rows.append(
                {
                    "id": uuid.uuid4(),
                    "chunk_index": idx,
                    "content": chunk,
                    "section": infer_section(chunk),
                    "embedding": vector,
                    "metadata_json": {"doc_type": doc_type.value},
                }
            )
        doc = MemoryDocument(
            id=doc_id,
            title=title,
            doc_type=doc_type.value,
            raw_content=content,
            metadata_json=metadata or {},
            created_at=utcnow(),
            chunks=chunk_rows,
        )
        MemoryStore.documents[doc_id] = doc
        return doc

    async def search(
        self,
        query: str,
        top_k: int = 8,
        doc_types: list[DocumentType] | None = None,
    ) -> list[dict]:
        from app.rag.service import _cosine_similarity

        query_vector = await self.embeddings.embed_query(query)
        type_values = {dt.value for dt in doc_types} if doc_types else None
        scored: list[tuple[float, dict, MemoryDocument]] = []

        for doc in MemoryStore.documents.values():
            if type_values and doc.doc_type not in type_values:
                continue
            for chunk in doc.chunks:
                score = _cosine_similarity(query_vector, chunk["embedding"])
                scored.append((score, chunk, doc))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            {
                "chunk_id": str(chunk["id"]),
                "document_id": str(doc.id),
                "document_title": doc.title,
                "doc_type": doc.doc_type,
                "section": chunk.get("section"),
                "content": chunk["content"],
                "score": round(score, 4),
            }
            for score, chunk, doc in scored[:top_k]
        ]

    async def list_documents(self) -> list[MemoryDocument]:
        return sorted(MemoryStore.documents.values(), key=lambda d: d.created_at, reverse=True)

    async def delete_document(self, document_id: uuid.UUID) -> bool:
        return MemoryStore.documents.pop(document_id, None) is not None
