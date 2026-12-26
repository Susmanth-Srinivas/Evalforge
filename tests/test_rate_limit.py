import asyncio
from datetime import timedelta

from httpx import AsyncClient
from sqlalchemy import update

from app.database import SessionLocal
from app.models import RequestLog
from tests.conftest import add_api_key
from tests.helpers import CHAT_URL, chat_body, get_logs


async def auth_headers(requests_per_minute: int) -> dict[str, str]:
    return {"Authorization": f"Bearer {await add_api_key(requests_per_minute)}"}


async def age_logs(seconds: int) -> None:
    async with SessionLocal.begin() as session:
        older = RequestLog.created_at - timedelta(seconds=seconds)
        await session.execute(update(RequestLog).values(created_at=older))


async def test_request_over_the_limit_gets_429(anonymous_client: AsyncClient) -> None:
    headers = await auth_headers(requests_per_minute=2)
    responses = [
        await anonymous_client.post(CHAT_URL, json=chat_body(), headers=headers) for _ in range(3)
    ]

    assert [response.status_code for response in responses] == [200, 200, 429]
    assert 1 <= int(responses[2].headers["Retry-After"]) <= 60
    assert responses[2].json()["error"]["type"] == "rate_limit_error"
    assert [log.status_code for log in await get_logs()] == [200, 200, 429]


async def test_limit_resets_and_rejections_do_not_count(anonymous_client: AsyncClient) -> None:
    headers = await auth_headers(requests_per_minute=1)
    await anonymous_client.post(CHAT_URL, json=chat_body(), headers=headers)
    await age_logs(seconds=61)
    first = await anonymous_client.post(CHAT_URL, json=chat_body(), headers=headers)
    await age_logs(seconds=40)
    rejected = await anonymous_client.post(CHAT_URL, json=chat_body(), headers=headers)
    await age_logs(seconds=21)
    after_wait = await anonymous_client.post(CHAT_URL, json=chat_body(), headers=headers)

    assert first.status_code == 200
    assert rejected.status_code == 429
    assert int(rejected.headers["Retry-After"]) <= 20
    assert after_wait.status_code == 200


async def test_keys_have_separate_limits(anonymous_client: AsyncClient) -> None:
    for headers in [await auth_headers(1), await auth_headers(1)]:
        response = await anonymous_client.post(CHAT_URL, json=chat_body(), headers=headers)
        assert response.status_code == 200


async def test_parallel_requests_cannot_exceed_the_limit(anonymous_client: AsyncClient) -> None:
    headers = await auth_headers(requests_per_minute=3)
    responses = await asyncio.gather(
        *(anonymous_client.post(CHAT_URL, json=chat_body(), headers=headers) for _ in range(10))
    )

    codes = sorted(response.status_code for response in responses)
    assert codes == [200] * 3 + [429] * 7
