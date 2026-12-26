"""Download the classifier named in config/policy.yaml. The Docker build runs this."""

from pathlib import Path

from app.guardrails.detectors import ClassifierDetector
from app.guardrails.policy import load_policy


def main() -> None:
    policy = load_policy(Path("config/policy.yaml"))
    ClassifierDetector.from_hub(policy.injection.detectors.classifier)
    print("Classifier downloaded.")


if __name__ == "__main__":
    main()
