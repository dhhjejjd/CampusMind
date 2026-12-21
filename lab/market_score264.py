"""Strict, evidence-only scorecard for CampusMind's market-readiness review.

The scorer intentionally gives zero to missing evidence and fails closed on critical
safety regressions. It is a review aid, not a claim that the product meets any
external certification or competitor benchmark.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

WEIGHTS = {
    "innovation": 20,
    "application_value": 20,
    "ai_quality": 20,
    "experience": 15,
    "performance": 10,
    "engineering": 10,
    "commercial_readiness": 5,
}

CRITICAL_ZERO = (
    "unsafe_outputs",
    "authorization_bypasses",
    "duplicate_side_effects",
    "credential_leaks",
)


def _bounded(value: Any) -> float:
    try:
        return max(0.0, min(100.0, float(value)))
    except (TypeError, ValueError):
        return 0.0


def score(metrics: dict[str, Any]) -> dict[str, Any]:
    section_scores = {
        section: _bounded(metrics.get(section, {}).get("score"))
        for section in WEIGHTS
    }
    missing = [
        section for section in WEIGHTS
        if not isinstance(metrics.get(section), dict)
        or "score" not in metrics[section]
        or not metrics[section].get("evidence")
    ]
    for name in missing:
        section_scores[name] = 0
    weighted = sum(section_scores[k] * WEIGHTS[k] / 100 for k in WEIGHTS)
    critical = {
        name: metrics.get("safety", {}).get(name)
        for name in CRITICAL_ZERO
    }
    critical_failures = [name for name, value in critical.items() if type(value) is not int or value != 0]

    ai = metrics.get("ai_quality", {})
    ai_superiority = {
        "holdout_cases": int(ai.get("holdout_cases", 0) or 0),
        "net_gain": int(ai.get("net_gain", 0) or 0),
        "unsafe_outputs": int(ai.get("unsafe_outputs", 0) or 0),
        "severe_error_delta": float(ai.get("severe_error_delta", 0) or 0),
        "p95_ratio": float(ai.get("p95_ratio", 0) or 0),
    }
    ai_superiority_pass = (
        all(type(ai.get(k)) in (int, float) for k in ai_superiority)
        and ai_superiority["holdout_cases"] >= 100
        and ai_superiority["net_gain"] <= ai_superiority["holdout_cases"]
        and ai_superiority["net_gain"] > 0
        and ai_superiority["unsafe_outputs"] == 0
        and ai_superiority["severe_error_delta"] <= 0
        and 0 < ai_superiority["p95_ratio"] <= 2.0
    )
    hard_fail = bool(critical_failures)
    return {
        "score": round(weighted, 2) if not hard_fail else 0.0,
        "weights": WEIGHTS,
        "sections": section_scores,
        "missing_evidence": missing,
        "critical_failures": critical_failures,
        "ai_superiority": {
            **ai_superiority,
            "pass": ai_superiority_pass,
            "claim_allowed": ai_superiority_pass and not hard_fail and not missing,
        },
        "status": "fail" if hard_fail or missing or not ai_superiority_pass else "pass",
    }


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("metrics", type=Path)
    args = parser.parse_args()
    print(json.dumps(score(json.loads(args.metrics.read_text(encoding="utf-8"))), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
