from fastgate import ProviderConfig

from app.settings import Settings

# The issuer URL of Google. It is the same for each client.
GOOGLE_ISSUER = "https://accounts.google.com"
# What the app asks Google for: who the person is, their name, and their email address.
GOOGLE_SCOPES = ("openid", "profile", "email")


def google_config(settings: Settings) -> ProviderConfig:
    """Give the settings of the Google client, in the form that fastgate reads.

    All the values are arguments. For an argument that is not there, fastgate reads a FASTGATE_
    variable, and those variables hold the settings of one provider only. Thus a second provider
    can come later, with settings of its own.
    """
    return ProviderConfig(
        issuer=GOOGLE_ISSUER,
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        redirect_uri=settings.google_redirect_uri,
        scopes=GOOGLE_SCOPES,
    )
