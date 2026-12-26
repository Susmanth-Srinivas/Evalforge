import logging
import time
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import litellm
from litellm import ModelResponse
from openai import APIError

from app.model_config import ModelRoute, ProviderConfig

logger = logging.getLogger(__name__)

# Providers support different settings. Dropping the ones a provider does not know
# lets the same request fall back from Azure to Ollama.
litellm.drop_params = True
# We log failures ourselves, so turn off the help text LiteLLM prints for each one.
litellm.suppress_debug_info = True


@dataclass
class ProviderResult:
    response: ModelResponse
    provider: ProviderConfig
    attempts: list[dict[str, Any]]


class RequestRejected(Exception):
    """The provider said the request itself is wrong."""

    def __init__(self, message: str, attempts: list[dict[str, Any]]) -> None:
        super().__init__(message)
        self.attempts = attempts


class AllProvidersFailed(Exception):
    def __init__(self, attempts: list[dict[str, Any]]) -> None:
        super().__init__("All providers failed")
        self.attempts = attempts


def is_client_error(error: Exception) -> bool:
    # LiteLLM makes "payment required" a subclass of BadRequestError, but an unpaid
    # bill is our problem, so it should fall back.
    if isinstance(error, litellm.exceptions.PaymentRequiredError):
        return False
    return isinstance(error, (litellm.BadRequestError, litellm.UnprocessableEntityError))


def elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


async def call_provider(provider: ProviderConfig, params: dict[str, Any]) -> ModelResponse:
    # Retries are off because falling back is faster than waiting on a failing provider.
    return await litellm.acompletion(
        model=provider.model,
        timeout=provider.timeout_seconds,
        num_retries=0,
        max_retries=0,
        mock_response=provider.mock_response,
        **params,
    )


async def complete_with_fallback(route: ModelRoute, params: dict[str, Any]) -> ProviderResult:
    """Try each provider in order and return the first success."""
    attempts: list[dict[str, Any]] = []
    for provider in route.providers:
        started = time.perf_counter()
        attempt: dict[str, Any] = {"model": provider.model, "error": None}
        attempts.append(attempt)
        try:
            response = await call_provider(provider, params)
        except APIError as error:  # the base class of LiteLLM's provider errors
            attempt["latency_ms"] = elapsed_ms(started)
            attempt["error"] = f"{type(error).__name__}: {error}"
            # A bad request would fail everywhere, and a content policy refusal should
            # not be retried on a more permissive model.
            if is_client_error(error):
                raise RequestRejected(str(error), attempts) from error
            logger.warning("Provider %s failed: %s", provider.model, type(error).__name__)
        else:
            attempt["latency_ms"] = elapsed_ms(started)
            return ProviderResult(response, provider, attempts)
    raise AllProvidersFailed(attempts)


def calculate_cost(response: ModelResponse, provider: ProviderConfig) -> Decimal | None:
    """Return the cost in US dollars, or None when LiteLLM has no price for the model."""
    if provider.mock_response is not None:
        return Decimal(0)  # no provider was called
    model = provider.pricing_model or provider.model
    try:
        prompt_cost, completion_cost = litellm.cost_per_token(
            model=model, usage_object=response.usage
        )
    except Exception:  # an unknown price must not fail a request that already succeeded
        logger.warning("No price found for %s", model)
        return None
    return Decimal(str(prompt_cost + completion_cost))
