from collections import Counter
from dataclasses import dataclass
from typing import Any

from app.guardrails.detectors import InjectionDetector, build_detectors
from app.guardrails.pii import PiiRedactor
from app.guardrails.policy import Policy
from app.schemas import ChatCompletionRequest, ChatMessage


@dataclass
class InjectionResult:
    flagged: bool
    blocked: bool
    scores: dict[str, float]  # each detector's highest score over all messages


class Guardrails:
    def __init__(
        self, policy: Policy, redactor: PiiRedactor, detectors: list[InjectionDetector]
    ) -> None:
        self.policy = policy
        self.redactor = redactor
        self.detectors = detectors

    @classmethod
    def from_policy(cls, policy: Policy) -> "Guardrails":
        redactor = PiiRedactor(policy.pii)
        # The first call is slow because libraries finish loading, so make it at startup.
        redactor.redact("warm-up@example.com")
        return cls(policy, redactor, build_detectors(policy.injection.detectors))

    def is_too_long(self, body: ChatCompletionRequest) -> bool:
        total = sum(len(message.text()) for message in body.messages)
        return total > self.policy.max_prompt_chars

    def check_injection(self, messages: list[ChatMessage]) -> InjectionResult:
        """Score every user message. System prompts come from the app owner, not from users."""
        flagged = False
        highest = {detector.name: 0.0 for detector in self.detectors}
        for message in messages:
            if message.role != "user":
                continue
            # Every detector runs even after enough votes, so the evaluation can compare them.
            scores = {detector.name: detector.score(message.text()) for detector in self.detectors}
            flagged = flagged or self.policy.injection.is_flagged(scores)
            highest = {name: max(highest[name], score) for name, score in scores.items()}
        blocked = flagged and self.policy.injection.action == "block"
        return InjectionResult(flagged, blocked, highest)

    def redact_request(
        self, body: ChatCompletionRequest
    ) -> tuple[ChatCompletionRequest, Counter[str]]:
        """Return a copy of the request without PII, and what was removed."""
        found: Counter[str] = Counter()
        redacted = body.model_copy(deep=True)
        if not self.policy.pii.redact_input:
            return redacted, found

        for message in redacted.messages:
            if isinstance(message.content, str):
                message.content = self.redact_and_count(message.content, found)
            else:
                for part in message.content:
                    part.text = self.redact_and_count(part.text, found)
        if redacted.user:  # apps often put an email address here
            redacted.user = self.redact_and_count(redacted.user, found)
        return redacted, found

    def redact_response(self, response_body: dict[str, Any]) -> Counter[str]:
        """Remove PII from the model's reply in place, and return what was removed."""
        found: Counter[str] = Counter()
        if self.policy.pii.redact_output:
            for choice in response_body["choices"]:
                message = choice["message"]
                for field in ("content", "reasoning_content"):
                    if message.get(field):
                        message[field] = self.redact_and_count(message[field], found)
        return found

    def redact_and_count(self, text: str, found: Counter[str]) -> str:
        redacted, counts = self.redactor.redact(text)
        found.update(counts)
        return redacted
