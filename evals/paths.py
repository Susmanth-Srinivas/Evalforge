from pathlib import Path

RESULTS_DIR = Path("evals/results")
POLICY_PATH = Path("config/policy.yaml")
GATE_PATH = Path("evals/thresholds.yaml")


def scores_path(split: str) -> Path:
    return RESULTS_DIR / f"scores_{split}.json"


def summary_path(split: str) -> Path:
    return RESULTS_DIR / f"{split}.json"


def report_path(split: str) -> Path:
    return RESULTS_DIR / f"{split}.md"
