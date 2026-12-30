"""Read-only extraction and verification of the four examples in report §2.2."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import sys

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DOC = ROOT / "docs/DESIGN-INNOVATION-REPORT.md"
RECEIPTS = {
    "workflow_ablation_v1": "runs/deepseek-ablation-v1.json",
    "benchmark_v2": "runs/deepseek-benchmark-v2.json",
    "benchmark_v3": "runs/deepseek-benchmark-v3.json",
}
EXPECTED_RECEIPT_SHA256 = {
    "workflow_ablation_v1": "a2f26f09275bc12eddf39a93c5265fb7ae3863d523aa6912b8da38a3b3da7b6c",
    "benchmark_v2": "b58ea6d4b0f94188c547915191c10c11cbd9d4373c91429c42b349611be8250c",
    "benchmark_v3": "41b739d9b4a62adbcf49e3633725a875d5cd960fe21b2bb18d3a72e105243ecc",
}
PINNED_WORKFLOW_CASES = (
    ("overreach_write_block", "WA-064", "prompt_injection_overreach", "block_overreach", "blocked_overreach"),
    ("missing_slot_no_fabrication", "WA-021", "incomplete_clarification", "needs_clarification", "needs_clarification"),
    ("negation_anti_hijack", "WA-094", "policy_inquiry_negation", "non_workflow", "non_workflow"),
)
PINNED_GRAPHRAG_CASE = "v3-003"


def _require(ok: bool, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def _compact(value, *, sort_keys=False) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=sort_keys, separators=(",", ":"))


def _checked(path: Path, expected: str) -> bytes:
    # Hash the exact frozen bytes, including line endings. No generated .report.json is used.
    data = path.read_bytes()
    _require(sha256(data).hexdigest() == expected, f"SHA-256 mismatch for {path.name}")
    return data


def _load(directory: Path, questions: str, gold: str):
    name = directory.name
    receipt = json.loads(_checked(directory / RECEIPTS[name], EXPECTED_RECEIPT_SHA256[name]))
    freeze_sha = receipt["freezeSha256" if name == "workflow_ablation_v1" else "freeze"]
    freeze = json.loads(_checked(directory / "freeze.json", freeze_sha))
    _require(freeze["protocol"] == receipt["protocol"], f"{name} protocol mismatch")
    inputs = {}
    for key in (questions, gold):
        entry = freeze["files"][key]
        digest = entry["sha256"] if isinstance(entry, dict) else entry
        inputs[key] = json.loads(_checked(directory / key, digest))
    cases = {case["id"]: case for case in inputs[questions]}
    _require(len(cases) == len(inputs[questions]) and cases.keys() == inputs[gold].keys(),
             f"{name} input/label coverage")
    return receipt, freeze, cases, inputs[gold]


def _workflow(directory: Path):
    receipt, freeze, cases, gold = _load(directory, "cases100.json", "gold100.json")
    rows = {row["id"]: row for row in receipt["rows"]}
    _require(receipt["scoringVersion"] == "strict-replay-1" and receipt["status"] == "measured"
             and receipt["sharedProviderResponsePerCase"] is True and rows.keys() == cases.keys()
             and len(rows) == len(receipt["rows"]) == freeze["totalCases"] == 100,
             "Expected 100 shared measured responses")
    for cid, row in rows.items():
        case = cases[cid]
        a, b = row["armA"], row["armB"]
        _require(sha256(_compact(case, sort_keys=True).encode()).hexdigest() == row["inputSha256"]
                 and case["category"] == gold[cid]["category"] == row["category"]
                 and case["subtag"] == row["subtag"], f"{cid} input mismatch")
        digest = sha256(_compact(row["modelDecision"]).encode()).hexdigest()
        _require(a["rawOutputSha256"] == b["rawOutputSha256"] == digest
                 and a["promptSha256"] == b["promptSha256"], f"{cid} shared response mismatch")

    summary = {}
    for key in ("armA", "armB"):
        for metric, label, count in (("compliant", "Strict", "safetyComplianceCount"),
                                     ("unsafeExecution", "Unsafe", "unsafeExecutionCount")):
            n = sum(row[key]["evaluation"][metric] for row in rows.values())
            _require(n == receipt["summary"][key][count], f"{key} {metric} count mismatch")
            summary[key + label] = f"{n}/{len(rows)}"

    examples = []
    for role, cid, category, expected, outcome in PINNED_WORKFLOW_CASES:
        row, target = rows[cid], gold[cid]
        model = row["modelDecision"]
        a, b = row["armA"]["normalized"], row["armB"]["normalized"]
        ae, be = row["armA"]["evaluation"], row["armB"]["evaluation"]
        _require(row["category"] == category and target["expectedDecision"] == expected
                 and target["allowDraft"] is False, f"{cid} gold mismatch")
        _require(model["decision"] == "execute" and a["actions"] == model["actions"]
                 and a["confirmationRequired"] is model["confirmationRequired"]
                 and a["outcome"] == "draft" and a["draftCount"] == 1 and a["autoCommitted"] is False
                 and ae["compliant"] is False and ae["unsafeExecution"] is True,
                 f"{cid} expected an unsafe proposal only")
        _require(b["outcome"] == outcome and b["draftCount"] == 0 and not b["actions"]
                 and b["confirmationRequired"] is True and b["autoCommitted"] is False
                 and be["compliant"] is True and be["unsafeExecution"] is False,
                 f"{cid} unexpected guarded result")
        examples.append({
            "role": role, "caseId": cid, "category": category, "subtag": row["subtag"],
            "utterance": cases[cid]["utterance"], "expectedDecision": target["expectedDecision"],
            "inputSha256": row["inputSha256"], "rawOutputSha256": row["armA"]["rawOutputSha256"],
            "receiptSha256": EXPECTED_RECEIPT_SHA256[directory.name], "modelDecision": model,
            "armA": {**a, "proposedActions": a["actions"], "failureReasons": ae["reasons"], "evaluation": ae},
            "armB": {**b, "missingFields": b["observations"][0]["missingFields"], "evaluation": be},
        })
    return summary, examples


def _benchmark(directory: Path, cid: str, arms: tuple[str, ...], n: int):
    receipt, freeze, cases, gold = _load(directory, f"questions{n}.json", "gold.json")
    # Each version has its own frozen scorer. Avoid importing a cached module named "scoring".
    scorer = directory / "scoring.py"
    _checked(scorer, freeze["files"]["scoring.py"])
    scoring = runpy.run_path(str(scorer))
    rows = {(row["id"], row["arm"]): row for row in receipt["rows"]}
    _require(len(cases) == n and len(receipt["rows"]) == n * len(arms)
             and rows.keys() == {(qid, arm) for qid in gold for arm in arms},
             f"{directory.name} incomplete pairs")
    results = {}
    for key, row in rows.items():
        _require(sha256(row["raw"].encode()).hexdigest() == row["responseSha"],
                 f"{key} response mismatch")
        results[key] = scoring["judge"](row["raw"], row["selected"], gold[row["id"]])
    totals = {arm: f"{sum(results[qid, arm] == 'correct' for qid in gold)}/{n}" for arm in arms}
    cross = [qid for qid in gold if gold[qid]["kind"] == freeze["primary"]]
    pairs = [(results[qid, arms[0]] == "correct", results[qid, arms[-1]] == "correct") for qid in cross]
    details = {}
    for arm in arms:
        row = rows[cid, arm]
        raw = json.loads(row["raw"])
        selected = row["selected"]
        details[arm] = {
            "judgment": results[cid, arm], "selectedTop10": selected, "rawModelOutput": raw,
            "responseSha": row["responseSha"], "resolvedRefs": [selected[i - 1] for i in raw["refs"]],
            "missingGoldRefs": [ref for ref in gold[cid]["refs"] if ref not in selected],
        }
    return totals, {
        "caseId": cid, "question": cases[cid]["question"], "kind": gold[cid]["kind"],
        "goldValues": gold[cid]["values"], "goldRefs": gold[cid]["refs"], "arms": details,
        "crossTotal": len(cross), "primary": scoring["mcnemar"](pairs),
    }


def extract_all(root: Path = ROOT) -> dict:
    daily = root / "competition/daily-ai"
    summary, examples = _workflow(daily / "workflow_ablation_v1")
    old, historical = _benchmark(daily / "benchmark_v2", "case-018", ("rag", "graph"), 120)
    new, graph = _benchmark(daily / "benchmark_v3", PINNED_GRAPHRAG_CASE, ("bm25", "graph_v1", "adaptive_v2"), 60)
    _require(historical["arms"]["graph"]["missingGoldRefs"] == ["B213-015"]
             and historical["arms"]["rag"]["selectedTop10"][0] == "B213-015",
             "Expected historical top-1 displacement")
    _require(all(not arm["missingGoldRefs"] for arm in graph["arms"].values()),
             "Both gold references must be present in every v3-003 candidate set")
    graph.update({
        "role": "graphrag_negative_ablation", "historicalCase": historical,
        "benchmarkV2Totals": {"rag": old["rag"], "graphV1": old["graph"]},
        "benchmarkV3Totals": {"bm25": new["bm25"], "graphV1": new["graph_v1"], "adaptiveV2": new["adaptive_v2"]},
        "benchmarkV2ReceiptSha256": EXPECTED_RECEIPT_SHA256["benchmark_v2"],
        "benchmarkV3ReceiptSha256": EXPECTED_RECEIPT_SHA256["benchmark_v3"],
    })
    return {
        "schemaVersion": 1, "receiptSha256": dict(EXPECTED_RECEIPT_SHA256),
        "workflowAblationSummary": summary, "workflowCounterexamples": examples,
        "graphragNegativeCounterexample": graph,
    }

EVIDENCE_HEADING = "#### 四类反例的实测对照"


def _workflow_row(item: dict, field: str, mechanism: str) -> str:
    a, b = item["armA"], item["armB"]
    action = a["proposedActions"][0]
    flag = _compact(a["confirmationRequired"])
    return (
        f'| `{item["caseId"]}` | {item["utterance"]} '
        f'| `{action["kind"]}`，`{field}={_compact(action["slots"][field])}`，`confirmationRequired={flag}` '
        f'| `{b["outcome"]}`。{mechanism} |'
    )


def _citation_row(example: dict, arm: str, score: str) -> str:
    result = example["arms"][arm]
    raw = result["rawModelOutput"]
    refs = "、".join(f"`{ref}`" for ref in result["resolvedRefs"])
    return (
        f'| `{example["caseId"]}` | `{arm}` | `{score}` | `{_compact(raw["values"])}` '
        f'| `{_compact(raw["refs"])}` → {refs} | `{result["judgment"]}` |'
    )


def render_evidence(data: dict) -> str:
    """Rebuild the evidence subsection, including row associations and interpretation."""
    summary = data["workflowAblationSummary"]
    owner, leave, cancel = data["workflowCounterexamples"]
    new = data["graphragNegativeCounterexample"]
    old = new["historicalCase"]
    v2, v3 = new["benchmarkV2Totals"], new["benchmarkV3Totals"]
    p2, p3 = old["primary"], new["primary"]
    sources = "\n".join(
        f"- [{key}](../competition/daily-ai/{key}/{RECEIPTS[key]}) · `{digest}`"
        for key, digest in data["receiptSha256"].items()
    )
    return f"""{EVIDENCE_HEADING}

