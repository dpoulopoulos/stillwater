import pytest
from pydantic import ValidationError

from app.settings import Settings


def test_settings_read_the_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:secret@host:5432/name")

    settings = Settings()

    assert settings.database_url == "postgresql+psycopg://user:secret@host:5432/name"


def test_settings_need_the_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(ValidationError):
        Settings()
