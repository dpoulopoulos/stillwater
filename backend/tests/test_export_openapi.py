import json
from pathlib import Path

import pytest

from app.main import app
from scripts.export_openapi import main

# The script sets environment variables, so each test puts the environment back.
pytestmark = pytest.mark.usefixtures("kept_environment")


def test_the_script_writes_the_schema_of_the_app(tmp_path: Path) -> None:
    schema_file = tmp_path / "openapi.json"

    assert main([str(schema_file)]) == 0

    assert json.loads(schema_file.read_text(encoding="utf-8")) == app.openapi()


def test_the_schema_has_the_route_of_the_signed_in_user(tmp_path: Path) -> None:
    schema_file = tmp_path / "openapi.json"

    main([str(schema_file)])

    assert "get" in json.loads(schema_file.read_text(encoding="utf-8"))["paths"]["/api/v1/me"]


def test_the_file_is_easy_to_compare(tmp_path: Path) -> None:
    schema_file = tmp_path / "openapi.json"

    main([str(schema_file)])

    # One value on each line, and a new line at the end, so `git diff` shows a change clearly.
    text = schema_file.read_text(encoding="utf-8")
    assert text.startswith('{\n  "openapi": ')
    assert text.endswith("}\n")


def test_the_script_writes_the_same_file_each_time(tmp_path: Path) -> None:
    first, second = tmp_path / "first.json", tmp_path / "second.json"

    main([str(first)])
    main([str(second)])

    assert first.read_bytes() == second.read_bytes()


def test_the_script_needs_no_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    schema_file = tmp_path / "openapi.json"
    for name in (
        "DATABASE_URL",
        "SESSION_SECRET",
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
        "GOOGLE_REDIRECT_URI",
        "SMTP_HOST",
        "EMAIL_FROM",
    ):
        monkeypatch.delenv(name, raising=False)

    assert main([str(schema_file)]) == 0

    # The values of the settings are not in the schema, so it is the same as with the real ones.
    assert json.loads(schema_file.read_text(encoding="utf-8")) == app.openapi()


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("SESSION_SECRET", ""),
        ("SESSION_SECRET", "short"),
        ("GOOGLE_CLIENT_ID", ""),
        ("GOOGLE_CLIENT_SECRET", ""),
        ("GOOGLE_REDIRECT_URI", ""),
        ("EMAIL_FROM", ""),
        ("EMAIL_FROM", "not-an-address"),
    ],
)
def test_the_script_does_not_use_a_value_from_the_shell(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, variable: str, value: str
) -> None:
    schema_file = tmp_path / "openapi.json"
    # This is the state of a `.env` file that a person filled only in part, and then exported.
    monkeypatch.setenv(variable, value)

    assert main([str(schema_file)]) == 0

    assert json.loads(schema_file.read_text(encoding="utf-8")) == app.openapi()
