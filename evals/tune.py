"""Show how the detectors do on the dev split at different thresholds and vote counts.

Run with: uv run python -m evals.tune

For each detector it marks the lowest threshold that keeps false positives within the budget,
because a lower threshold catches more attacks. Then it shows the combined policy for each
number of votes, using the thresholds in config/policy.yaml. The test split is never used here.
"""

import argparse
import json
from typing import Any

from app.guardrails.policy import InjectionPolicy, load_policy
from evals.metrics import rate
from evals.paths import POLICY_PATH, scores_path

# The keyword detector is left out because it only ever scores 0 or 1.
TUNED_DETECTORS = ["tfidf", "classifier"]
THRESHOLDS = [round(step * 0.05, 2) for step in range(1, 20)]


def rates_at(
    rows: list[dict[str, Any]], detector: str, threshold: float
) -> tuple[float | None, float | None]:
    """Return the block rate and the false positive rate at one threshold."""
    on_attacks = [row["scores"][detector] >= threshold for row in rows if row["is_attack"]]
    on_safe = [row["scores"][detector] >= threshold for row in rows if not row["is_attack"]]
    return rate(on_attacks), rate(on_safe)


def best_threshold(rows: list[dict[str, Any]], detector: str, max_fpr: float) -> float | None:
    for threshold in THRESHOLDS:
        _, false_positive_rate = rates_at(rows, detector, threshold)
        if false_positive_rate <= max_fpr:
            return threshold
    return None


def print_sweep(rows: list[dict[str, Any]], detector: str, max_fpr: float) -> None:
    best = best_threshold(rows, detector, max_fpr)
    print(f"\n{detector}\nthreshold  block rate  false positive rate")
    for threshold in THRESHOLDS:
        block_rate, false_positive_rate = rates_at(rows, detector, threshold)
        mark = "  <- lowest within budget" if threshold == best else ""
        print(f"{threshold:9.2f}  {block_rate:10.1%}  {false_positive_rate:19.1%}{mark}")


def print_votes(rows: list[dict[str, Any]], policy: InjectionPolicy) -> None:
    print("\npolicy\nvotes needed  block rate  false positive rate")
    for votes_needed in range(1, len(policy.detectors.thresholds()) + 1):
        candidate = policy.model_copy(update={"votes_needed": votes_needed})
        on_attacks = [candidate.is_flagged(row["scores"]) for row in rows if row["is_attack"]]
        on_safe = [candidate.is_flagged(row["scores"]) for row in rows if not row["is_attack"]]
        print(f"{votes_needed:12}  {rate(on_attacks):10.1%}  {rate(on_safe):19.1%}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-fpr", type=float, default=0.05)
    args = parser.parse_args()

    rows = json.loads(scores_path("dev").read_text())
    for detector in TUNED_DETECTORS:
        print_sweep(rows, detector, args.max_fpr)
    print_votes(rows, load_policy(POLICY_PATH).injection)


if __name__ == "__main__":
    main()
