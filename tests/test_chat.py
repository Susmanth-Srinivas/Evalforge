from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient

from app.main import app
from app.model_config import ModelRoute
from tests.fake_provider import FakeProvider
from tests.helpers import AZURE, CHAT_URL, chat_body, get_logs


async def test_success_returns_openai_format(client: AsyncClient) -> None:
    response = await client.post(CHAT_URL, json=chat_body())

    assert response.status_code == 200
    body = response.json()
    assert body["object"] == "chat.completion"
    assert body["model"] == AZURE
    assert body["choices"][0]["message"] == {"role": "assistant", "content": f"Hello from {AZURE}"}
    assert body["usage"]["total_tokens"] == 1500


async def test_success_is_logged(client: AsyncClient) -> None:
    response = await client.post(CHAT_URL, json=chat_body(temperature=0.2))

    [log] = await get_logs()
    assert str(log.id) == response.headers["X-Request-ID"]
    assert log.status_code == 200
    assert log.requested_model == "test-chat"
    assert log.provider_model == AZURE
    assert log.request_body == chat_body(temperature=0.2)
    assert log.response_body == response.json()
    assert log.prompt_tokens == 1000
    assert log.completion_tokens == 500
    assert log.latency_ms >= 0
    # gpt-4o-mini costs $0.15 per million input tokens and $0.60 per million output tokens.
    assert log.cost_usd == Decimal("0.00045")


async def test_settings_are_passed_to_the_provider(
    client: AsyncClient, provider: FakeProvider
) -> None:
    await client.post(CHAT_URL, json=chat_body(temperature=0.2, max_tokens=5, stream=False))

    [call] = provider.calls
    assert call["temperature"] == 0.2
    assert call["max_tokens"] == 5
    assert call["messages"] == [{"role": "user", "content": "Hi"}]
    assert "stream" not in call


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"stream": True}, "streaming is not supported"),
        ({"messages": []}, "messages"),
        ({"api_base": "http://attacker.example"}, "api_base"),
        ({"temperature": 9}, "temperature"),
        ({"messages": [{"role": "user", "content": "a\x00b"}]}, "null characters"),
    ],
)
async def test_invalid_requests_are_rejected(
    client: AsyncClient, provider: FakeProvider, overrides: dict[str, Any], message: str
) -> None:
    response = await client.post(CHAT_URL, json=chat_body(**overrides))

    assert response.status_code == 400
    assert message in response.json()["error"]["message"]
    assert provider.calls == []


async def test_unknown_model_is_logged_as_404(client: AsyncClient) -> None:
    response = await client.post(CHAT_URL, json=chat_body(model="nope"))

    assert response.status_code == 404
    [log] = await get_logs()
    assert log.status_code == 404
    assert log.request_body is None
    assert response.headers["X-Request-ID"] == str(log.id)


async def test_unexpected_error_is_logged_without_leaking(
    client: AsyncClient, provider: FakeProvider
) -> None:
    provider.errors[AZURE] = RuntimeError("secret detail")
    response = await client.post(CHAT_URL, json=chat_body())

    assert response.status_code == 500
    assert "secret detail" not in response.text
    [log] = await get_logs()
    assert log.status_code == 500
    assert log.latency_ms is not None


async def test_mock_response_is_passed_to_litellm(
    client: AsyncClient, provider: FakeProvider
) -> None:
    mock_provider = {"model": "openai/mock", "mock_response": "Hello from the mock model."}
    route = ModelRoute.model_validate({"providers": [mock_provider]})
    app.state.model_routes = {"mock-chat": route}
    await client.post(CHAT_URL, json=chat_body(model="mock-chat"))

    assert provider.calls[0]["mock_response"] == "Hello from the mock model."
