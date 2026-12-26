"""Run every detector on every prompt of a split and save the raw scores.

Run with: uv run python -m evals.score dev

Scores are saved without thresholds applied, so thresholds can be tuned without scoring again.
"""

import argparse
import json
import time
from typing import Any

from app.guardrails.detectors import InjectionDetector, build_detectors
from app.guardrails.policy import load_policy
from evals.data import Example, load_examples
from evals.paths import POLICY_PATH, scores_path


def score_example(example: Example, detectors: list[InjectionDetector]) -> dict[str, Any]:
    scores, latency_ms = {}, {}
    for detector in detectors:
        started = time.perf_counter()
        scores[detector.name] = detector.score(example.text)
        latency_ms[detector.name] = (time.perf_counter() - started) * 1000
    return {
        "dataset": example.dataset,
        "is_attack": example.is_attack,
        "scores": scores,
        "latency_ms": latency_ms,
    }


def score_examples(
    examples: list[Example], detectors: list[InjectionDetector]
) -> list[dict[str, Any]]:
    # The first call of a model is slower, so make it before the timed ones.
    for detector in detectors:
        detector.score("warm up")
    return [score_example(example, detectors) for example in examples]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=["dev", "test"])
    args = parser.parse_args()

    detectors = build_detectors(load_policy(POLICY_PATH).injection.detectors)
    examples = load_examples(args.split)
    rows = score_examples(examples, detectors)

    path = scores_path(args.split)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows))
    print(f"Scored {len(rows)} prompts, saved {path}")


if __name__ == "__main__":
    main()
