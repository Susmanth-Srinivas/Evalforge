from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator


def reject_null_character(value: str) -> str:
    # Postgres cannot store this character, so the request could not be logged.
    if "\x00" in value:
        raise ValueError("null characters are not allowed")
    return value


SafeText = Annotated[str, AfterValidator(reject_null_character)]


class StrictModel(BaseModel):
    # Unknown fields are rejected, not forwarded. LiteLLM accepts arguments such as
    # api_base, so passing extras through would let a client redirect our calls.
    model_config = ConfigDict(extra="forbid")


class TextPart(StrictModel):
    type: Literal["text"]
    text: SafeText


class ChatMessage(StrictModel):
    role: Literal["system", "developer", "user", "assistant"]
    content: SafeText | list[TextPart]
    # OpenAI's own rule for names. It also keeps email addresses out of this field.
    name: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]{1,64}$")

    def text(self) -> str:
        if isinstance(self.content, str):
            return self.content
        return "\n".join(part.text for part in self.content)


class ChatCompletionRequest(StrictModel):
    model: SafeText
    messages: list[ChatMessage] = Field(min_length=1)
    temperature: float | None = Field(default=None, ge=0, le=2)
    top_p: float | None = Field(default=None, ge=0, le=1)
    max_tokens: int | None = Field(default=None, gt=0)
    max_completion_tokens: int | None = Field(default=None, gt=0)
    stop: SafeText | list[SafeText] | None = None
    seed: int | None = None
    presence_penalty: float | None = Field(default=None, ge=-2, le=2)
    frequency_penalty: float | None = Field(default=None, ge=-2, le=2)
    user: SafeText | None = None
    stream: bool | None = None

    @field_validator("stream")
    @classmethod
    def reject_streaming(cls, value: bool | None) -> bool | None:
        if value:
            raise ValueError("streaming is not supported yet, send stream=false")
        return value

    def provider_params(self) -> dict:
        """The arguments to pass to LiteLLM, without the ones we handle ourselves."""
        return self.model_dump(exclude={"model", "stream"}, exclude_none=True)
