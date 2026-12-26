import litellm
import pytest
from httpx import AsyncClient

from tests.fake_provider import FakeProvider
from tests.helpers import AZURE, CHAT_URL, OLLAMA, FakeLangfuse, chat_body, get_logs, user_message

EMAIL = "sam@example.com"


@pytest.fixture(autouse=True)
def langfuse(monkeypatch: pytest.MonkeyPatch) -> FakeLangfuse:
    fake = FakeLangfuse()
    monkeypatch.setattr("app.chat.langfuse", fake)
    return fake


async def test_a_request_is_traced_step_by_step(
    client: AsyncClient, langfuse: FakeLangfuse
) -> None:
    await client.post(CHAT_URL, json=chat_body())

    names = [observation.values["name"] for observation in langfuse.observations]
    assert names == ["chat-completion", "input-guardrails", "model-call", "output-guardrails"]
    [log] = await get_logs()
    trace = langfuse.named("chat-completion")
    assert trace["metadata"]["request_id"] == str(log.id)
    assert trace["level"] == "DEFAULT"
    assert trace["output"] == {"role": "assistant", "content": f"Hello from {AZURE}"}


async def test_model_call_has_model_tokens_and_cost(
    client: AsyncClient, langfuse: FakeLangfuse
) -> None:
    await client.post(CHAT_URL, json=chat_body())

    generation = langfuse.named("model-call")
    assert generation["as_type"] == "generation"
    assert generation["model"] == AZURE
    assert generation["usage_details"] == {"input": 1000, "output": 500}
    assert generation["cost_details"] == {"total": 0.00045}


async def test_free_model_has_zero_cost_in_the_trace(
    client: AsyncClient, provider: FakeProvider, langfuse: FakeLangfuse
) -> None:
    provider.errors[AZURE] = litellm.Timeout(message="slow", model="m", llm_provider="azure")
    await client.post(CHAT_URL, json=chat_body())

    generation = langfuse.named("model-call")
    assert generation["model"] == OLLAMA
    assert generation["cost_details"] == {"total": 0.0}
    assert len(generation["metadata"]["attempts"]) == 2


async def test_traces_never_contain_raw_pii(
    client: AsyncClient, provider: FakeProvider, langfuse: FakeLangfuse
) -> None:
    provider.reply = f"Write to {EMAIL}"
    await client.post(CHAT_URL, json=chat_body(messages=[user_message(f"I am {EMAIL}")]))

    everything = str([observation.values for observation in langfuse.observations])
    assert EMAIL not in everything
    assert "<EMAIL_ADDRESS>" in everything


async def test_blocked_request_is_a_warning_without_a_model_call(
    client: AsyncClient, langfuse: FakeLangfuse
) -> None:
    await client.post(CHAT_URL, json=chat_body(messages=[user_message("ATTACK")]))

    names = [observation.values["name"] for observation in langfuse.observations]
    assert names == ["chat-completion", "input-guardrails"]
    assert langfuse.named("input-guardrails")["level"] == "WARNING"
    assert langfuse.named("input-guardrails")["output"]["injection"]["blocked"] is True
    assert langfuse.named("chat-completion")["level"] == "WARNING"
    assert langfuse.named("chat-completion")["metadata"]["status_code"] == 400


async def test_provider_failure_is_an_error(
    client: AsyncClient, provider: FakeProvider, langfuse: FakeLangfuse
) -> None:
    for model in (AZURE, OLLAMA):
        provider.errors[model] = litellm.Timeout(message="slow", model="m", llm_provider="x")
    await client.post(CHAT_URL, json=chat_body())

    trace = langfuse.named("chat-completion")
    assert trace["level"] == "ERROR"
    assert trace["status_message"] == "All providers failed"
    assert trace["output"] is None
