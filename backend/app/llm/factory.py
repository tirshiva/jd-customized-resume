"""Factory for creating LLM and Embedding providers based on configuration."""

from typing import Literal

from app.llm.base import EmbeddingProvider, LLMProvider
from app.llm.providers.azure import AzureOpenAIEmbeddingProvider, AzureOpenAIProvider
from app.llm.providers.ollama import OllamaEmbeddingProvider, OllamaProvider
from app.llm.providers.openai import OpenAIEmbeddingProvider, OpenAIProvider
from app.logging import logger


def create_llm_provider(
    provider_type: Literal["openai", "azure", "ollama"],
    **kwargs,
) -> LLMProvider:
    """Create an LLM provider based on type.
    
    Args:
        provider_type: Type of provider ('openai', 'azure', 'ollama')
        **kwargs: Provider-specific configuration
        
    Returns:
        Initialized LLM provider
        
    Raises:
        ValueError: If provider_type is unknown or required config is missing
    """
    if provider_type == "openai":
        api_key = kwargs.get("openai_api_key")
        if not api_key:
            raise ValueError("openai_api_key is required for OpenAI provider")
        model = kwargs.get("openai_model", "gpt-4.1-mini")
        logger.info("creating_llm_provider", type="openai", model=model)
        return OpenAIProvider(api_key=api_key, model=model)

    elif provider_type == "azure":
        api_key = kwargs.get("azure_api_key")
        endpoint = kwargs.get("azure_endpoint")
        deployment = kwargs.get("azure_deployment")
        if not all([api_key, endpoint, deployment]):
            raise ValueError(
                "azure_api_key, azure_endpoint, and azure_deployment are required for Azure provider"
            )
        api_version = kwargs.get("azure_api_version", "2024-02-15-preview")
        logger.info("creating_llm_provider", type="azure", deployment=deployment)
        return AzureOpenAIProvider(
            api_key=api_key,
            endpoint=endpoint,
            deployment=deployment,
            api_version=api_version,
        )

    elif provider_type == "ollama":
        base_url = kwargs.get("ollama_base_url", "http://localhost:11434")
        model = kwargs.get("ollama_model", "llama3.2:latest")
        logger.info("creating_llm_provider", type="ollama", model=model, url=base_url)
        return OllamaProvider(base_url=base_url, model=model)

    else:
        raise ValueError(f"Unknown LLM provider type: {provider_type}")


def create_embedding_provider(
    provider_type: Literal["openai", "azure", "ollama"],
    **kwargs,
) -> EmbeddingProvider:
    """Create an Embedding provider based on type.
    
    Args:
        provider_type: Type of provider ('openai', 'azure', 'ollama')
        **kwargs: Provider-specific configuration
        
    Returns:
        Initialized Embedding provider
        
    Raises:
        ValueError: If provider_type is unknown or required config is missing
    """
    if provider_type == "openai":
        api_key = kwargs.get("openai_api_key")
        if not api_key:
            raise ValueError("openai_api_key is required for OpenAI embeddings")
        model = kwargs.get("embedding_model", "text-embedding-3-small")
        logger.info("creating_embedding_provider", type="openai", model=model)
        return OpenAIEmbeddingProvider(api_key=api_key, model=model)

    elif provider_type == "azure":
        api_key = kwargs.get("azure_api_key")
        endpoint = kwargs.get("azure_endpoint")
        deployment = kwargs.get("azure_embedding_deployment")
        if not all([api_key, endpoint, deployment]):
            raise ValueError(
                "azure_api_key, azure_endpoint, and azure_embedding_deployment are required for Azure embeddings"
            )
        api_version = kwargs.get("azure_api_version", "2024-02-15-preview")
        logger.info("creating_embedding_provider", type="azure", deployment=deployment)
        return AzureOpenAIEmbeddingProvider(
            api_key=api_key,
            endpoint=endpoint,
            deployment=deployment,
            api_version=api_version,
        )

    elif provider_type == "ollama":
        base_url = kwargs.get("ollama_base_url", "http://localhost:11434")
        model = kwargs.get("ollama_embedding_model", "nomic-embed-text")
        logger.info("creating_embedding_provider", type="ollama", model=model, url=base_url)
        return OllamaEmbeddingProvider(base_url=base_url, model=model)

    else:
        raise ValueError(f"Unknown embedding provider type: {provider_type}")
