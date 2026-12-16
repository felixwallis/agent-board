import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Annotated

from app.core.config import ALLOWED_DOMAIN, KEY_SECRET, TASKS_SERVICE_ACCOUNT
from app.core.types import BoardException, Person
from app.utils.keys import KEY_PREFIX, read_key_email
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from google.auth import exceptions as google_exceptions
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

bearer = HTTPBearer()


@dataclass(frozen=True)
class GoogleIdentity:
    email: str
    email_verified: bool
    hosted_domain: str
    expires_at: float


class GoogleTokenVerifier:
    def __init__(self, audience: str | list[str], cache_size: int):
        self._audience = audience
        self._cache_size = cache_size
        self._transport = google_requests.Request()
        self._cache: dict[str, GoogleIdentity] = {}

    def verify(self, token: str) -> GoogleIdentity:
        cached = self._cache.get(token)
        if cached is not None and cached.expires_at > time.time():
            return cached
        try:
            claims = id_token.verify_token(
                token, self._transport, audience=self._audience
            )
        except (ValueError, google_exceptions.GoogleAuthError) as error:
            raise BoardException(
                message="The identity token is not valid", status_code=401
            ) from error
        identity = parse_identity(claims=claims)
        if len(self._cache) >= self._cache_size:
            self._cache.clear()
        self._cache[token] = identity
        return identity


def parse_identity(claims: Mapping[str, object]) -> GoogleIdentity:
    email = claims.get("email")
    expires_at = claims.get("exp")
    if not isinstance(email, str) or not isinstance(expires_at, int):
        raise BoardException(
            message="The identity token has no email", status_code=401
        )
    hosted_domain = claims.get("hd")
    return GoogleIdentity(
        email=email.lower(),
        email_verified=claims.get("email_verified") is True,
        hosted_domain=hosted_domain if isinstance(hosted_domain, str) else "",
        expires_at=float(expires_at),
    )


def verify_person(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
) -> Person:
    if credentials.credentials.startswith(KEY_PREFIX):
        return Person(
            email=read_key_email(key=credentials.credentials, secret=KEY_SECRET)
        )
    return verify_google_person(request=request, credentials=credentials)


def verify_google_person(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
) -> Person:
    identity = request.app.state.person_verifier.verify(credentials.credentials)
    if not identity.email_verified:
        raise BoardException(
            message="The Google account email is not verified",
            status_code=403,
        )
    if identity.hosted_domain != ALLOWED_DOMAIN:
        raise BoardException(
            message=f"Only {ALLOWED_DOMAIN} Google Workspace accounts "
            "can use this board",
            status_code=403,
        )
    return Person(email=identity.email)


def verify_task_caller(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
) -> None:
    identity = request.app.state.task_verifier.verify(credentials.credentials)
    if identity.email != TASKS_SERVICE_ACCOUNT.lower():
        raise BoardException(
            message="Only the task queue can call this route",
            status_code=403,
        )
