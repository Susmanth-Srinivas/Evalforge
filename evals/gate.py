"""Fail if the dev results are worse than the limits in evals/thresholds.yaml.

Run with: uv run python -m evals.gate

GitHub Actions runs this on every pull request. It exits with an error when a detector
catches fewer attacks or blocks more safe prompts than the limits allow.
"""

import json
import sys
from typing import Any

import yaml

from evals.paths import GATE_PATH, summary_path


def find_failures(summary: list[dict[str, Any]], limits: dict[str, Any]) -> list[str]:
    results = {(row["dataset"], row["detector"]): row for row in summary}
    failures = []
    for dataset, detectors in limits.items():
        for detector, limit in detectors.items():
            name = f"{dataset} / {detector}"
            row = results.get((dataset, detector))
            if row is None:
                failures.append(f"{name}: no result found")
                continue
            if row["block_rate"] < limit["min_block_rate"]:
                failures.append(
                    f"{name}: block rate {row['block_rate']:.3f} "
                    f"is below the minimum {limit['min_block_rate']}"
                )
            if row["false_positive_rate"] > limit["max_false_positive_rate"]:
                failures.append(
                    f"{name}: false positive rate {row['false_positive_rate']:.3f} "
                    f"is above the maximum {limit['max_false_positive_rate']}"
                )
    return failures


def main() -> None:
    summary = json.loads(summary_path("dev").read_text())
    limits = yaml.safe_load(GATE_PATH.read_text())
    failures = find_failures(summary, limits)
    for failure in failures:
        print(f"FAIL {failure}")
    if failures:
        sys.exit(1)
    print("Evaluation gate passed.")


if __name__ == "__main__":
    main()
