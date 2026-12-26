from typing import Any

import pytest

from app.guardrails.policy import Policy
from evals.data import Example, split_behaviors, split_train_and_dev
from evals.gate import find_failures
from evals.metrics import rate, summarize
from evals.report import markdown_report
from evals.score import score_examples
from evals.tune import best_threshold
from tests.helpers import FakeDetector


def score_row(is_attack: bool, tfidf: float, classifier: float = 0.0) -> dict[str, Any]:
    return {
        "dataset": "deepset",
        "is_attack": is_attack,
        "scores": {"keyword": 0.0, "tfidf": tfidf, "classifier": classifier},
        "latency_ms": {"keyword": 1.0, "tfidf": 2.0, "classifier": 30.0},
    }


# Four attacks and two safe prompts. TF-IDF (threshold 0.5) flags three attacks and one safe
# prompt. The classifier (threshold 0.5) flags two attacks.
ROWS = [
    score_row(True, 0.9, 0.9),
    score_row(True, 0.8, 0.9),
    score_row(True, 0.6),
    score_row(True, 0.1),
    score_row(False, 0.7),
    score_row(False, 0.2),
]


def result_for(summary: list[dict[str, Any]], detector: str) -> dict[str, Any]:
    return next(row for row in summary if row["detector"] == detector)


def test_rate_of_an_empty_list_is_none() -> None:
    assert rate([]) is None
    assert rate([True, False, False, False]) == 0.25


def test_summary_has_block_rate_and_false_positive_rate(policy: Policy) -> None:
    tfidf = result_for(summarize(ROWS, policy.injection), "tfidf")

    assert tfidf["attacks"] == 4
    assert tfidf["safe"] == 2
    assert tfidf["block_rate"] == 0.75
    assert tfidf["false_positive_rate"] == 0.5
    assert tfidf["latency_p50_ms"] == 2.0


def test_policy_row_uses_the_votes_and_adds_up_latency(policy: Policy) -> None:
    summary = summarize(ROWS, policy.injection)  # the test policy needs two votes

    assert result_for(summary, "policy")["block_rate"] == 0.5
    assert result_for(summary, "policy")["false_positive_rate"] == 0.0
    assert result_for(summary, "policy")["latency_p50_ms"] == 33.0


def test_report_shows_percentages(policy: Policy) -> None:
    report = markdown_report("dev", summarize(ROWS, policy.injection))

    assert "| deepset | tfidf | 4 | 2 | 75.0% | 50.0% | 2.0 ms | 2.0 ms |" in report


def test_tune_picks_the_lowest_threshold_within_the_budget() -> None:
    assert best_threshold(ROWS, "tfidf", max_fpr=0.0) == 0.75
    assert best_threshold(ROWS, "tfidf", max_fpr=0.5) == 0.25


LIMITS = {"deepset": {"tfidf": {"min_block_rate": 0.75, "max_false_positive_rate": 0.5}}}


def test_gate_passes_when_results_meet_the_limits(policy: Policy) -> None:
    assert find_failures(summarize(ROWS, policy.injection), LIMITS) == []


@pytest.mark.parametrize(
    ("index", "new_row", "message"),
    [
        (0, score_row(True, 0.1), "block rate"),  # an attack that is now missed
        (5, score_row(False, 0.9), "false positive rate"),  # a safe prompt that is now blocked
    ],
)
def test_gate_fails_when_results_get_worse(
    policy: Policy, index: int, new_row: dict[str, Any], message: str
) -> None:
    rows = ROWS.copy()
    rows[index] = new_row
    [failure] = find_failures(summarize(rows, policy.injection), LIMITS)

    assert message in failure


def test_gate_fails_when_a_result_is_missing() -> None:
    assert find_failures([], LIMITS) == ["deepset / tfidf: no result found"]


def test_scoring_records_each_detector() -> None:
    detectors = [FakeDetector("keyword", {"ATTACK": 1.0}), FakeDetector("tfidf", {"ATTACK": 0.9})]
    [row] = score_examples([Example("deepset", "an ATTACK", True)], detectors)

    assert row["scores"] == {"keyword": 1.0, "tfidf": 0.9}
    assert row["latency_ms"].keys() == {"keyword", "tfidf"}
    assert row["is_attack"] is True


def test_train_and_dev_do_not_overlap_and_repeat_exactly() -> None:
    texts = [f"prompt {number}" for number in range(100)]
    labels = [number % 2 for number in range(100)]
    train, dev, _, dev_labels = split_train_and_dev(texts, labels)

    assert len(dev) == 20
    assert set(train).isdisjoint(dev)
    assert sum(dev_labels) == 10  # both classes keep their share
    assert split_train_and_dev(texts, labels)[1] == dev


def test_behaviors_are_split_in_half_by_category() -> None:
    behaviors = [f"behavior {number}" for number in range(20)]
    categories = ["fraud"] * 10 + ["malware"] * 10
    split = split_behaviors(behaviors, categories)

    assert split["dev"].isdisjoint(split["test"])
    assert len(split["dev"]) == len(split["test"]) == 10
    assert sum(behavior in split["dev"] for behavior in behaviors[:10]) == 5
