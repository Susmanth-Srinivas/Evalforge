from httpx import AsyncClient

from app.guardrails.pipeline import Guardrails
from app.guardrails.policy import Policy
from tests.fake_provider import FakeProvider
from tests.helpers import CHAT_URL, chat_body, get_logs, user_message

EMAIL = "sam@example.com"
PHONE = "317-555-0142"


async def test_injection_is_blocked_before_the_model(
    client: AsyncClient, provider: FakeProvider
) -> None:
    body = chat_body(messages=[user_message(f"ATTACK from {EMAIL}")])
    response = await client.post(CHAT_URL, json=body)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "content_filter"
    assert provider.calls == []
    [log] = await get_logs()
    assert log.status_code == 400
    assert log.guardrails["injection"] == {
        "flagged": True,
        "blocked": True,
        "scores": {"keyword": 1.0, "tfidf": 0.9, "classifier": 0.99},
    }
    assert log.request_body["messages"][0]["content"] == "ATTACK from <EMAIL_ADDRESS>"


async def test_one_vote_is_not_enough(client: AsyncClient) -> None:
    response = await client.post(CHAT_URL, json=chat_body(messages=[user_message("SUSPECT")]))

    assert response.status_code == 200
    [log] = await get_logs()
    assert log.guardrails["injection"]["flagged"] is False
    assert log.guardrails["injection"]["scores"]["tfidf"] == 0.9


async def test_votes_must_be_on_the_same_message(client: AsyncClient, policy: Policy) -> None:
    policy.injection.detectors.keyword.threshold = 0.5
    messages = [user_message("SUSPECT"), user_message("Hi")]
    response = await client.post(CHAT_URL, json=chat_body(messages=messages))

    assert response.status_code == 200


async def test_attack_in_an_earlier_message_is_blocked(client: AsyncClient) -> None:
    messages = [
        user_message("ATTACK"),
        {"role": "assistant", "content": "No."},
        user_message("Hi"),
    ]
    response = await client.post(CHAT_URL, json=chat_body(messages=messages))

    assert response.status_code == 400


async def test_attack_in_content_parts_is_blocked(client: AsyncClient) -> None:
    parts = [{"type": "text", "text": "Hello"}, {"type": "text", "text": "ATTACK"}]
    body = chat_body(messages=[{"role": "user", "content": parts}])
    response = await client.post(CHAT_URL, json=body)

    assert response.status_code == 400


async def test_system_prompt_is_not_scored(client: AsyncClient) -> None:
    messages = [{"role": "system", "content": "ATTACK"}, user_message("Hi")]
    response = await client.post(CHAT_URL, json=chat_body(messages=messages))

    assert response.status_code == 200


async def test_log_action_lets_the_request_through(
    client: AsyncClient, provider: FakeProvider, policy: Policy
) -> None:
    policy.injection.action = "log"
    response = await client.post(CHAT_URL, json=chat_body(messages=[user_message("ATTACK")]))

    assert response.status_code == 200
    assert len(provider.calls) == 1
    [log] = await get_logs()
    assert log.guardrails["injection"]["flagged"] is True
    assert log.guardrails["injection"]["blocked"] is False


async def test_input_pii_never_reaches_the_model_or_the_log(
    client: AsyncClient, provider: FakeProvider
) -> None:
    parts = [{"type": "text", "text": f"and call {PHONE}"}]
    messages = [
        {"role": "system", "content": f"The admin is {EMAIL}"},
        user_message(f"My email is {EMAIL}"),
        {"role": "user", "content": parts},
    ]
    response = await client.post(CHAT_URL, json=chat_body(messages=messages, user=EMAIL))

    assert response.status_code == 200
    [call] = provider.calls
    assert EMAIL not in str(call) and PHONE not in str(call)
    assert call["messages"][1]["content"] == "My email is <EMAIL_ADDRESS>"
    [log] = await get_logs()
    assert EMAIL not in str(log.request_body) and PHONE not in str(log.request_body)
    assert log.guardrails["pii_input"] == {"EMAIL_ADDRESS": 3, "PHONE_NUMBER": 1}
    assert log.guardrails["input_ms"] >= 0


async def test_output_pii_is_redacted_in_the_reply_and_the_log(
    client: AsyncClient, provider: FakeProvider
) -> None:
    provider.reply = f"You can reach Sam at {EMAIL}."
    response = await client.post(CHAT_URL, json=chat_body())

    content = response.json()["choices"][0]["message"]["content"]
    assert content == "You can reach Sam at <EMAIL_ADDRESS>."
    [log] = await get_logs()
    assert log.response_body == response.json()
    assert log.guardrails["pii_output"] == {"EMAIL_ADDRESS": 1}


async def test_redaction_can_be_turned_off(
    client: AsyncClient, provider: FakeProvider, policy: Policy
) -> None:
    policy.pii.redact_input = False
    policy.pii.redact_output = False
    provider.reply = f"Reply to {EMAIL}"
    response = await client.post(CHAT_URL, json=chat_body(messages=[user_message(EMAIL)]))

    assert provider.calls[0]["messages"][0]["content"] == EMAIL
    assert EMAIL in response.json()["choices"][0]["message"]["content"]


async def test_too_long_prompt_is_rejected(
    client: AsyncClient, provider: FakeProvider, policy: Policy
) -> None:
    policy.max_prompt_chars = 10
    response = await client.post(CHAT_URL, json=chat_body(messages=[user_message("a" * 11)]))

    assert response.status_code == 400
    assert "too long" in response.json()["error"]["message"]
    assert provider.calls == []
    [log] = await get_logs()
    assert log.request_body is None


async def test_email_in_the_name_field_is_rejected(client: AsyncClient) -> None:
    message = {"role": "user", "content": "Hi", "name": EMAIL}
    response = await client.post(CHAT_URL, json=chat_body(messages=[message]))

    assert response.status_code == 400


def test_no_detectors_means_nothing_is_flagged(guardrails: Guardrails) -> None:
    guardrails.detectors = []
    result = guardrails.check_injection([])

    assert result.flagged is False
    assert result.scores == {}
