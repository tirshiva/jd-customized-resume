"""OpenAI provider implementation."""

import json
from typing import Any

from openai import AsyncOpenAI

from app.llm.base import EmbeddingProvider, LLMProvider


class OpenAIProvider(LLMProvider):
    """OpenAI GPT models provider."""

    def __init__(self, api_key: str, model: str = "gpt-4.1-mini"):
        """Initialize OpenAI provider.
        
        Args:
            api_key: OpenAI API key
            model: Model name (e.g., 'gpt-4-turbo', 'gpt-4.1-mini')
        """
        self.client = AsyncOpenAI(api_key=api_key)
        self.model = model

    async def generate(
        self,
        prompt: str,
        system: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> str:
        """Generate text using OpenAI API."""
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        response = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs,
        )
        return response.choices[0].message.content or ""

    async def generate_json(
        self,
        prompt: str,
        system: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Generate JSON using OpenAI API."""
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        response = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
            **kwargs,
        )
        content = response.choices[0].message.content or "{}"
        return json.loads(content)


class OpenAIEmbeddingProvider(EmbeddingProvider):
    """OpenAI Embeddings provider."""

    def __init__(self, api_key: str, model: str = "text-embedding-3-small"):
        """Initialize OpenAI Embedding provider.
        
        Args:
            api_key: OpenAI API key
            model: Embedding model (e.g., 'text-embedding-3-small', 'text-embedding-3-large')
        """
        self.client = AsyncOpenAI(api_key=api_key)
        self.model = model

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed multiple texts using OpenAI API."""
        if not texts:
            return []

        response = await self.client.embeddings.create(
            model=self.model,
            input=texts,
        )
        return [item.embedding for item in response.data]

    async def embed_query(self, query: str) -> list[float]:
        """Embed a single query using OpenAI API."""
        vectors = await self.embed_texts([query])
        return vectors[0] if vectors else []
