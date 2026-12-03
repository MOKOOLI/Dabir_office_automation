from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "DABIR API"
    app_version: str = "0.1.0"
    environment: str = "development"
    database_url: str = "sqlite:///./dabir_dev.db"
    api_v1_prefix: str = "/api/v1"
    secret_key: str = "dabir-development-only-change-this-secret"
    frontend_base_url: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""

    @model_validator(mode="after")
    def validate_security_settings(self):
        if self.environment.lower() in {"production", "prod"}:
            if (
                self.secret_key == "dabir-development-only-change-this-secret"
                or len(self.secret_key) < 32
                or any(marker in self.secret_key.lower() for marker in ("replace", "change-me", "placeholder"))
            ):
                raise ValueError("در محیط عملیاتی، SECRET_KEY تصادفی و حداقل ۳۲ نویسه‌ای الزامی است")
            if not self.frontend_base_url.startswith("https://"):
                raise ValueError("در محیط عملیاتی، FRONTEND_BASE_URL باید HTTPS باشد")
        return self

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
