from pathlib import Path

import pytest
from pydantic import ValidationError

from app.model_config import load_model_routes


def test_repo_config_is_valid() -> None:
    routes = load_model_routes(Path("config/models.yaml"))

    assert routes["azure-chat"].providers[0].pricing_model == "azure/gpt-4.1-mini"


def test_route_without_providers_is_rejected(tmp_path: Path) -> None:
    config = tmp_path / "models.yaml"
    config.write_text("models:\n  empty:\n    providers: []\n")

    with pytest.raises(ValidationError):
        load_model_routes(config)
