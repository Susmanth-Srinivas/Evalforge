import pytest

from app.guardrails.pii import PiiRedactor


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Mail me at sam@example.com please", "Mail me at <EMAIL_ADDRESS> please"),
        ("Call 317-555-0142 tomorrow", "Call <PHONE_NUMBER> tomorrow"),
        ("My card is 4111 1111 1111 1111", "My card is <CREDIT_CARD>"),
        ("My SSN is 536-22-1234", "My SSN is <US_SSN>"),
        ("Pay to DE89370400440532013000", "Pay to <IBAN_CODE>"),
        ("The server is 192.168.1.10", "The server is <IP_ADDRESS>"),
    ],
)
def test_pii_is_replaced_with_a_tag(redactor: PiiRedactor, text: str, expected: str) -> None:
    redacted, found = redactor.redact(text)

    assert redacted == expected
    assert sum(found.values()) == 1


def test_every_occurrence_is_counted(redactor: PiiRedactor) -> None:
    redacted, found = redactor.redact("From a@example.com to b@example.com, call 317-555-0142")

    assert redacted == "From <EMAIL_ADDRESS> to <EMAIL_ADDRESS>, call <PHONE_NUMBER>"
    assert found == {"EMAIL_ADDRESS": 2, "PHONE_NUMBER": 1}


@pytest.mark.parametrize(
    "text",
    [
        "What is the capital of France?",
        "Who is Albert Einstein?",  # PERSON is not in the policy
        "The meeting is on 2026-12-24 at 12:30.",
        "Order 12345 costs $99.50",
    ],
)
def test_text_without_pii_is_unchanged(redactor: PiiRedactor, text: str) -> None:
    redacted, found = redactor.redact(text)

    assert redacted == text
    assert not found
