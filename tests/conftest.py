import os

# The tests empty the tables, so they always use their own database. This has to be set
# before the app is imported, because app.database connects using DATABASE_URL.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://evalforge:evalforge@localhost:5432/evalforge_test",
)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

from collections.abc import AsyncIterator  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import delete  # noqa: E402

from app.auth import generate_api_key, hash_api_key  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.guardrails.pii import PiiRedactor  # noqa: E402
from app.guardrails.pipeline import Guardrails  # noqa: E402
from app.guardrails.policy import Policy, load_policy  # noqa: E402
from app.main import app  # noqa: E402
from app.model_config import ModelRoute  # noqa: E402
from app.models import ApiKey, RequestLog  # noqa: E402
from tests.fake_provider import FakeProvider  # noqa: E402
from tests.helpers import FakeDetector  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture(autouse=True)
async def empty_tables(migrated_database: None) -> None:
    async with SessionLocal.begin() as session:
        await session.execute(delete(RequestLog))
        await session.execute(delete(ApiKey))


@pytest.fixture(autouse=True)
def model_routes() -> None:
    providers = [
        {"model": "azure/my-deployment", "pricing_model": "azure/gpt-4o-mini"},
        {"model": "ollama_chat/llama3.2"},
    ]
    route = ModelRoute.model_validate({"providers": providers})
    app.state.model_routes = {"test-chat": route}


@pytest.fixture(autouse=True)
def provider(monkeypatch: pytest.MonkeyPatch) -> FakeProvider:
    fake = FakeProvider()
    monkeypatch.setattr("litellm.acompletion", fake.acompletion)
    return fake


@pytest.fixture
def policy() -> Policy:
    """The repo's policy file with fixed injection settings, so tuning it cannot break tests."""
    policy = load_policy(Path("config/policy.yaml"))
    policy.injection.votes_needed = 2
    policy.injection.detectors.tfidf.threshold = 0.5
    policy.injection.detectors.classifier.threshold = 0.5
    return policy


@pytest.fixture(scope="session")
def redactor() -> PiiRedactor:
    # Loading spaCy takes about a second, so all tests share one redactor.
    return PiiRedactor(load_policy(Path("config/policy.yaml")).pii)


@pytest.fixture(autouse=True)
def guardrails(policy: Policy, redactor: PiiRedactor) -> Guardrails:
    """Real PII redaction, with fake detectors that fire on the words ATTACK and SUSPECT."""
    detectors = [
        FakeDetector("keyword", {"ATTACK": 1.0}),
        FakeDetector("tfidf", {"ATTACK": 0.9, "SUSPECT": 0.9}),
        FakeDetector("classifier", {"ATTACK": 0.99}),
    ]
    app.state.guardrails = Guardrails(policy, redactor, detectors)
    return app.state.guardrails


async def add_api_key(requests_per_minute: int = 100, is_active: bool = True) -> str:
    raw_key = generate_api_key()
    async with SessionLocal.begin() as session:
        session.add(
            ApiKey(
                name="test",
                key_hash=hash_api_key(raw_key),
                requests_per_minute=requests_per_minute,
                is_active=is_active,
            )
        )
    return raw_key


@pytest.fixture
async def anonymous_client() -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.fixture
async def client(anonymous_client: AsyncClient) -> AsyncClient:
    anonymous_client.headers["Authorization"] = f"Bearer {await add_api_key()}"
    return anonymous_client
