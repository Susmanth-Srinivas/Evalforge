"""Measure how much latency the guardrails add to a request.

Run with: uv run --env-file .env python -m scripts.benchmark

It needs Postgres running. It sends the safe prompts of the deepset dev split through the
gateway twice: with every guardrail turned off, and with the policy in config/policy.yaml.
The model is a mock that answers at once, so the numbers are the gateway's own time. Requests
go straight to the app inside this process, so network time is not included.
"""

import asyncio
import time
from pathlib import Path

import numpy as np
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.auth import generate_api_key, hash_api_key
from app.database import SessionLocal, engine
from app.guardrails.pipeline import Guardrails
from app.guardrails.policy import Policy, load_policy
from app.main import app
from app.model_config import ModelRoute
from app.models import ApiKey, RequestLog
from app.settings import get_settings
from evals.data import load_deepset

RESULT_PATH = Path("benchmarks/latency.md")
KEY_NAME = "benchmark"
WARM_UP_REQUESTS = 5


def without_guardrails(policy: Policy) -> Policy:
    policy = policy.model_copy(deep=True)
    policy.pii.redact_input = False
    policy.pii.redact_output = False
    for detector in (
        policy.injection.detectors.keyword,
        policy.injection.detectors.tfidf,
        policy.injection.detectors.classifier,
    ):
        detector.enabled = False
    return policy


async def create_benchmark_key() -> str:
    raw_key = generate_api_key()
    key = ApiKey(name=KEY_NAME, key_hash=hash_api_key(raw_key), requests_per_minute=1_000_000)
    async with SessionLocal.begin() as session:
        session.add(key)
    return raw_key


async def delete_benchmark_data() -> None:
    async with SessionLocal.begin() as session:
        key_ids = select(ApiKey.id).where(ApiKey.name == KEY_NAME)
        await session.execute(delete(RequestLog).where(RequestLog.api_key_id.in_(key_ids)))
        await session.execute(delete(ApiKey).where(ApiKey.name == KEY_NAME))


async def send(client: AsyncClient, prompt: str) -> tuple[float, int]:
    """Send one chat request and return its latency in milliseconds and its status code."""
    body = {"model": "mock-chat", "messages": [{"role": "user", "content": prompt}]}
    started = time.perf_counter()
    response = await client.post("/v1/chat/completions", json=body)
    return (time.perf_counter() - started) * 1000, response.status_code


async def measure(client: AsyncClient, policy: Policy, prompts: list[str]) -> dict[str, float]:
    app.state.guardrails = Guardrails.from_policy(policy)
    # The first requests are slower while libraries finish loading, so they are not counted.
    for prompt in prompts[:WARM_UP_REQUESTS]:
        await send(client, prompt)

    results = [await send(client, prompt) for prompt in prompts]
    latencies = [latency for latency, _ in results]
    return {
        "requests": len(results),
        "blocked": sum(status != 200 for _, status in results),
        "p50": float(np.percentile(latencies, 50)),
        "p95": float(np.percentile(latencies, 95)),
    }


def markdown_report(off: dict[str, float], on: dict[str, float]) -> str:
    def line(name: str, result: dict[str, float]) -> str:
        return (
            f"| {name} | {result['requests']} | {result['blocked']} "
            f"| {result['p50']:.1f} ms | {result['p95']:.1f} ms |\n"
        )

    return (
        "# Gateway latency\n\n"
        "Written by `python -m scripts.benchmark`. Do not edit by hand.\n\n"
        "| Guardrails | Requests | Blocked | p50 latency | p95 latency |\n|---|---|---|---|---|\n"
        + line("off", off)
        + line("on", on)
        + f"\nThe guardrails add {on['p50'] - off['p50']:.1f} ms at p50 "
        f"and {on['p95'] - off['p95']:.1f} ms at p95.\n\n"
        "The prompts are the safe prompts of the deepset dev split, sent one at a time to a mock\n"
        "model, on the machine that ran the script. Network time is not included.\n"
    )


async def main() -> None:
    policy = load_policy(get_settings().policy_path)
    mock_provider = {"model": "openai/mock", "mock_response": "Hello from the mock model."}
    route = ModelRoute.model_validate({"providers": [mock_provider]})
    app.state.model_routes = {"mock-chat": route}
    prompts = [example.text for example in load_deepset("dev") if not example.is_attack]

    await delete_benchmark_data()  # in case an earlier run was interrupted
    headers = {"Authorization": f"Bearer {await create_benchmark_key()}"}
    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport, base_url="http://gateway", headers=headers
    ) as client:
        off = await measure(client, without_guardrails(policy), prompts)
        on = await measure(client, policy, prompts)
    await delete_benchmark_data()
    await engine.dispose()

    report = markdown_report(off, on)
    RESULT_PATH.parent.mkdir(exist_ok=True)
    RESULT_PATH.write_text(report)
    print(report)


if __name__ == "__main__":
    asyncio.run(main())
