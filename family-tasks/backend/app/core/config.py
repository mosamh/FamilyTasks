from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./family_tasks.db"
    secret_key: str = "local-development-secret-key-change-before-deploy-1234"
    access_token_minutes: int = 30
    refresh_token_days: int = 30
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:admin@example.com"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    app_base_url: str = "http://localhost:3000"
    env: str = "dev"
    scheduler_enabled: bool = True

    @model_validator(mode="after")
    def require_production_secret(self):
        if self.env == "prod" and (
            len(self.secret_key) < 32
            or self.secret_key
            in {
                "change-this-to-a-long-random-secret",
                "local-development-secret-key-change-before-deploy-1234",
            }
        ):
            raise ValueError("SECRET_KEY must be at least 32 characters in production")
        return self


settings = Settings()
