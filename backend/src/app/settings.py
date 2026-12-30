from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """The settings of the app. Each one comes from an environment variable of the same name."""

    # Example: postgresql+psycopg://user:password@host:5432/name
    database_url: str


@lru_cache
def get_settings() -> Settings:
    """Read the settings one time, at the first use."""
    return Settings()
