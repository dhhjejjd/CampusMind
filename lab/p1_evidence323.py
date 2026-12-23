"""Static and evidence gates for the P1 scorecard, index and business-value batch."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
required = (
    "competition/SCORECARD.md",
    "competition/BUSINESS_VALUE.md",
    "docs/INDEX.md",
    "competition/daily-ai/semantic_groups.json",
    "competition/daily-ai/results/scorer-self-test.json",
    "competition/daily-ai/results/path-cost.json",
    "competition/daily-ai/results/real-service-20261223-workbuddy-ai-auto.json",
    "ui/path-cost-fixture.html",
    "competition/daily-ai/path_cost_eval.cjs",
)
for relative in required:
    assert (ROOT / relative).is_file(), relative

scorecard = (ROOT / "competition/SCORECARD.md").read_text("utf-8")
assert "不能证明" in scorecard
assert "真实服务配对结果" in scorecard
assert "不能据此宣称 GraphRAG 更快" in scorecard
assert "不是用户研究" in scorecard
business = (ROOT / "competition/BUSINESS_VALUE.md").read_text("utf-8")
for phrase in ("不是云厂商、学校或集成商的正式报价", "估算", "待验证", "推广路径"):
    assert phrase in business, phrase
index = (ROOT / "docs/INDEX.md").read_text("utf-8")
for relative in (
    "../README.md",
    "../competition/SCORECARD.md",
    "../competition/BUSINESS_VALUE.md",
    "HANDOVER.md",
    "COMPETITION-NEXT-PLAN.md",
    "FIXES.md",
):
    assert relative in index, relative

for document in (
    ROOT / "competition/SCORECARD.md",
    ROOT / "competition/BUSINESS_VALUE.md",
    ROOT / "docs/INDEX.md",
):
    for target in re.findall(r"\[[^]]+\]\(([^)]+)\)", document.read_text("utf-8")):
        if "://" in target or target.startswith("#"):
            continue
        assert (document.parent / target.split("#", 1)[0]).resolve().exists(), (
            document.relative_to(ROOT),
            target,
        )

scorer = json.loads(
    (ROOT / "competition/daily-ai/results/scorer-self-test.json").read_text("utf-8")
)
assert scorer["kind"] == "self-test-only"
assert scorer["summary"]["synthetic"] is True
assert scorer["summary"]["n"] == 30
assert scorer["summary"]["accuracy"] == 1.0
assert scorer["summary"]["strict_accuracy"] == 1.0
checks = scorer["scoring_contract_checks"]
assert checks["synonym_rescue"]["synonym_rescued"] is True
assert checks["wrong_answer"]["correct"] is False
assert checks["unsupported_citation"]["citation_traceability"] is False
assert checks["unsupported_synonym_evidence"]["citation_traceability"] is False
assert checks["abstention_with_citation"]["failure_reasons"] == [
    "abstention_with_citation"
]
assert checks["request_error"]["abstention_correct"] is False

live_path = ROOT / "competition/daily-ai/results/real-service-20261223-workbuddy-ai-auto.json"
live_text = live_path.read_text("utf-8")
assert "eval-token" not in live_text
live = json.loads(live_text)
assert live["kind"] == "live-service-run"
assert live["model_reported_by_operator"] == "workbuddy-ai/auto"
assert "not proof of an exact upstream model" in live["model_label_caveat"]
assert live["evaluation_design"] == {
    "same_frozen_questions": True,
    "same_corpus_and_index": True,
    "same_model_route": True,
    "question_order": "original frozen order",
    "mode_order": "alternating: even questions use the listed order, odd questions reverse it",
    "request_count": 60,
    "min_interval_seconds": 2.1,
    "pace_wait_excluded_from_latency": True,
    "automatic_retries": False,
}
assert len(live["execution_order"]) == 30
assert all(
    row["modes"] == (["rag", "graphrag"] if index % 2 == 0 else ["graphrag", "rag"])
    for index, row in enumerate(live["execution_order"])
)
for label in ("rag", "graphrag"):
    result = live["results"][label]
    assert result["n"] == 30 and result["errors"] == 0
    assert result["accuracy"] == result["strict_accuracy"] == 0.9333
    assert result["synonym_rescued"] == 0
    assert result["citation_traceability"] == 0.9167
    assert result["abstention_correctness"] == 1.0
assert live["paired"] == {
    "n": 30,
    "both_correct": 28,
    "rag_only_correct": 0,
    "graphrag_only_correct": 0,
    "both_wrong": 2,
    "strict_accuracy_delta_graphrag_minus_rag": 0.0,
    "citation_traceable_delta_graphrag_minus_rag": 0.0,
    "paired_latency_delta_ms": {
        "median_graphrag_minus_rag": -370.15,
        "mean_graphrag_minus_rag": -1799.09,
    },
}

path_cost = json.loads(
    (ROOT / "competition/daily-ai/results/path-cost.json").read_text("utf-8")
)
assert path_cost["kind"] == "controlled-browser-interaction-benchmark"
assert "not a field user study" in path_cost["disclaimer"]
assert path_cost["runs"] >= 10
assert path_cost["component"] == "ui/src/components/ActionCards.vue"
assert path_cost["paths"]["conventional_list_flow"]["interactions"] == 5
assert path_cost["paths"]["controlled_action_card"]["interactions"] == 2
assert path_cost["comparison"]["interaction_reduction_percent"] == 60
print("PASS P1 scorer evidence, controlled interaction cost, index and business-value boundaries")
