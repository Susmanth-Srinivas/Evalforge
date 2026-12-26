FROM python:3.13-slim

RUN pip install --no-cache-dir uv==0.11.32

WORKDIR /srv
ENV UV_COMPILE_BYTECODE=1 PATH="/srv/.venv/bin:$PATH"

# Dependencies are copied first so that a code change does not reinstall them.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

RUN useradd --create-home gateway
USER gateway

# The 740 MB classifier is put in the image, so a new replica starts without downloading it.
# Only the files the download needs are copied first. Docker then reuses this layer until the
# policy or the guardrail code changes.
#
# Every copy from here on gives the files to the gateway user. Without that, files that only
# their owner may read on the build machine cannot be read inside the container.
COPY --chown=gateway:gateway config/policy.yaml config/policy.yaml
COPY --chown=gateway:gateway app/__init__.py app/__init__.py
COPY --chown=gateway:gateway app/guardrails app/guardrails
COPY --chown=gateway:gateway scripts/__init__.py scripts/download_classifier.py scripts/
RUN python -m scripts.download_classifier
ENV HF_HUB_OFFLINE=1

COPY --chown=gateway:gateway . .

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
