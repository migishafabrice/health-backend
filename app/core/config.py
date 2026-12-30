import re
from typing import List, Optional

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_SCHEMA_IDENT_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")
_KNOWN_INSECURE_SECRETS = {
    "diacare_super_secret_jwt_key_change_in_production_2026",
    "your_secret_jwt_key",
    "change_me",
    "secret",
}


class Settings(BaseSettings):
    PROJECT_NAME: str = "DiaCare Health Backend"
    VERSION: str = "2.0.0"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: str = "development"  # development | test | staging | production

    # Database Settings
    DB_CONNECTION_STRING: Optional[str] = None
    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_NAME: str = "health_db"
    DB_USERNAME: str = "postgres"
    DB_PASSWORD: str = ""
    DB_SCHEMA: str = "diacaredb"

    # Security (MUST be supplied via environment/.env — no hardcoded production fallback)
    SECRET_KEY: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60  # 1 hour
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # Rate Limiting
    RATE_LIMIT_ENABLED: bool = True
    # Header in which the hosting proxy puts the visitor's real address. Set it only if the
    # proxy always overwrites it: otherwise visitors can invent one and avoid the limits.
    CLIENT_IP_HEADER: str = ""

    # Gemini AI (backend-only)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"

    # Outgoing email, used only for password reset codes. Reset is off while these are empty.
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""
    SMTP_USE_SSL: bool = False  # True for port 465; otherwise STARTTLS is required

    # CORS — explicit origins by default (never wildcard with credentials)
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    @field_validator("DB_SCHEMA")
    @classmethod
    def _validate_db_schema(cls, value: str) -> str:
        clean = value.strip()
        if not _SCHEMA_IDENT_RE.match(clean):
            raise ValueError("DB_SCHEMA must be a valid SQL identifier.")
        return clean

    @field_validator("ALGORITHM")
    @classmethod
    def _validate_algorithm(cls, value: str) -> str:
        allowed = {"HS256", "HS384", "HS512"}
        if value not in allowed:
            raise ValueError(f"Unsupported JWT algorithm '{value}'. Allowed: {sorted(allowed)}")
        return value

    @model_validator(mode="after")
    def _validate_security_settings(self) -> "Settings":
        env = self.ENVIRONMENT.strip().lower()
        key = self.SECRET_KEY.strip()
        if not key or len(key) < 32:
            raise ValueError(
                "SECRET_KEY must be configured in environment/.env with at least 32 characters."
            )
        if key.lower() in _KNOWN_INSECURE_SECRETS or key.startswith("CHANGE_ME"):
            if env in {"production", "staging"}:
                raise ValueError(
                    "Refusing to start with an insecure or placeholder SECRET_KEY in production/staging."
                )
        return self

    @property
    def DATABASE_URL_ASYNC(self) -> str:
        if self.DB_CONNECTION_STRING:
            url = self.DB_CONNECTION_STRING
            if url.startswith("postgresql://"):
                url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
            elif url.startswith("postgres://"):
                url = url.replace("postgres://", "postgresql+asyncpg://", 1)
            # Strip libpq-specific query params handled by asyncpg connect_args
            url = re.sub(r"[&?]sslmode=[^&]*", "", url)
            url = re.sub(r"[&?]channel_binding=[^&]*", "", url)
            url = re.sub(r"[&?]options=[^&]*", "", url)
            url = re.sub(r"\?&", "?", url)
            url = re.sub(r"&{2,}", "&", url)
            url = re.sub(r"[?&]$", "", url)
            return url
        if self.DB_HOST == "sqlite":
            return "sqlite+aiosqlite:///./health_db.sqlite"
        return (
            f"postgresql+asyncpg://{self.DB_USERNAME}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )

    @property
    def DATABASE_URL_SYNC(self) -> str:
        if self.DB_CONNECTION_STRING:
            return self.DB_CONNECTION_STRING
        if self.DB_HOST == "sqlite":
            return "sqlite:///./health_db.sqlite"
        return (
            f"postgresql://{self.DB_USERNAME}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )

    @property
    def REQUIRES_SSL(self) -> bool:
        """Whether the DB connection requires verified TLS."""
        conn = self.DB_CONNECTION_STRING or ""
        return (
            ("sslmode=require" in conn)
            or ("sslmode=verify-full" in conn)
            or ("neon.tech" in conn)
            or ("supabase" in conn)
            or ("neondb" in (self.DB_NAME or ""))
        )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
