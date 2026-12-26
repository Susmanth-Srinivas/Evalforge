import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.database import SessionLocal
from app.models import ApiKey
from tests.conftest import add_api_key
from tests.fake_provider import FakeProvider
from tests.helpers import CHAT_URL, chat_body, get_logs


@pytest.mark.parametrize("header", [None, "Bearer wrong-key", "Basic abc", "Bearer "])
async def test_bad_credentials_are_rejected(
    anonymous_client: AsyncClient, provider: FakeProvider, header: str | None
) -> None:
    headers = {"Authorization": header} if header else {}
    response = await anonymous_client.post(CHAT_URL, json=chat_body(), headers=headers)

    assert response.status_code == 401
    assert response.json()["error"]["type"] == "authentication_error"
    assert provider.calls == []
    assert await get_logs() == []


async def test_inactive_key_is_rejected(anonymous_client: AsyncClient) -> None:
    raw_key = await add_api_key(is_active=False)
    headers = {"Authorization": f"Bearer {raw_key}"}
    response = await anonymous_client.post(CHAT_URL, json=chat_body(), headers=headers)

    assert response.status_code == 401


async def test_only_the_hash_is_stored() -> None:
    raw_key = await add_api_key()
    async with SessionLocal() as session:
        api_key = (await session.scalars(select(ApiKey))).one()

    assert api_key.key_hash != raw_key
    assert len(api_key.key_hash) == 64


async def test_health_needs_no_key(anonymous_client: AsyncClient) -> None:
    assert (await anonymous_client.get("/health")).status_code == 200
