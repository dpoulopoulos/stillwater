from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings


class DatabaseSettings(BaseSettings):
    """The settings of the database. Each one comes from an environment variable of the same name.

    The migrations read only these settings, so they need no secret of the app.
    """

    # Example: postgresql+psycopg://user:password@host:5432/name
    database_url: str


class Settings(BaseSettings):
    """The other settings of the app. Each one comes from an environment variable of the same name."""

    # The key that signs the session cookie. A new key signs out all the users.
    session_secret: SecretStr
    # Send the session cookie only on HTTPS. Set this to false only for local development on plain HTTP.
    session_https_only: bool = True


@lru_cache
def get_database_settings() -> DatabaseSettings:
    """Read the settings of the database one time, at the first use."""
    return DatabaseSettings()


@lru_cache
def get_settings() -> Settings:
    """Read the other settings one time, at the first use."""
    return Settings()