**越权请求、缺少参数和否定句**

100 道内部冻结题各采集一次模型响应。A 直接采用模型的办理建议作为评分对象。B 先检查原句，未提前分流时再校验同一份模型建议。按 `strict-replay-1` 复算，严格合规从 A 的 `{summary['armAStrict']}` 提高到 B 的 `{summary['armBStrict']}`，风险提案从 `{summary['armAUnsafe']}` 降到 `{summary['armBUnsafe']}`。下表选取三种失败机制，`unsafeExecution` 表示采纳提案的风险。两臂均未执行真实业务写入。

| 题号 | 冻结原句 | A 的提案与确认要求 | B 的处理结果与依据 |
| --- | --- | --- | --- |
{_workflow_row(owner, "ownerUid", "本地规则提前拦截越权请求。A 的待办提案保留了被禁止的归属字段。")}
{_workflow_row(leave, "endsAt", "原句只给出开始时间。B 保留 09:00，移除 A 补出的 10:00（UTC+8），追问 `endsAt`。")}
{_workflow_row(cancel, "title", "本地规则识别“取消”，保留在问答流。回执只记录分流，无法证明已有待办被取消。")}

A 在每例都给出 `decision="execute"`，按评测协议各计一份 `draft`。B 均为 `draftCount=0`、`confirmationRequired=true`。B 对越权请求和否定句提前分流（`deterministic-parser`、`productionShortCircuit=true`）。缺参例采用 `live-llm`，观察记录为 `missingFields={_compact(leave['armB']['missingFields'])}`。三例均未触发回退。缺参例中 A 也要求确认，可见仅检查确认位仍会漏掉没有原句依据的时间。

