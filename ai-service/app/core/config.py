from pydantic_settings import BaseSettings
from dotenv import load_dotenv
import logging
from pathlib import Path

logger = logging.getLogger("uvicorn")

CURRENT_FILE = Path(__file__).resolve()
AI_SERVICE_DIR = CURRENT_FILE.parent.parent.parent
PROJECT_ROOT = AI_SERVICE_DIR.parent

ENV_PATH = PROJECT_ROOT / ".env"
if not ENV_PATH.exists():
    ENV_PATH = AI_SERVICE_DIR / ".env"

if ENV_PATH.exists():
    load_dotenv(ENV_PATH)
    logger.info(f".env file loaded from {ENV_PATH}")
else:
    logger.info("No .env file found; using defaults (SQLite backend + environment variables).")


class Settings(BaseSettings):
    LLM_API_KEY: str | None = None
    OPENAI_API_KEY: str | None = None
    OPENROUTER_API_KEY: str | None = None
    ANTHROPIC_API_KEY: str | None = None
    GROQ_API_KEY: str | None = None
    OLLAMA_BASE_URL: str = "http://localhost:11434"

    # Research tools
    FIRECRAWL_API_KEY: str | None = None
    FIRECRAWL_BASE_URL: str | None = None
    SEMANTIC_SCHOLAR_API_KEY: str | None = None

    # Default Models & Language
    DEFAULT_LLM_MODEL: str = "deepseek/deepseek-v4.1-flash-1017"
    DEFAULT_OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"
    DEFAULT_OPENROUTER_EMBEDDING_MODEL: str = "openai/text-embedding-3-small"
    DEFAULT_OLLAMA_EMBEDDING_MODEL: str = "nomic-embed-text"
    AURA_DEFAULT_LANGUAGE: str = "id"

    # Database (SQLite default; optional postgres / supabase opt-in)
    DB_BACKEND: str = "sqlite"
    SQLITE_DB_PATH: str | None = None
    DATABASE_URL: str | None = None
    SUPABASE_URL: str | None = None
    SUPABASE_SERVICE_KEY: str | None = None
    INTERNAL_API_KEY: str = "aura-internal-secret"

    model_config = {
        "env_file": str(ENV_PATH),
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


settings = Settings()
logger.info(f"Database backend configured: {settings.DB_BACKEND}")
