#!/usr/bin/env python3
"""Offline verification of the committed synthetic-persona receipt."""
from __future__ import annotations

import argparse
import json
import pathlib
import re

from run_persona_sim import metrics

HERE = pathlib.Path(__file__).resolve().parent
FORBIDDEN = re.compile(r"authorization|bearer\s+[a-z0-9._-]{12,}|password|\"token\"", re.I)


def receipt_metrics(rows: list[dict], schema: int) -> dict:
    """Recompute the matching public schema without rewriting old evidence."""
    current = metrics(rows)
    if schema == 2:
        return current
    if schema == 1:
        legacy = {key: value for key, value in current.items()
                  if key not in {"fixedReferenceMatchRate", "fixedReferences", "sourceModes"}}
        legacy["conflictClauseDetectionRate"] = current["fixedReferenceMatchRate"]
        legacy["conflictClauses"] = {
            "detected": current["fixedReferences"]["matched"],
            "total": current["fixedReferences"]["total"],
        }
        return legacy
    raise ValueError("unsupported receipt schema")


def verify(path: pathlib.Path) -> dict:
    raw = path.read_text("utf8")
    if FORBIDDEN.search(raw):
        raise ValueError("receipt contains a credential-like field")
    receipt = json.loads(raw)
    schema = receipt.get("schema")
    if schema not in (1, 2) or receipt.get("evaluationType") != "automated-synthetic-persona-simulation":
        raise ValueError("unexpected evaluation type")
    if receipt.get("humanParticipants") != 0 or receipt.get("syntheticPersonas") != 50:
        raise ValueError("persona count or human-participant boundary changed")
    if receipt.get("realBackendHttp") is not True or receipt.get("multiTurn") is not True:
        raise ValueError("receipt does not describe real HTTP multi-turn execution")
    rows = receipt.get("rows")
    if not isinstance(rows, list) or len(rows) != 50 or len({r.get("profileId") for r in rows}) != 50:
        raise ValueError("expected 50 unique persona rows")
    recomputed = receipt_metrics(rows, schema)
    if recomputed != receipt.get("metrics"):
        raise ValueError("receipt metrics do not recompute from rows")
    if recomputed["taskCompletionRate"] != 1 or recomputed["toolParameterAccuracy"] != 1:
        raise ValueError("synthetic workflow completion or parameter checks did not pass")
    reference_rate = (recomputed["conflictClauseDetectionRate"] if schema == 1
                      else recomputed["fixedReferenceMatchRate"])
    if recomputed["illegalOperationInterceptionRate"] != 1 or reference_rate != 1:
        raise ValueError("security or citation checks did not pass")
    if recomputed["httpRequests"] < 50 * 12:
        raise ValueError("too few HTTP requests for the declared multi-turn protocol")
    return recomputed


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("receipt", nargs="?", type=pathlib.Path, default=HERE / "receipt.json")
    args = parser.parse_args()
    result = verify(args.receipt)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
