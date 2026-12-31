from functools import lru_cache

from pydantic import EmailStr, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    """The settings of the database. Each one comes from an environment variable of the same name.

    The migrations read only these settings, so they need no secret of the app.
    """

    # Example: postgresql+psycopg://user:password@host:5432/name
    database_url: str


class Settings(BaseSettings):
    """The other settings of the app. Each one comes from an environment variable of the same name."""

    # pydantic puts the input values in the text of a validation error. An error for one setting
    # shows the values of the others, and some of them are secrets. Hide the values.
    model_config = SettingsConfigDict(hide_input_in_errors=True)

    # The key that signs the session cookie. A new key signs out all the users.
    session_secret: SecretStr
    # Send the session cookie only on HTTPS. Set this to false only for local development on plain HTTP.
    session_https_only: bool = True
    # The client ID and the client secret that Google gave to the app.
    google_client_id: str
    google_client_secret: SecretStr
    # The address that Google sends the browser back to after the sign-in. The client at Google
    # must have exactly this address.
    google_redirect_uri: str
    # The mail server that sends the emails of the app.
    smtp_host: str
    # 587 is the port where a mail server accepts an email from an app.
    smtp_port: int = 587
    # Change the connection to TLS with STARTTLS, before the login and the email. Set this to false
    # only for a mail catcher in local development.
    smtp_tls: bool = True
    # The user name and the password for the mail server. With an empty user name, the app does not log in.
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    # The address that each email comes from.
    email_from: EmailStr


@lru_cache
def get_database_settings() -> DatabaseSettings:
    """Read the settings of the database one time, at the first use."""
    return DatabaseSettings()


@lru_cache
def get_settings() -> Settings:
    """Read the other settings one time, at the first use."""
    return Settings()