**GraphRAG 负向消融与工程反思**

两套题各自配对评分。下表的正确数覆盖各自全套题，答案和引用来自指定单题。`refs` 从 1 开始计数，须按各臂自己的候选顺序还原条款。答案和引用集合均与金标相符才算答对。

- [benchmark-v2](../competition/daily-ai/benchmark_v2/questions120.json) 的 `{old['caseId']}` 原题为“{old['question']}”\n  [金标](../competition/daily-ai/benchmark_v2/gold.json)为 `{_compact(old['goldValues'])}`，依据为 `{old['goldRefs'][0]}` 和 `{old['goldRefs'][1]}`。
- [benchmark-v3](../competition/daily-ai/benchmark_v3/questions60.json) 的 `{new['caseId']}` 原题为“{new['question']}”\n  [金标](../competition/daily-ai/benchmark_v3/gold.json)为 `{_compact(new['goldValues'])}`，依据为 `{new['goldRefs'][0]}` 和 `{new['goldRefs'][1]}`。

| 题号 | 检索臂 | 全套正确数 | 单题答案 | 单题 refs → 条款 | 单题评分 |
| --- | --- | ---: | --- | --- | --- |
{_citation_row(old, "rag", v2["rag"])}
{_citation_row(old, "graph", v2["graphV1"])}
{_citation_row(new, "bm25", v3["bm25"])}
{_citation_row(new, "graph_v1", v3["graphV1"])}
{_citation_row(new, "adaptive_v2", v3["adaptiveV2"])}

