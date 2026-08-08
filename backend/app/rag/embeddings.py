"""Embedding service for RAG and semantic search."""

from app.config import Settings
from app.llm.base import EmbeddingProvider
from app.llm.factory import create_embedding_provider
from app.logging import logger


class EmbeddingService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.provider = self._init_embedding_provider(settings)

    def _init_embedding_provider(self, settings: Settings) -> EmbeddingProvider | None:
        """Initialize embedding provider based on configuration."""
        provider_type = settings.embedding_provider.lower()
        try:
            if provider_type == "openai":
                if not settings.openai_api_key:
                    logger.warning("openai_api_key_not_set_for_embeddings, using mock embeddings")
                    return None
                return create_embedding_provider(
                    "openai",
                    openai_api_key=settings.openai_api_key,
                    embedding_model=settings.embedding_model,
                )
            elif provider_type == "azure":
                if not all([settings.azure_api_key, settings.azure_endpoint, settings.azure_embedding_deployment]):
                    raise ValueError("Azure embedding configuration incomplete")
                return create_embedding_provider(
                    "azure",
                    azure_api_key=settings.azure_api_key,
                    azure_endpoint=settings.azure_endpoint,
                    azure_embedding_deployment=settings.azure_embedding_deployment,
                    azure_api_version=settings.azure_api_version,
                )
            elif provider_type == "ollama":
                return create_embedding_provider(
                    "ollama",
                    ollama_base_url=settings.ollama_base_url,
                    ollama_embedding_model=settings.ollama_embedding_model,
                )
            else:
                raise ValueError(f"Unknown embedding provider: {provider_type}")
        except Exception as e:
            logger.exception("embedding_provider_init_failed", error=str(e))
            return None

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if not self.provider:
            return [_mock_embedding(text) for text in texts]

        try:
            return await self.provider.embed_texts(texts)
        except Exception as e:
            logger.exception("embedding_failed", error=str(e))
            return [_mock_embedding(text) for text in texts]

    async def embed_query(self, query: str) -> list[float]:
        if not self.provider:
            return _mock_embedding(query)

        try:
            return await self.provider.embed_query(query)
        except Exception as e:
            logger.exception("query_embedding_failed", error=str(e))
            return _mock_embedding(query)


def _mock_embedding(text: str, dim: int = 1536) -> list[float]:
    """Deterministic pseudo-embedding for offline development."""
    seed = sum(ord(c) for c in text) or 1
    return [((seed * (i + 7)) % 1000) / 1000.0 for i in range(dim)]
