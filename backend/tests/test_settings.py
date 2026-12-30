import pytest
from pydantic import ValidationError

from app.settings import DatabaseSettings, Settings


def test_database_settings_read_the_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:secret@host:5432/name")

    settings = DatabaseSettings()

    assert settings.database_url == "postgresql+psycopg://user:secret@host:5432/name"


def test_database_settings_need_the_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(ValidationError, match="database_url"):
        DatabaseSettings()


def test_migrations_need_only_the_database_url() -> None:
    # The migrations read these settings. A new field here is a new variable that each migration needs.
    assert set(DatabaseSettings.model_fields) == {"database_url"}


def test_app_settings_do_not_need_the_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)

    Settings()


def test_settings_read_the_session_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SESSION_SECRET", "a-sample-secret-with-32-or-more-characters")

    settings = Settings()

    assert settings.session_secret.get_secret_value() == "a-sample-secret-with-32-or-more-characters"


def test_settings_do_not_show_the_session_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SESSION_SECRET", "a-sample-secret-with-32-or-more-characters")

    settings = Settings()

    assert "a-sample-secret" not in repr(settings)


def test_settings_need_the_session_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SESSION_SECRET", raising=False)

    with pytest.raises(ValidationError, match="session_secret"):
        Settings()


def test_session_cookie_is_for_https_only_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SESSION_HTTPS_ONLY", raising=False)

    settings = Settings()

    assert settings.session_https_only is True


def test_settings_read_session_https_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SESSION_HTTPS_ONLY", "false")

    settings = Settings()

    assert settings.session_https_only is False
