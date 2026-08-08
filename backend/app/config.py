from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    # Always load the repository root .env, regardless of current working directory.
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    log_level: str = "INFO"
    app_secret_key: str = "dev-secret-change-me"
    jwt_secret_key: str = "dev-jwt-change-me"

    postgres_db: str = "resume_ai"
    postgres_user: str = "resume_ai"
    postgres_password: str = "resume_ai_dev"
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    redis_password: str = "redis_dev"
    redis_host: str = "localhost"
    redis_port: int = 6379
    job_queue_name: str = "resume-jobs"

    s3_endpoint: str = "http://localhost:9000"
    s3_bucket: str = "resume-artifacts"
    s3_region: str = "us-east-1"
    minio_root_user: str = "resume-ai-root"
    minio_root_password: str = "minio_dev_password"

    # LLM Provider Configuration
    # Options: 'openai', 'azure', 'ollama'
    llm_provider: str = "openai"
    embedding_provider: str = "openai"
    agent_runtime: str = "classic"  # classic | langgraph

    # OpenAI Configuration
    openai_api_key: str = ""
    openai_model: str = "gpt-4.1-mini"
    embedding_model: str = "text-embedding-3-small"

    # Azure OpenAI Configuration
    azure_api_key: str = ""
    azure_endpoint: str = ""
    azure_deployment: str = ""  # Deployment name for chat/generation
    azure_embedding_deployment: str = ""  # Deployment name for embeddings
    azure_api_version: str = "2024-02-15-preview"

    # Ollama Configuration (local LLM)
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:latest"
    ollama_embedding_model: str = "nomic-embed-text"

    # RAG Configuration
    rag_top_k: int = 8
    ats_only_mode: bool = True

    cors_origins: str = "http://localhost:5173"
    backend_port: int = 8000

    mcp_connectors_enabled: bool = False
    mcp_email_enabled: bool = False
    mcp_calendar_enabled: bool = False
    mcp_job_portals_enabled: bool = False
    oauth_redirect_uri: str = "http://localhost:8000/api/v1/integrations/oauth/callback"
    google_client_id: str = ""
    google_client_secret: str = ""
    microsoft_client_id: str = ""
    microsoft_client_secret: str = ""
    job_portal_client_id: str = ""
    job_portal_client_secret: str = ""

    latex_input_dir: Path = Path("./.runtime/latex/input")
    latex_output_dir: Path = Path("./.runtime/latex/output")
    chroma_dir: Path = Path("./.runtime/chroma")

    @property
    def database_url(self) -> str:
        user = quote_plus(self.postgres_user)
        password = quote_plus(self.postgres_password)
        return (
            f"postgresql+asyncpg://{user}:{password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def redis_url(self) -> str:
        return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/0"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
