from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str
    models_config_path: Path = Path("config/models.yaml")
    policy_path: Path = Path("config/policy.yaml")


@lru_cache
def get_settings() -> Settings:
    return Settings()
