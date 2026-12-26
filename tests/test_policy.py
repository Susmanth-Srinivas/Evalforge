from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from app.guardrails.policy import Policy, load_policy

POLICY_PATH = Path("config/policy.yaml")


def policy_dict() -> dict[str, Any]:
    return yaml.safe_load(POLICY_PATH.read_text())


def test_repo_policy_is_valid() -> None:
    policy = load_policy(POLICY_PATH)

    assert policy.injection.action in ("block", "log")
    assert policy.injection.detectors.thresholds().keys() == {"keyword", "tfidf", "classifier"}


def test_typo_in_policy_is_rejected() -> None:
    config = policy_dict()
    config["pii"]["redact_inptu"] = False

    with pytest.raises(ValidationError):
        Policy.model_validate(config)


def test_unknown_action_is_rejected() -> None:
    config = policy_dict()
    config["injection"]["action"] = "allow"

    with pytest.raises(ValidationError):
        Policy.model_validate(config)


def test_more_votes_than_detectors_is_rejected() -> None:
    config = policy_dict()
    config["injection"]["detectors"]["classifier"]["enabled"] = False
    config["injection"]["votes_needed"] = 3

    with pytest.raises(ValidationError, match="votes_needed"):
        Policy.model_validate(config)


def test_disabled_detector_has_no_threshold() -> None:
    config = policy_dict()
    config["injection"]["detectors"]["tfidf"]["enabled"] = False
    policy = Policy.model_validate(config)

    assert policy.injection.detectors.thresholds().keys() == {"keyword", "classifier"}
