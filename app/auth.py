import hashlib
import secrets
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select

from app.database import SessionLocal
from app.errors import GatewayError
from app.models import ApiKey

bearer_scheme = HTTPBearer(auto_error=False)


def generate_api_key() -> str:
    return f"ef_{secrets.token_urlsafe(32)}"


def hash_api_key(raw_key: str) -> str:
    # Plain SHA-256 is enough because the keys are long and random. A slow hash like
    # bcrypt protects guessable passwords and would add latency to every request.
    return hashlib.sha256(raw_key.encode()).hexdigest()


async def require_api_key(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> ApiKey:
    if credentials is not None:
        key_hash = hash_api_key(credentials.credentials)
        query = select(ApiKey).where(ApiKey.key_hash == key_hash, ApiKey.is_active)
        async with SessionLocal() as session:
            api_key = await session.scalar(query)
        if api_key is not None:
            return api_key

    raise GatewayError(
        401,
        "Missing or invalid API key.",
        "authentication_error",
        headers={"WWW-Authenticate": "Bearer"},
    )
