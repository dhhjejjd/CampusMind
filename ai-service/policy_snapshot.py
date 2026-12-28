"""Read-only, public policy graph. Never consult a student's library or the test labels.

Rebuild with the existing build_graph_index.py into an empty staging directory.
Only its canonical graph.json is distributed, renamed to policy_graph.json.
The pinned digest is the graphSha256 published by both frozen protocols.
"""
from hashlib import sha256
import json
from pathlib import Path
from threading import Lock

from graph_index import PolicyGraphIndex


GRAPH_SHA256 = "2e69c94fe86b1b458e2a967f7cff966286d3cc15e83519c397e39d0489014232"
_FILE = Path(__file__).with_name("policy_graph.json")
_lock = Lock()
_index = None


def _load(path: Path) -> PolicyGraphIndex:
    # Verify and deserialize the same bytes, even if an operator replaces the file.
    with path.open("rb") as stream:
        data = stream.read(2 * 1024 * 1024)
    if sha256(data).hexdigest() != GRAPH_SHA256:
        raise ValueError("unverified policy snapshot")
    graph = json.loads(data)
    return PolicyGraphIndex(graph["facts"], graph["clauses"], aliases=graph["aliases"])


def policy_index() -> PolicyGraphIndex:
    """Share a single verified snapshot per service process, including portable mode."""
    global _index
    with _lock:
        if _index is None:
            _index = _load(_FILE)
        return _index
