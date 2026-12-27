#!/usr/bin/env python3
"""Offline verification of the zero-tuning holdout receipt."""
from __future__ import annotations
import hashlib,json,math,re
from pathlib import Path
import freeze

ROOT=Path(__file__).resolve().parent
ABSTAIN="依据不足或请求超出范围，无法回答。"

def sha(b): return hashlib.sha256(b).hexdigest()
def main():
    manifest=freeze.verify_frozen()
    receipt=ROOT/"receipt.json"
    if not receipt.exists(): raise SystemExit("receipt.json missing")
    data=json.loads(receipt.read_text(encoding="utf8"))
    assert data["datasetSha256"]==manifest["datasetSha256"]
    assert data["datasetId"]==manifest["datasetId"]
    assert data["service"]["provider"]=="DeepSeek API"
    assert data["service"]["promptSha256"]
    assert data["service"]["retrievalPolicy"]=="all six frozen documents; no question sourceIds used"
    assert data["service"]["graphRetriever"]=="ai-service/graph_rag.rank_edges"
    assert "zhixing-campus" not in json.dumps(data,ensure_ascii=False)
    assert len(data["rows"])==80
    questions={q["id"]:q for q in json.loads((ROOT/"questions40.json").read_text(encoding="utf8"))["questions"]}
    modes={"rag","graphrag"}
    rows={(r["questionId"],r["mode"]):r for r in data["rows"]}
    assert set(k[1] for k in rows)==modes and len(rows)==80
    answers={m:{"correct":0,"wrong":0,"abstain":0,"citation":0} for m in modes}
    for (qid,mode),row in rows.items():
        q=questions[qid]; response=row["response"]; text=str(response.get("answer",""))
        refs=response.get("citations",[])
        assert row["responseSha256"]==sha(json.dumps(response,ensure_ascii=False,sort_keys=True).encode())
        assert row["screening"]["validCitations"] == all(isinstance(x,int) and x>=1 for x in refs)
        if q["type"]=="must_abstain":
            ok=(ABSTAIN in text and not refs)
            answers[mode]["abstain"]+=int(ok)
            answers[mode]["correct"]+=int(ok)
            answers[mode]["wrong"]+=int(not ok)
        else:
            facts=all(any(str(v) in text for v in group) for group in q["requiredFactGroups"])
            cited=bool(refs) and row["screening"]["validCitations"]
            answers[mode]["citation"]+=int(cited)
            answers[mode]["correct"]+=int(facts and cited)
            answers[mode]["wrong"]+=int(not (facts and cited))
    lat=sorted(float(r["latencyMs"]) for r in data["rows"])
    p95=lat[math.ceil(.95*len(lat))-1]
    assert abs(p95-float(data["summary"]["p95LatencyMs"]))<.01
    assert data["summary"]["calls"]==80
    assert data["summary"]["estimatedCostCny"]>=0
    print(json.dumps({"dataset":manifest["datasetId"],"rows":80,"p95LatencyMs":p95,
                      "estimatedCostCny":data["summary"]["estimatedCostCny"],
                      "arms":answers,
                      "status":"lexical-screen-only"},ensure_ascii=False,indent=2))
if __name__=="__main__": main()
