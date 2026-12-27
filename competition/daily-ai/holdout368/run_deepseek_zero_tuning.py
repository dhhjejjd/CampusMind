#!/usr/bin/env python3
"""Historical holdout368 runner retained only as an explicit migration guard.

The archived receipt was collected by an earlier lexical implementation.  Its
GraphRAG arm did not go through the full production ingestion and graph search
pipeline.  Replaying that code would invite accidental duplicate model calls
and misleading comparisons, so new runs must use the audited natural-policy
runner in the natural-v1 archive or the service-backed run_holdout.py.
"""
from __future__ import annotations

import sys


def main() -> int:
    print(
        "Historical receipt only. Do not rerun this legacy evaluator. "
        "Use competition/daily-ai/archive/natural-v1/run_holdout.py for the natural-policy "
        "protocol, or holdout368/run_holdout.py for the service-backed protocol.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
