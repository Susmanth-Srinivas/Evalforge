from typing import Any

from litellm import ModelResponse


class FakeProvider:
    """Stands in for litellm.acompletion so that tests make no network calls."""

    def __init__(self) -> None:
        self.errors: dict[str, Exception] = {}
        self.calls: list[dict[str, Any]] = []
        self.reply: str | None = None

    @property
    def called_models(self) -> list[str]:
        return [call["model"] for call in self.calls]

    async def acompletion(self, **kwargs: Any) -> ModelResponse:
        self.calls.append(kwargs)
        model = kwargs["model"]
        if model in self.errors:
            raise self.errors[model]
        return ModelResponse(
            model=model,
            choices=[
                {"message": {"role": "assistant", "content": self.reply or f"Hello from {model}"}}
            ],
            usage={"prompt_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500},
        )
