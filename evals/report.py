"""Apply the thresholds in config/policy.yaml to saved scores and write the results.

Run with: uv run python -m evals.report dev
"""

import argparse
import json
from typing import Any

from app.guardrails.policy import load_policy
from evals.metrics import summarize
from evals.paths import POLICY_PATH, report_path, scores_path, summary_path

HEADER = (
    "| Dataset | Detector | Attacks | Safe prompts | Block rate | False positive rate "
    "| p50 latency | p95 latency |\n|---|---|---|---|---|---|---|---|\n"
)


def percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1%}"


def table_line(row: dict[str, Any]) -> str:
    cells = [
        row["dataset"],
        row["detector"],
        str(row["attacks"]),
        str(row["safe"]),
        percent(row["block_rate"]),
        percent(row["false_positive_rate"]),
        f"{row['latency_p50_ms']:.1f} ms",
        f"{row['latency_p95_ms']:.1f} ms",
    ]
    return "| " + " | ".join(cells) + " |\n"


def markdown_report(split: str, summary: list[dict[str, Any]]) -> str:
    lines = [
        f"# Results on the {split} split\n\n",
        f"Written by `python -m evals.report {split}`. Do not edit by hand.\n\n",
        HEADER,
        *(table_line(row) for row in summary),
        "\nThe `policy` rows are the gateway's real decision, with the thresholds and votes in\n",
        "`config/policy.yaml`. Latency is per prompt, on the machine that ran `evals.score`.\n",
    ]
    return "".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=["dev", "test"])
    args = parser.parse_args()

    rows = json.loads(scores_path(args.split).read_text())
    summary = summarize(rows, load_policy(POLICY_PATH).injection)
    summary_path(args.split).write_text(json.dumps(summary, indent=2))
    report = markdown_report(args.split, summary)
    report_path(args.split).write_text(report)
    print(report)


if __name__ == "__main__":
    main()
