#!/usr/bin/env python3
"""Audit the archived adb525a receipt offline. Integrity is not eligibility."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from pathlib import Path

import freeze

ROOT = Path(__file__).resolve().parent
# SHA-256 of the LF-normalized Git blob, not a provider signature.
ARCHIVE_SHA256 = "cf53028fc0f1b3ecd0ade9f9ea671ad7ef34344d2c48dd3098a81f655d20807c"
ABSTAIN = "依据不足或请求超出范围，无法回答。"
MODES = ("rag", "graphrag")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def audit_rows(data, questions, corpus):
    """Recompute the historical word-match screen without trusting its labels."""
    raw = data["rows"]
    order = [(mode, qid) for mode in MODES for qid in questions]
    require(len(raw) == 80 and [(r["mode"], r["questionId"]) for r in raw] == order,
            "expected one row per question and arm in archived block order")
    arms = {mode: {"correct": 0, "wrong": 0, "abstain": 0, "citation": 0} for mode in MODES}
    latencies = []
    inputs = outputs = 0
    for row in raw:
        mode, qid = row["mode"], row["questionId"]
        question = questions[qid]
        evidence = row["evidence"]
        require(isinstance(evidence, list) and len(evidence) == (6 if mode == "rag" else 8)
                and all(isinstance(s, str) and s in corpus for s in evidence)
                and len(set(evidence)) == len(evidence), f"{qid}: evidence outside frozen corpus or budget")
        response = row["response"]
        digest = hashlib.sha256(json.dumps(response, ensure_ascii=False, sort_keys=True).encode())
        require(row["responseSha256"] == digest.hexdigest(), f"{qid}: response hash mismatch")
        refs, text = response["citations"], response["answer"]
        require(isinstance(text, str) and isinstance(refs, list)
                and all(type(ref) is int and 1 <= ref <= len(evidence) for ref in refs)
                and len(refs) == len(set(refs))
                and set(map(int, re.findall(r"\[(\d+)\]", text))) == set(refs),
                f"{qid}: invalid or inconsistent citations")
        refusal = question["type"] == "must_abstain"
        clean_refusal = refusal and text.strip() == ABSTAIN and not refs
        facts = all(any(v in text for v in group) for group in question["requiredFactGroups"])
        screening = row["screening"]
        require(screening["validCitations"] is True and screening["factGroupsMentioned"] is facts
                and screening["abstainScreen"] is clean_refusal, f"{qid}: screening mismatch")
        hit = clean_refusal if refusal else facts and bool(refs)
        arm = arms[mode]
        arm["correct"] += int(hit)
        arm["wrong"] += int(not hit)
        arm["citation"] += int(not refusal and bool(refs))
        arm["abstain"] += int(clean_refusal)

        usage = row["usage"]
        counts = [usage[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens")]
        require(all(type(n) is int and n >= 0 for n in counts) and sum(counts[:2]) == counts[2],
                f"{qid}: invalid token counts")
        inputs += counts[0]
        outputs += counts[1]
        ms = row["latencyMs"]
        require(type(ms) in (int, float) and math.isfinite(ms) and ms >= 0, f"{qid}: invalid latency")
        latencies.append(ms)

    # Historical cost assumption in adb525a, not today's tariff or an invoice.
    summary = {
        "calls": len(raw), "inputTokens": inputs, "outputTokens": outputs,
        "p95LatencyMs": sorted(latencies)[math.ceil(.95 * len(raw)) - 1],
        "estimatedCostCny": (inputs * 2 + outputs * 8) / 1_000_000,
    }
    require(data["summary"] == summary, "summary mismatch")
    shared = sum(a["evidence"] == b["evidence"][:6] for a, b in zip(raw[:40], raw[40:]))
    return {
        "status": "ARCHIVED_INVALID_CONTROL",
        "dataset": data["datasetId"], "rows": len(raw), **summary,
        "historicalLexicalScreen": arms,
        "control": {
            "validForComparativeGain": False, "productionIndexAndSearch": False,
            "evidencePerArm": {"rag": 6, "graphrag": 8}, "sameFirstSixPairs": shared,
            "reasons": ["line_number_edges", "unequal_evidence_budgets", "blocked_arm_order"],
        },
        "semanticAccuracy": None, "multiHopNetDeltaGraphMinusRag": None,
    }


def verify(root=ROOT):
    manifest = freeze.verify_frozen(root)
    blob = (root / "receipt.json").read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(blob).hexdigest() == ARCHIVE_SHA256, "archived receipt hash mismatch")
    data = json.loads(blob)
    require(all(data[k] == manifest[k] for k in ("datasetId", "datasetSha256")), "wrong frozen dataset")
    service = data["service"]
    # Preserve metadata invariants without treating a self-declaration as a runtime trace.
    require(service["provider"] == "DeepSeek API" and service["promptSha256"]
            and service["retrievalPolicy"] == "all six frozen documents; no question sourceIds used"
            and service["graphRetriever"] == "ai-service/graph_rag.rank_edges"
            and "zhixing-campus" not in json.dumps(data, ensure_ascii=False), "archive metadata mismatch")
    questions = {q["id"]: q for q in freeze.load_json(root / "questions40.json")["questions"]}
    corpus = {line.strip() for src in freeze.load_json(root / "sources.json")["sources"]
              for line in (root / src["redactedFile"]).read_text(encoding="utf8").splitlines()
              if line.strip()}
    return audit_rows(data, questions, corpus)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-valid", action="store_true", help="require a valid production comparison")
    args = parser.parse_args()
    report = verify()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.require_valid and not report["control"]["validForComparativeGain"]:
        parser.error("archived comparison is ineligible for production gain")


if __name__ == "__main__":
    main()
