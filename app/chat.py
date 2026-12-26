import asyncio
import time
import uuid
from collections import Counter
from dataclasses import asdict
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from starlette.datastructures import State

from app.auth import require_api_key
from app.errors import GatewayError
from app.guardrails.pipeline import Guardrails
from app.model_config import ModelRoute
from app.models import ApiKey
from app.providers import (
    AllProvidersFailed,
    ProviderResult,
    RequestRejected,
    calculate_cost,
    complete_with_fallback,
    elapsed_ms,
)
from app.request_log import finish_request, start_request
from app.schemas import ChatCompletionRequest
from app.tracing import langfuse

router = APIRouter()


def find_route(routes: dict[str, ModelRoute], model: str) -> ModelRoute:
    if model not in routes:
        raise GatewayError(404, f"Model '{model}' does not exist.", "invalid_request_error")
    return routes[model]


async def check_request(
    guardrails: Guardrails, body: ChatCompletionRequest, log_values: dict[str, Any]
) -> ChatCompletionRequest:
    """Redact the request and raise an error if it looks like an injection."""
    if guardrails.is_too_long(body):
        raise GatewayError(400, "The prompt is too long.", "invalid_request_error")

    with langfuse.start_as_current_observation(
        as_type="guardrail", name="input-guardrails"
    ) as span:
        started = time.perf_counter()
        # The checks are CPU work. A thread keeps the server responsive while they run.
        # Injection is checked on the original text, since redaction could hide part of an attack.
        injection = await asyncio.to_thread(guardrails.check_injection, body.messages)
        redacted, pii_found = await asyncio.to_thread(guardrails.redact_request, body)
        log_values["request_body"] = redacted.model_dump(exclude_none=True)
        log_values["guardrails"] = {
            "injection": asdict(injection),
            "pii_input": dict(pii_found),
            "input_ms": elapsed_ms(started),
        }
        span.update(output=log_values["guardrails"])
        if injection.blocked:
            span.update(level="WARNING", status_message="Blocked as a prompt injection")
            # The message does not say which detector fired, so attackers cannot tune against it.
            raise GatewayError(
                400,
                "The request was blocked because it looks like a prompt injection.",
                "invalid_request_error",
                code="content_filter",
            )
    return redacted


async def call_model(
    route: ModelRoute, safe_body: ChatCompletionRequest, log_values: dict[str, Any]
) -> ProviderResult:
    messages = log_values["request_body"]["messages"]
    with langfuse.start_as_current_observation(
        as_type="generation", name="model-call", input=messages
    ) as generation:
        result = await complete_with_fallback(route, safe_body.provider_params())
        usage = result.response.usage
        cost = calculate_cost(result.response, result.provider)
        log_values.update(
            provider_model=result.provider.model,
            attempts=result.attempts,
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            cost_usd=cost,
        )
        # The reply is left off this span because it has not been through PII redaction yet.
        generation.update(
            model=result.provider.model,
            usage_details={"input": usage.prompt_tokens, "output": usage.completion_tokens},
            cost_details=None if cost is None else {"total": float(cost)},
            metadata={"attempts": result.attempts},
        )
    return result


async def check_response(
    guardrails: Guardrails, response_body: dict[str, Any], log_values: dict[str, Any]
) -> None:
    with langfuse.start_as_current_observation(
        as_type="guardrail", name="output-guardrails"
    ) as span:
        started = time.perf_counter()
        pii_found: Counter[str] = await asyncio.to_thread(guardrails.redact_response, response_body)
        log_values["guardrails"]["pii_output"] = dict(pii_found)
        log_values["guardrails"]["output_ms"] = elapsed_ms(started)
        span.update(output={"pii_output": dict(pii_found)})


async def run_steps(
    state: State, body: ChatCompletionRequest, log_values: dict[str, Any]
) -> dict[str, Any]:
    """Guardrails, the model call, then guardrails again. Each step adds to log_values."""
    route = find_route(state.model_routes, body.model)
    safe_body = await check_request(state.guardrails, body, log_values)
    result = await call_model(route, safe_body, log_values)

    response_body = result.response.model_dump(mode="json", exclude_none=True)
    # Report the provider that really answered, which may be a fallback.
    response_body["model"] = result.provider.model
    await check_response(state.guardrails, response_body, log_values)
    log_values.update(status_code=200, error=None, response_body=response_body)
    return response_body


def trace_summary(
    log_id: uuid.UUID, api_key: ApiKey, model: str, log_values: dict[str, Any]
) -> dict[str, Any]:
    """What the trace shows for the whole request. Only redacted text is included."""
    status_code = log_values["status_code"]
    request_body = log_values.get("request_body")
    response_body = log_values.get("response_body")
    return {
        "input": request_body["messages"] if request_body else None,
        "output": response_body["choices"][0]["message"] if response_body else None,
        "metadata": {
            "request_id": str(log_id),
            "api_key": api_key.name,
            "requested_model": model,
            "status_code": status_code,
        },
        # Client mistakes and blocked attacks are warnings. Only our own failures are errors.
        "level": "DEFAULT" if status_code < 400 else "WARNING" if status_code < 500 else "ERROR",
        "status_message": log_values["error"],
    }


@router.post("/v1/chat/completions")
async def create_chat_completion(
    body: ChatCompletionRequest,
    request: Request,
    api_key: Annotated[ApiKey, Depends(require_api_key)],
) -> JSONResponse:
    started = time.perf_counter()
    log_id = await start_request(api_key, body.model)
    headers = {"X-Request-ID": str(log_id)}
    # Each step adds what it learned. If something unexpected fails, the 500 is what gets logged.
    log_values: dict[str, Any] = {"status_code": 500, "error": "Internal server error"}

    with langfuse.start_as_current_observation(as_type="span", name="chat-completion") as trace:
        try:
            response_body = await run_steps(request.app.state, body, log_values)
            return JSONResponse(response_body, headers=headers)
        except GatewayError as error:
            log_values.update(status_code=error.status_code, error=error.message)
            error.headers.update(headers)
            raise
        except RequestRejected as error:
            log_values.update(status_code=400, error=str(error), attempts=error.attempts)
            raise GatewayError(400, str(error), "invalid_request_error", headers) from error
        except AllProvidersFailed as error:
            log_values.update(status_code=502, error=str(error), attempts=error.attempts)
            # Provider details stay in the log because they can include internal URLs.
            message = "No provider could complete the request."
            raise GatewayError(502, message, "api_error", headers) from error
        finally:
            await finish_request(log_id, latency_ms=elapsed_ms(started), **log_values)
            trace.update(**trace_summary(log_id, api_key, body.model, log_values))
