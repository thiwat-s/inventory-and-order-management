from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Literal


class Settings(BaseSettings):
    database_url: str = (
        "postgresql+psycopg://stockflow:stockflow@localhost:5432/stockflow"
    )
    jwt_secret: str = Field(default="development-only-change-me-change-before-deploy", min_length=32)
    access_token_minutes: int = Field(default=60, gt=0, le=1440)
    app_environment: Literal["development", "test", "production"] = "development"

    @model_validator(mode="after")
    def require_production_secret(self):
        placeholders = ("development-only-", "replace-with-", "change-me")
        if self.app_environment == "production" and self.jwt_secret.startswith(placeholders):
            raise ValueError("JWT_SECRET must be set to a random, non-placeholder value in production")
        return self
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
