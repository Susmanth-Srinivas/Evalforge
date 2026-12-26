from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field


class ProviderConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model: str
    pricing_model: str | None = None
    timeout_seconds: float = Field(default=60, gt=0)
    # When set, no provider is called and this text is the reply. For demos and benchmarks.
    mock_response: str | None = None


class ModelRoute(BaseModel):
    model_config = ConfigDict(extra="forbid")

    providers: list[ProviderConfig] = Field(min_length=1)


def load_model_routes(path: Path) -> dict[str, ModelRoute]:
    config = yaml.safe_load(path.read_text())
    return {name: ModelRoute.model_validate(route) for name, route in config["models"].items()}
