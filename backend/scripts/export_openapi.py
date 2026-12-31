"""Write the OpenAPI schema of the backend to a file.

The frontend makes its API client from this file. Run it after each change in the API:

    uv run python -m scripts.export_openapi ../frontend/openapi.json
"""

import argparse
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

# The app does not start without these settings, but their values are not in the schema.
# With these sample values, the script needs no `.env` file and no secret.
_SAMPLE_SETTINGS = {
    "SESSION_SECRET": "a-sample-secret-only-for-the-schema",
    "GOOGLE_CLIENT_ID": "sample-client-id.apps.googleusercontent.com",
    "GOOGLE_CLIENT_SECRET": "sample-client-secret",
    "GOOGLE_REDIRECT_URI": "http://localhost:8000/api/auth/google/callback",
    "SMTP_HOST": "smtp.example.com",
    "EMAIL_FROM": "stillwater@example.com",
}


def render_schema() -> str:
    """Give the schema as JSON text, with one value on each line, so `git diff` shows a change clearly."""
    # A value from the shell has no use here, and it can be empty or not valid. The sample values replace it.
    os.environ.update(_SAMPLE_SETTINGS)
    # Python makes an app when it imports this module, so the settings must be there first.
    from app.main import create_app

    # The schema needs no database, and this does not start the app.
    return json.dumps(create_app().openapi(), indent=2, ensure_ascii=False) + "\n"


def main(arguments: Sequence[str] | None = None) -> int:
    """Write the schema to the file that the arguments name, and give the exit code."""
    parser = argparse.ArgumentParser(description="Write the OpenAPI schema of the backend to a file.")
    parser.add_argument("file", type=Path, help="the file to write, for example ../frontend/openapi.json")
    schema_file: Path = parser.parse_args(arguments).file
    schema_file.write_text(render_schema(), encoding="utf-8")
    print(f"The schema is in {schema_file}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
