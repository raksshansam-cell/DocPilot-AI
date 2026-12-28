"""Application configuration using Pydantic Settings."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Runtime settings for DocPilot AI."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = Field(default="127.0.0.1", alias="DOCPILOT_HOST")
    port: int = Field(default=8000, alias="DOCPILOT_PORT")

    data_dir: Path = Field(default=PROJECT_ROOT / "data" / "runtime", alias="DOCPILOT_DATA_DIR")
    upload_dir: Path = Field(default=PROJECT_ROOT / "data" / "uploads", alias="DOCPILOT_UPLOAD_DIR")
    export_dir: Path = Field(default=PROJECT_ROOT / "data" / "exports", alias="DOCPILOT_EXPORT_DIR")
    model_cache_dir: Path = Field(
        default=PROJECT_ROOT / "data" / "model_cache", alias="DOCPILOT_MODEL_CACHE_DIR"
    )
    db_path: Path = Field(
        default=PROJECT_ROOT / "data" / "runtime" / "docpilot.db", alias="DOCPILOT_DB_PATH"
    )
    demo_dir: Path = Field(default=PROJECT_ROOT / "data" / "demo")

    max_file_size_mb: int = Field(default=25, alias="DOCPILOT_MAX_FILE_SIZE_MB")
    max_pages: int = Field(default=100, alias="DOCPILOT_MAX_PAGES")
    max_workers: int = Field(default=2, alias="DOCPILOT_MAX_WORKERS")
    archive_max_bytes: int = Field(default=104_857_600, alias="DOCPILOT_ARCHIVE_MAX_BYTES")

    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    groq_model: str = Field(default="openai/gpt-oss-20b", alias="GROQ_MODEL")
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-3.5-flash-lite", alias="GEMINI_MODEL")
    default_provider: str = Field(default="groq", alias="DOCPILOT_DEFAULT_PROVIDER")
    ai_timeout_seconds: float = Field(default=45.0, alias="DOCPILOT_AI_TIMEOUT_SECONDS")
    ai_max_retries: int = Field(default=3, alias="DOCPILOT_AI_MAX_RETRIES")

    def ensure_directories(self) -> None:
        """Create required runtime directories if they do not exist."""
        for path in (
            self.data_dir,
            self.upload_dir,
            self.export_dir,
            self.model_cache_dir,
            self.db_path.parent,
        ):
            path.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance with ensured directories."""
    settings = Settings()
    settings.ensure_directories()
    return settings
