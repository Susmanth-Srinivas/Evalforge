import litellm
import pytest
from httpx import AsyncClient

from app.model_config import ProviderConfig
from app.providers import calculate_cost
from tests.fake_provider import FakeProvider
from tests.helpers import AZURE, CHAT_URL, OLLAMA, chat_body, get_logs


def provider_error(error_class: type[Exception]) -> Exception:
    return error_class(message="internal-host failed", model="m", llm_provider="azure")


@pytest.mark.parametrize(
    "error_class",
    [
        litellm.Timeout,
        litellm.RateLimitError,
        litellm.InternalServerError,
        litellm.AuthenticationError,
        litellm.exceptions.PaymentRequiredError,
    ],
)
async def test_provider_failure_falls_back(
    client: AsyncClient, provider: FakeProvider, error_class: type[Exception]
) -> None:
    provider.errors[AZURE] = provider_error(error_class)
    response = await client.post(CHAT_URL, json=chat_body())

    assert response.status_code == 200
    assert response.json()["model"] == OLLAMA
    [log] = await get_logs()
    assert log.provider_model == OLLAMA
    assert log.cost_usd == 0
    assert [attempt["model"] for attempt in log.attempts] == [AZURE, OLLAMA]
    assert error_class.__name__ in log.attempts[0]["error"]
    assert log.attempts[1]["error"] is None


@pytest.mark.parametrize(
    "error_class", [litellm.BadRequestError, litellm.ContentPolicyViolationError]
)
async def test_rejected_request_does_not_fall_back(
    client: AsyncClient, provider: FakeProvider, error_class: type[Exception]
) -> None:
    provider.errors[AZURE] = provider_error(error_class)
    response = await client.post(CHAT_URL, json=chat_body())

    assert response.status_code == 400
    assert provider.called_models == [AZURE]
    [log] = await get_logs()
    assert log.status_code == 400
    assert len(log.attempts) == 1


async def test_all_providers_failing_returns_502(
    client: AsyncClient, provider: FakeProvider
) -> None:
    provider.errors[AZURE] = provider_error(litellm.Timeout)
    provider.errors[OLLAMA] = provider_error(litellm.APIConnectionError)
    response = await client.post(CHAT_URL, json=chat_body())

    assert response.status_code == 502
    assert "internal-host" not in response.text
    [log] = await get_logs()
    assert log.status_code == 502
    assert len(log.attempts) == 2


async def test_unknown_price_is_none_not_zero(provider: FakeProvider) -> None:
    response = await provider.acompletion(model="azure/unpriced")

    assert calculate_cost(response, ProviderConfig(model="azure/unpriced")) is None
