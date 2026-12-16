import time
from typing import Annotated

from app.core.auth import verify_google_person
from app.core.config import KEY_LIFETIME_SECONDS, KEY_SECRET
from app.core.requests import KeyResponse
from app.core.types import Person
from app.utils.keys import issue_key
from fastapi import APIRouter, Depends

router = APIRouter(prefix="/keys")


@router.post("")
def create_key(
    person: Annotated[Person, Depends(verify_google_person)],
) -> KeyResponse:
    expires_at = int(time.time()) + KEY_LIFETIME_SECONDS
    return KeyResponse(
        key=issue_key(
            email=person.email, secret=KEY_SECRET, expires_at=expires_at
        ),
        expires_at=expires_at,
    )
