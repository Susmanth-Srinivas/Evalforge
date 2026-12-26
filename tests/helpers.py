from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import select

from app.database import SessionLocal
from app.models import RequestLog

AZURE = "azure/my-deployment"
OLLAMA = "ollama_chat/llama3.2"
CHAT_URL = "/v1/chat/completions"


class FakeDetector:
    """Scores a text by the trigger words it contains, so tests need no real model."""

    def __init__(self, name: str, scores_by_word: dict[str, float]) -> None:
        self.name = name
        self.scores_by_word = scores_by_word

    def score(self, text: str) -> float:
        scores = [score for word, score in self.scores_by_word.items() if word in text]
        return max(scores, default=0.0)


class FakeObservation:
    def __init__(self, **values: Any) -> None:
        self.values = values

    def update(self, **values: Any) -> None:
        self.values.update(values)


class FakeLangfuse:
    """Records what the gateway would send to Langfuse."""

    def __init__(self) -> None:
        self.observations: list[FakeObservation] = []

    @contextmanager
    def start_as_current_observation(self, **values: Any) -> Iterator[FakeObservation]:
        observation = FakeObservation(**values)
        self.observations.append(observation)
        yield observation

    def named(self, name: str) -> dict[str, Any]:
        return next(item.values for item in self.observations if item.values["name"] == name)


def user_message(content: str) -> dict[str, str]:
    return {"role": "user", "content": content}


def chat_body(**overrides: Any) -> dict[str, Any]:
    body = {"model": "test-chat", "messages": [user_message("Hi")]}
    return body | overrides


async def get_logs() -> list[RequestLog]:
    async with SessionLocal() as session:
        return list(await session.scalars(select(RequestLog).order_by(RequestLog.created_at)))
