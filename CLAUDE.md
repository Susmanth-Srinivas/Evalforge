# EvalForge

A portfolio project for AI engineer roles: an LLM gateway with an OpenAI compatible chat
endpoint, guardrails, and a CI evaluation gate. Act as Susmanth's pair programmer.

## Rules

1. Simple readable code, the way a mid level developer writes by hand. Small functions, clear
   names, type hints, no clever abstractions.
2. Every number in the README must come from a script that can be rerun. Never make up a metric.
3. Pytest tests for each phase. Lint with ruff.
4. Check current docs for library versions before pinning them.
5. Explain each design choice in a line or two so it can be defended in an interview.
6. Work one phase at a time and stop for review after each.

## Phases

1. Gateway: chat endpoint, API keys, rate limit, fallback, request log. Built.
2. Guardrails: PII redaction, three injection detectors behind one interface, YAML policy.
   Built.
3. Evaluation: score detectors on public datasets, fail the pull request below thresholds.
   Built.
4. Tracing and deploy: Langfuse, latency benchmark, Terraform for Azure Container Apps.
   Built, in review. The Terraform has been applied in `centralus`, and the `azure-chat` route
   has answered with Azure OpenAI (`gpt-4.1-mini`).

## Decisions

- No streaming. Phase 2 has to see the whole reply to redact PII.
- Hashed API keys live in Postgres. The rate limit is counted from `request_logs`.
- Async SQLAlchemy with Alembic migrations.
- Injection is blocked when one detector reaches its threshold. That and the thresholds in
  `config/policy.yaml` were chosen on the dev split with `evals/tune.py`, within a budget of
  blocking at most 5% of safe prompts.
- Never tune anything on the test split. Score it only to refresh the README results.
- A sharper TF-IDF model (`C=10`, threshold 0.8) was tried and dropped: better on dev, but it
  blocked 7 of 50 safe JailbreakBench test prompts. Do not retry it without more training data.
- The CI gate checks the dev split against `evals/thresholds.yaml`. Loosen a limit only in the
  same pull request as the change that needs it, with the reason.
- The classifier runs on ONNX Runtime, so PyTorch is not installed.
- `scripts/train_tfidf.py` trains on 80% of the deepset train split (seed 42). The other 20% is
  the dev split. The published test split is the held out test split.
- Langfuse spans are written by hand in `app/chat.py` and only ever get redacted text. Tracing
  is off unless both Langfuse keys are set.
- The Docker image contains the classifier. The Azure deploy pulls the image from GHCR.
- Dependencies are pinned to releases at least a week old (`exclude-newer` in pyproject.toml).

## Commands

    uv sync
    docker compose up -d postgres
    uv run --env-file .env alembic upgrade head
    uv run --env-file .env uvicorn app.main:app --reload
    uv run pytest
    uv run python -m scripts.train_tfidf
    uv run python -m evals.score dev
    uv run python -m evals.report dev
    uv run python -m evals.gate
    uv run --env-file .env python -m scripts.benchmark
    terraform -chdir=infra validate
    uv run ruff check . && uv run ruff format --check .
