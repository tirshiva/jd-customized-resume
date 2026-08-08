"""Local LLM provider using Ollama."""

import json
from typing import Any

import httpx

from app.llm.base import EmbeddingProvider, LLMProvider
from app.logging import logger


class OllamaProvider(LLMProvider):
    """Ollama-based local LLM provider."""

    def __init__(self, base_url: str = "http://localhost:11434", model: str = "mistral"):
        """Initialize Ollama provider.
        
        Args:
            base_url: Ollama server URL (default: http://localhost:11434)
            model: Model name available in Ollama (e.g., 'mistral', 'neural-chat', 'orca-mini')
        """
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.client = httpx.AsyncClient(base_url=self.base_url, timeout=120.0)

    async def generate(
        self,
        prompt: str,
        system: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> str:
        """Generate text using Ollama."""
        try:
            messages = []
            if system:
                messages.append({"role": "system", "content": system})
            messages.append({"role": "user", "content": prompt})

            response = await self.client.post(
                "/api/chat",
                json={
                    "model": self.model,
                    "messages": messages,
                    "stream": False,
                    "options": {
                        "temperature": temperature,
                        "num_predict": max_tokens,
                        **kwargs,
                    },
                },
            )
            response.raise_for_status()
            data = response.json()
            return data.get("message", {}).get("content", "")
        except Exception as e:
            logger.exception("ollama_generation_failed", error=str(e))
            raise

    async def generate_json(
        self,
        prompt: str,
        system: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Generate JSON using Ollama."""
        system_prompt = (system or "") + "\n\nRespond with valid JSON only, no markdown formatting."
        response_text = await self.generate(
            prompt=prompt,
            system=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs,
        )

        # Try to extract JSON from response
        try:
            # Remove markdown code blocks if present
            if response_text.startswith("```json"):
                response_text = response_text[7:]
            if response_text.startswith("```"):
                response_text = response_text[3:]
            if response_text.endswith("```"):
                response_text = response_text[:-3]

            return json.loads(response_text.strip())
        except json.JSONDecodeError as e:
            logger.exception("ollama_json_parse_failed", response=response_text[:200])
            raise ValueError(f"Failed to parse JSON from Ollama response: {e}")

    async def close(self) -> None:
        """Close the HTTP client."""
        await self.client.aclose()


class OllamaEmbeddingProvider(EmbeddingProvider):
    """Ollama-based embedding provider."""

    def __init__(self, base_url: str = "http://localhost:11434", model: str = "nomic-embed-text"):
        """Initialize Ollama Embedding provider.
        
        Args:
            base_url: Ollama server URL
            model: Embedding model available in Ollama (e.g., 'nomic-embed-text', 'mxbai-embed-large')
        """
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.client = httpx.AsyncClient(base_url=self.base_url, timeout=60.0)

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed multiple texts using Ollama."""
        if not texts:
            return []

        try:
            embeddings = []
            for text in texts:
                response = await self.client.post(
                    "/api/embed",
                    json={
                        "model": self.model,
                        "input": text,
                    },
                )
                response.raise_for_status()
                data = response.json()
                embeddings.append(data.get("embeddings", [[]])[0])
            return embeddings
        except Exception as e:
            logger.exception("ollama_embedding_failed", error=str(e))
            raise

    async def embed_query(self, query: str) -> list[float]:
        """Embed a single query using Ollama."""
        vectors = await self.embed_texts([query])
        return vectors[0] if vectors else []

    async def close(self) -> None:
        """Close the HTTP client."""
        await self.client.aclose()
