from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: str = "development"
    app_name: str = "PRIVACYTRACE"
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"

    secret_key: str = Field(..., min_length=32)
    device_token_pepper: str = Field(..., min_length=32)
    vault_encryption_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    cors_allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173,https://localhost"
    chrome_extension_origin: str = ""

    database_url: str
    redis_url: str = "redis://localhost:6379/0"

    rate_limit_per_minute: int = 240
    ingestion_rate_limit_per_minute: int = 180

    default_retention_days: int = 90
    alert_retention_days: int = 180
    audit_log_retention_days: int = 365
    max_evidence_file_bytes: int = 5 * 1024 * 1024
    enable_mock_dsar_api: bool = False

    # Password reset & optional SMTP delivery
    password_reset_expire_minutes: int = 15
    frontend_base_url: str = "http://127.0.0.1:5173"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "no-reply@privacytrace.local"
    smtp_use_tls: bool = True

    tracker_seed_path: str = "/app/seed/trackers.json"

    @property
    def allowed_origins_list(self) -> List[str]:
        import re
        origins = [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]
        ext = self.chrome_extension_origin.strip()
        if ext and "REPLACE_WITH" not in ext and re.fullmatch(r"chrome-extension://[a-p]{32}", ext):
            origins.append(ext)
        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
