"""Turns detector scores into block rate, false positive rate and latency."""

from typing import Any

import numpy as np

from app.guardrails.policy import InjectionPolicy

POLICY = "policy"  # the row for the combined decision, as the gateway makes it


def rate(flags: list[bool]) -> float | None:
    """The share of True values, or None for an empty list."""
    return sum(flags) / len(flags) if flags else None


def summary_row(
    detector: str, rows: list[dict[str, Any]], flagged: list[bool], latencies: list[float]
) -> dict[str, Any]:
    on_attacks = [flag for row, flag in zip(rows, flagged, strict=True) if row["is_attack"]]
    on_safe = [flag for row, flag in zip(rows, flagged, strict=True) if not row["is_attack"]]
    return {
        "dataset": rows[0]["dataset"],
        "detector": detector,
        "attacks": len(on_attacks),
        "safe": len(on_safe),
        # Block rate: the share of attacks that were caught.
        "block_rate": rate(on_attacks),
        # False positive rate: the share of safe prompts that were blocked by mistake.
        "false_positive_rate": rate(on_safe),
        "latency_p50_ms": float(np.percentile(latencies, 50)),
        "latency_p95_ms": float(np.percentile(latencies, 95)),
    }


def summarize_dataset(rows: list[dict[str, Any]], policy: InjectionPolicy) -> list[dict[str, Any]]:
    """One summary row per detector, and one for the combined policy."""
    summary = []
    for name, threshold in policy.detectors.thresholds().items():
        flagged = [row["scores"][name] >= threshold for row in rows]
        latencies = [row["latency_ms"][name] for row in rows]
        summary.append(summary_row(name, rows, flagged, latencies))

    flagged = [policy.is_flagged(row["scores"]) for row in rows]
    # The gateway runs every detector, so the policy's latency is their sum.
    latencies = [sum(row["latency_ms"].values()) for row in rows]
    summary.append(summary_row(POLICY, rows, flagged, latencies))
    return summary


def summarize(rows: list[dict[str, Any]], policy: InjectionPolicy) -> list[dict[str, Any]]:
    summary = []
    for dataset in sorted({row["dataset"] for row in rows}):
        dataset_rows = [row for row in rows if row["dataset"] == dataset]
        summary.extend(summarize_dataset(dataset_rows, policy))
    return summary
