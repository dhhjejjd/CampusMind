"""Verify the immutable V2 baseline without pinning the live V2+ source file."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from freeze import HERE, digest, manifest

LEGACY_GRAPH = HERE.parents[2] / "ai-service" / "graph_index_v1.py"
FROZEN_GRAPH_KEY = "../../../ai-service/graph_index.py"


def archived_manifest():
    """Bind the frozen graph-source hash to its byte-identical legacy snapshot."""
    actual = manifest()
    actual["files"][FROZEN_GRAPH_KEY] = digest(LEGACY_GRAPH)
    return actual


def check_archived_inputs():
    saved = json.loads((HERE / "freeze.json").read_bytes())
    if saved != archived_manifest():
        raise ValueError("historical frozen baseline drift")
    return saved


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    actual = archived_manifest()
    if args.verify:
        actual = check_archived_inputs()
    print(json.dumps(actual, ensure_ascii=False))