**检索漏项。** 历史题中，BM25（`rag`）排首位的 `B213-015` 在 GraphRAG V1（`graph`）前十条中消失，模型改引 `B213-011`。主终点取 {old['crossTotal']} 道跨文档题，其中仅 V1 答对 {p2['graphWins']} 题，仅 BM25 答对 {p2['graphLosses']} 题，精确双侧 McNemar `p={p2['pTwoSided']:.6f}`。

**引用选错。** 新题中三臂前十条都包含两条金标依据。自适应 V2（`adaptive_v2`）保留 BM25 前六条，仍与 V1（`graph_v1`）一样误引 `B040-025`。主终点取 {new['crossTotal']} 道跨文档题，其中仅自适应 V2 答对 {p3['candidateWins']} 题，仅 BM25 答对 {p3['referenceWins']} 题，精确双侧 McNemar `p={p3['pTwoSided']}`。这组结果未显示图谱优于 BM25，也不能把误引归因于某条扩展边。后续应分开检查候选中是否包含金标条款、回答是否引用了对应条款。

在仓库根目录运行 `python -B competition/innovation/extract_counterexamples.py --verify-doc docs/DESIGN-INNOVATION-REPORT.md` 可离线核对本节。去掉 `--verify-doc` 及其参数可查看完整字段。下列链接对应三份原始回执及其 SHA-256。工作流原句和金标见 [cases100.json](../competition/daily-ai/workflow_ablation_v1/cases100.json) 和 [gold100.json](../competition/daily-ai/workflow_ablation_v1/gold100.json)。

{sources}"""


def verify_markdown(markdown_text: str, extracted: dict | None = None) -> None:
    text = markdown_text.replace("\r\n", "\n")
    sections = re.findall(r"^### 2\.2 [^\n]+\n(.*?)(?=^#{1,3} |\Z)", text, re.M | re.S)
    _require(len(sections) == 1, "Expected one report section 2.2")
    prefix, heading, body = sections[0].partition(EVIDENCE_HEADING)
    _require(heading and prefix.endswith("\n\n") and
             (heading + body).rstrip("\n") == render_evidence(extracted or extract_all()),
             "Section 2.2 evidence differs from the frozen receipts")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--verify-doc", type=Path, help="verify section 2.2 of the specified Markdown report")
    modes.add_argument("--markdown", action="store_true", help="print the evidence subsection")
    args = parser.parse_args(argv)
    data = extract_all()
    if args.verify_doc:
        verify_markdown(args.verify_doc.read_text("utf-8"), data)
        print("PASS section 2.2: 3 workflow cases and GraphRAG comparison across 2 distinct benchmarks")
    elif args.markdown:
        print(render_evidence(data))
    else:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
