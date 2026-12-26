from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from app import chat
from app.database import engine
from app.errors import (
    GatewayError,
    handle_gateway_error,
    handle_unexpected_error,
    handle_validation_error,
)
from app.guardrails.pipeline import Guardrails
from app.guardrails.policy import load_policy
from app.model_config import load_model_routes
from app.settings import get_settings
from app.tracing import langfuse


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Loading the detectors takes seconds, so it happens once, before the first request.
    app.state.guardrails = Guardrails.from_policy(load_policy(get_settings().policy_path))
    yield
    langfuse.flush()  # send any traces that are still waiting
    await engine.dispose()


app = FastAPI(title="EvalForge", lifespan=lifespan)
# Loaded once at startup, so a broken config file stops the deploy, not a request.
app.state.model_routes = load_model_routes(get_settings().models_config_path)

app.add_exception_handler(GatewayError, handle_gateway_error)
app.add_exception_handler(RequestValidationError, handle_validation_error)
app.add_exception_handler(Exception, handle_unexpected_error)
app.include_router(chat.router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
