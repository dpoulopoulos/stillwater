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


def test_settings_error_does_not_show_the_other_values(monkeypatch: pytest.MonkeyPatch) -> None:
    # Without the rule in the settings, the text of an error has the first 25 characters of the
    # other values. The session secret is the first value, so its first 5 characters are there.
    monkeypatch.setenv("SESSION_SECRET", "s3cr3")
    monkeypatch.delenv("GOOGLE_CLIENT_SECRET")

    with pytest.raises(ValidationError) as raised:
        Settings()

    assert "s3cr3" not in str(raised.value)
    assert "input_value" not in str(raised.value)


def test_settings_read_the_google_client(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "a-client-id.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "a-client-secret")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", "http://localhost:8000/api/auth/google/callback")

    settings = Settings()

    assert settings.google_client_id == "a-client-id.apps.googleusercontent.com"
    assert settings.google_client_secret.get_secret_value() == "a-client-secret"
    assert settings.google_redirect_uri == "http://localhost:8000/api/auth/google/callback"
    assert "a-client-secret" not in repr(settings)


@pytest.mark.parametrize("variable", ["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REDIRECT_URI"])
def test_settings_need_each_value_of_the_google_client(monkeypatch: pytest.MonkeyPatch, variable: str) -> None:
    monkeypatch.delenv(variable, raising=False)

    with pytest.raises(ValidationError, match=variable.lower()):
        Settings()
