from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().with_name(".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    supabase_url: str = Field(min_length=1)
    supabase_publishable_key: str = Field(min_length=1)
    openai_api_key: SecretStr = Field(min_length=1)
    openai_model: str = "gpt-6-luna"


settings = Settings()
