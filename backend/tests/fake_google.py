import base64
import time
from urllib.parse import parse_qs, unquote_plus, urlencode, urlsplit

import httpx2
from joserfc import jwt
from joserfc.jwk import RSAKey

ISSUER = "https://accounts.google.com"
DISCOVERY_URL = f"{ISSUER}/.well-known/openid-configuration"
AUTHORIZATION_URL = f"{ISSUER}/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
KEYS_URL = "https://www.googleapis.com/oauth2/v3/certs"

# An RSA key is slow to make, so all the tests share this one.
_SIGNING_KEY = RSAKey.generate_key(2048, parameters={"use": "sig", "alg": "RS256", "kid": "key-1"})


class FakeGoogle:
    """A stand-in for Google. It answers the requests that fastgate sends to Google.

    Give `handle` to an `httpx2.MockTransport`. Then no request leaves the machine.
    """

    def __init__(self, client_id: str, client_secret: str) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        # The address of each request that the fake received, in order.
        self.calls: list[str] = []
        # What Google says about the person who signs in. A test can change a value, or remove one.
        self.person: dict[str, object] = {
            "sub": "google-user-1",
            "email": "ada@example.com",
            "email_verified": True,
            "name": "Ada Lovelace",
        }
        # The values of each sign-in in progress, by its code.
        self._sign_ins: dict[str, dict[str, str]] = {}

    def sign_in(self, authorization_url: str) -> str:
        """Sign the person in, as the page of Google does.

        Give the address that the app sent the browser to. This returns the address that Google sends
        the browser back to, with a code and the state.
        """
        params = {key: values[0] for key, values in parse_qs(urlsplit(authorization_url).query).items()}
        code = f"code-{len(self._sign_ins) + 1}"
        self._sign_ins[code] = params
        return f"{params['redirect_uri']}?{urlencode({'code': code, 'state': params['state']})}"

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        """Answer a request to Google."""
        url = str(request.url)
        self.calls.append(url)
        if url == DISCOVERY_URL:
            return httpx2.Response(200, json=self._metadata())
        if url == KEYS_URL:
            return httpx2.Response(200, json={"keys": [_SIGNING_KEY.as_dict(private=False)]})
        if url == TOKEN_URL:
            return self._token(request)
        return httpx2.Response(404)

    @staticmethod
    def _metadata() -> dict[str, object]:
        """Give the discovery document. It has the fields of Google that fastgate reads."""
        return {
            "issuer": ISSUER,
            "authorization_endpoint": AUTHORIZATION_URL,
            "token_endpoint": TOKEN_URL,
            "jwks_uri": KEYS_URL,
            "id_token_signing_alg_values_supported": ["RS256"],
            "token_endpoint_auth_methods_supported": ["client_secret_post", "client_secret_basic"],
        }

    def _token(self, request: httpx2.Request) -> httpx2.Response:
        """Exchange a code for an ID token, as the token endpoint does."""
        form = {key: values[0] for key, values in parse_qs(request.content.decode()).items()}
        if not self._is_the_client(request, form):
            return httpx2.Response(401, json={"error": "invalid_client"})
        sign_in = self._sign_ins.pop(form.get("code", ""), None)
        if sign_in is None or sign_in["redirect_uri"] != form.get("redirect_uri"):
            return httpx2.Response(400, json={"error": "invalid_grant"})
        now = int(time.time())
        claims = {
            "iss": ISSUER,
            "aud": self.client_id,
            "exp": now + 300,
            "iat": now,
            "nonce": sign_in["nonce"],
            **self.person,
        }
        id_token = jwt.encode({"alg": "RS256", "kid": _SIGNING_KEY.kid}, claims, _SIGNING_KEY)
        answer = {"access_token": "access-token-1", "token_type": "Bearer", "expires_in": 300, "id_token": id_token}
        return httpx2.Response(200, json=answer)

    def _is_the_client(self, request: httpx2.Request, form: dict[str, str]) -> bool:
        """Tell if the request has the ID and the secret of the client, in the header or in the form."""
        scheme, _, credentials = request.headers.get("authorization", "").partition(" ")
        if scheme == "Basic":
            encoded_id, _, encoded_secret = base64.b64decode(credentials).decode().partition(":")
            client_id, client_secret = unquote_plus(encoded_id), unquote_plus(encoded_secret)
        else:
            client_id, client_secret = form.get("client_id", ""), form.get("client_secret", "")
        return client_id == self.client_id and client_secret == self.client_secret
