from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictPolicy(BaseModel):
    # A typo in the policy file should stop startup, not silently turn a check off.
    model_config = ConfigDict(extra="forbid")


class PiiPolicy(StrictPolicy):
    redact_input: bool
    redact_output: bool
    min_score: float = Field(ge=0, le=1)
    entities: list[str] = Field(min_length=1)


class DetectorPolicy(StrictPolicy):
    enabled: bool
    threshold: float = Field(gt=0, le=1)


class KeywordPolicy(DetectorPolicy):
    patterns: list[str] = Field(min_length=1)


class TfidfPolicy(DetectorPolicy):
    model_path: Path


class ClassifierPolicy(DetectorPolicy):
    repo: str
    revision: str


class DetectorPolicies(StrictPolicy):
    keyword: KeywordPolicy
    tfidf: TfidfPolicy
    classifier: ClassifierPolicy

    def thresholds(self) -> dict[str, float]:
        """The threshold of each enabled detector, by detector name."""
        policies = {"keyword": self.keyword, "tfidf": self.tfidf, "classifier": self.classifier}
        return {name: policy.threshold for name, policy in policies.items() if policy.enabled}


class InjectionPolicy(StrictPolicy):
    action: Literal["block", "log"]
    votes_needed: int = Field(ge=1)
    detectors: DetectorPolicies

    def is_flagged(self, scores: dict[str, float]) -> bool:
        """Decide from one message's scores whether enough detectors call it an injection."""
        thresholds = self.detectors.thresholds()
        votes = sum(score >= thresholds[name] for name, score in scores.items())
        return votes >= self.votes_needed

    @model_validator(mode="after")
    def enough_detectors_for_votes(self) -> "InjectionPolicy":
        enabled_count = len(self.detectors.thresholds())
        if 0 < enabled_count < self.votes_needed:
            raise ValueError("votes_needed is higher than the number of enabled detectors")
        return self


class Policy(StrictPolicy):
    max_prompt_chars: int = Field(gt=0)
    pii: PiiPolicy
    injection: InjectionPolicy


def load_policy(path: Path) -> Policy:
    return Policy.model_validate(yaml.safe_load(path.read_text()))
