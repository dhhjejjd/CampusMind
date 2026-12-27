#!/usr/bin/env python3
"""Historical holdout368 runner retained only as an explicit migration guard.

The archived receipt was collected by an earlier lexical implementation.  Its
GraphRAG arm did not go through the full production ingestion and graph search
pipeline.  Replaying that code would invite accidental duplicate model calls
and misleading comparisons. The natural-v1 module runner is also archived.
"""
from __future__ import annotations

import sys


def main() -> int:
    print(
        "Historical receipt only. Do not rerun this legacy evaluator. "
        "competition/daily-ai/archive/natural-v1/run_holdout.py is also audit-only. "
        "Use verify_holdout.py offline. A new comparison needs an unseen frozen dataset.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
