"""Offline recount of a historical experiment on synthetic questions.

Run after Maven packaging. --verify-original optionally checks the private archive
and every Java outcome against this redacted projection. No network or credentials.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / "lab/frozen244.py").is_file())
sys.path.insert(0, str(ROOT / "lab"))
import replay246 as replay

ARCHIVE_SOURCE = HERE / "archive" / "HelpDiagnosis.java"
RECEIPT = HERE / "frozen_history_20261226.json"
RECEIPT_SHA = "daeabb2fc707c563bb9e25b791d08d90478ab824d1aab1f3779cac70d5cb8f8a"
ORIGINAL_SHA = "a6f9137792bc5ad826df01d29b4202c5247f47024d90c77c0b1d3b7187a71b2d"
SCHEMA_SHA = "e23fbc7edd2de1c621b7913af03408386b30cd2a1b4ea35b07459a914d9356f6"
LABELS = {"boundary", "containment", "travel", "and", "or", "other"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def span(text, quote):
    if quote == "":
        return None
    start = text.find(quote)
    return [start, start + len(quote)] if start >= 0 else "not_contiguous"


def project(raw):
    """Only project a pinned synthetic archive. Free-text responses stay private."""
    require(sha(raw) == ORIGINAL_SHA, "original bytes do not match archive")
    log = json.loads(raw)
    replay.inputs(log, ARCHIVE_SOURCE)
    rows = []
    for case, call in zip(replay.cases(), log["results"], strict=True):
        row = {"id": case["id"], "textHash": call["textHash"], "ms": call["ms"],
               "cny": call["cny"], "replyHash": sha(call["reply"].encode())}
        if row["replyHash"] == SCHEMA_SHA:
            row["schemaEcho"] = True
        else:
            reply = json.loads(call["reply"])
            require(set(reply) == {"first", "second", "evidence", "alternative"}
                    and reply["first"] in LABELS and reply["second"] in LABELS, "unrecognized output")
            row.update(first=reply["first"], second=reply["second"],
                       evidence=span(case["text"], reply["evidence"]),
                       alternative=span(case["text"], reply["alternative"]))
        rows.append(row)
    return {
        "kind": "historical-synthetic-routing",
        "utc": log["utc"], "model": log["model"], "source": log["source"], "corpus": log["corpus"],
        "archiveSha256": ORIGINAL_SHA,
        "systemPromptSha256": "ccd202c2e52c2a19dced92fb33dcccfa4bfefd589447ee2a13aa3e07b2ea4adb",
        "runner": {"modelRequested": "deepseek-chat", "temperature": 0, "thinking": "disabled",
                   "format": "json_object", "maxTokens": 320, "timeoutSeconds": 25, "workers": 8,
                   "inputCnyPerMillion": 2, "outputCnyPerMillion": 8},
        "limits": [
            "60 public synthetic families previously used in development. No independent holdout or people.",
            "The log label uses only the first nonempty model name returned. No provider attestation.",
            "One question per request without case ID, reference label or history. Transport differs from production.",
            "Client request ms include network time. Estimated cost uses token rates, not a bill.",
            "Offsets are zero-based Unicode code points, end exclusive. Null means an empty excerpt.",
            "Invalid excerpts and schema echoes are redacted. Java outcomes were checked against original replies.",
        ],
        "results": rows,
    }


def excerpt(text, coords):
    if coords is None:
        return ""
    if coords == "not_contiguous":
        return "\x00"  # Deliberately fails the Java excerpt test.
    require(type(coords) is list and len(coords) == 2 and all(type(v) is int for v in coords)
            and 0 <= coords[0] < coords[1] <= len(text), "bad excerpt range")
    return text[slice(*coords)]


def reconstruct(data):
    require(data["archiveSha256"] == ORIGINAL_SHA, "unrecognized archive")
    record = {key: data[key] for key in ("model", "source", "corpus")}
    calls = []
    for case, row in zip(replay.cases(), data["results"], strict=True):
        require(row["id"] == case["id"], "invalid case order")
        if row.get("schemaEcho"):
            require(row["replyHash"] == SCHEMA_SHA, "wrong schema digest")
            body = "{}"  # Preserve rejection without publishing malformed outputs.
        else:
            require(row["first"] in LABELS and row["second"] in LABELS, "bad prediction label")
            reply = {"first": row["first"], "second": row["second"],
                     "evidence": excerpt(case["text"], row["evidence"]),
                     "alternative": excerpt(case["text"], row["alternative"])}
            body = json.dumps(reply, ensure_ascii=False, separators=(",", ":"))
            if "not_contiguous" not in (row["evidence"], row["alternative"]):
                require(sha(body.encode()) == row["replyHash"], "exact prediction mismatch")
        calls.append(dict(textHash=row["textHash"], ms=row["ms"], cny=row["cny"], reply=body))
    record["results"] = calls
    replay.inputs(record, ARCHIVE_SOURCE)  # Checks protocol, source, question hashes, order and metric bounds.
    return record


def load(raw):
    require(sha(raw.replace(b"\r\n", b"\n")) == RECEIPT_SHA, "receipt changed")
    return json.loads(raw)


def report(data, original=None):
    record = reconstruct(data)
    if original is not None:
        require(project(original) == data, "archive projection changed")
        expected = replay.replay(replay.inputs(json.loads(original), ARCHIVE_SOURCE), ARCHIVE_SOURCE)
        require(expected == replay.replay(replay.inputs(record, ARCHIVE_SOURCE), ARCHIVE_SOURCE), "redaction changed Java decisions")
    scores = replay.summarize(record, ARCHIVE_SOURCE)
    raw = {"correct": 0, "wrong": 0, "manual": 0}
    for case, row in zip(replay.cases(), data["results"], strict=True):
        first = row.get("first", "other")
        raw["manual" if first == "other" else "correct" if first == case["gold"] else "wrong"] += 1
    rows = data["results"]
    coverage_pass = scores["correctDelta"][0] >= 0.10
    safety_pass = scores["wrongDelta"][0] <= 0
    return {
        "kind": data["kind"], "utc": data["utc"], "modelReported": data["model"],
        "samples": len(rows), "referenceOtherCountsAsDeferral": True,
        "transportMissing": scores["model"]["failed"],
        "schemaEcho": [r["id"] for r in rows if r.get("schemaEcho")],
        "nonContiguousQuote": [r["id"] for r in rows if "not_contiguous" in
                               (r.get("evidence"), r.get("alternative"))],
        "unverifiedFirstLabelOnly": raw,
        "arms": {name: {key: scores[name][key] for key in ("correct", "wrong", "manual", "overreach", "errors")}
                 for name in ("rules", "model", "hybrid")},
        "modelArm": "Java verifiedPair after model output. Unverified first label is diagnostic only.",
        "clientRequestP95Ms": scores["model"]["providerP95"],
        "estimatedCostCny": round(scores["model"]["costCNY"], 7),
        "offlineHybridRequestsUsed": scores["hybrid"]["calls"],
        "familyBootstrap": {key: scores[key] for key in ("correctDelta", "wrongDelta")},
        "endToEnd": "unmeasured",
        "targets": {"coverageGainAtLeastTenPoints": coverage_pass,
                    "noIncreaseInWrongRoutes": safety_pass, "endToEndP95AtMost3s": None},
        "targetMet": None if coverage_pass and safety_pass else False,
        "archiveCheckedThisRun": original is not None,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-original", type=Path, help="optional private historical log, never transmitted")
    parser.add_argument("--war", type=Path,
                        help="built ROOT.war used for Java replay (defaults to target/ROOT.war)")
    args = parser.parse_args()
    if args.war is not None:
        os.environ["CAMPUS_WAR"] = str(args.war.resolve())
    raw = args.verify_original.read_bytes() if args.verify_original else None
    print(json.dumps(report(load(RECEIPT.read_bytes()), raw), indent=2, allow_nan=False))
