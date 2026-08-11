import os
from typing import List, Optional, Union
from pydantic import AnyHttpUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "Diacare Health Backend"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"

    # Database Settings
    DB_CONNECTION_STRING: Optional[str] = None
    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_NAME: str = "health_db"
    DB_USERNAME: str = "postgres"
    DB_PASSWORD: str = "postgres"
    DB_SCHEMA: str = "diacaredb"

    # Security
    SECRET_KEY: str = "diacare_super_secret_jwt_key_change_in_production_2026"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 30  # 30 days

    # Gemini AI
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.6-flash"

    # CORS
    BACKEND_CORS_ORIGINS: List[str] = ["*"]

    @property
    def DATABASE_URL_ASYNC(self) -> str:
        if self.DB_CONNECTION_STRING:
            url = self.DB_CONNECTION_STRING
            if url.startswith("postgresql://"):
                url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
            elif url.startswith("postgres://"):
                url = url.replace("postgres://", "postgresql+asyncpg://", 1)
            import re
            # Strip asyncpg-incompatible query params.
            # sslmode is handled via connect_args for asyncpg.
            # channel_binding also is psycopg/libpq-specific.
            url = re.sub(r"[&?]sslmode=[^&]*", "", url)
            url = re.sub(r"[&?]channel_binding=[^&]*", "", url)
            # Also remove options param if present (asyncpg uses different syntax)
            url = re.sub(r"[&?]options=[^&]*", "", url)
            # Clean up dangling separators after removals
            url = re.sub(r"\?&", "?", url)
            url = re.sub(r"&{2,}", "&", url)
            url = re.sub(r"[?&]$", "", url)
            return url
        if self.DB_HOST == "sqlite":
            return "sqlite+aiosqlite:///./health_db.sqlite"
        return f"postgresql+asyncpg://{self.DB_USERNAME}:{self.DB_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"

    @property
    def DATABASE_URL_SYNC(self) -> str:
        if self.DB_CONNECTION_STRING:
            return self.DB_CONNECTION_STRING
        if self.DB_HOST == "sqlite":
            return "sqlite:///./health_db.sqlite"
        return f"postgresql://{self.DB_USERNAME}:{self.DB_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"

    @property
    def REQUIRES_SSL(self) -> bool:
        """Whether the DB connection requires SSL (Neon always does)."""
        conn = self.DB_CONNECTION_STRING or ""
        return ("sslmode=require" in conn) or ("neon.tech" in conn) or ("neondb" in (self.DB_NAME or ""))

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
