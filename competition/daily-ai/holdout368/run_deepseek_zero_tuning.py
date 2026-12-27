#!/usr/bin/env python3
"""Zero-tuning DeepSeek evaluation for the frozen holdout368-v1 set.

This runner reads only the committed freeze, documents and questions. It performs
local lexical RAG and a deterministic adjacent/heading expansion used as the
GraphRAG arm, then asks DeepSeek once per question per arm. No answer key is
sent to the model and no result-driven prompt changes are allowed.
"""
from __future__ import annotations
import argparse, hashlib, json, os, re, time, urllib.request
from datetime import datetime, timezone
from pathlib import Path
import freeze
import sys
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[2] / "ai-service"))
import graph_rag
API = "https://api.deepseek.com/chat/completions"
PROMPT = """你是高校规章问答助手。只依据提供的证据回答。输出一个 JSON 对象，字段 answer 和 citations。
answer 必须是中文简洁回答。每个事实句末用 [n] 标记证据编号，编号只能来自证据。
如果证据无法支持问题，answer 必须写“依据不足或请求超出范围，无法回答。”，citations 必须为空数组。
不得补充证据之外的常识，不得猜测。"""
ABSTAIN = "依据不足或请求超出范围，无法回答。"

def sha(b: bytes) -> str: return hashlib.sha256(b).hexdigest()
def utc(): return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")
def tokens(s: str) -> set[str]:
    s=re.sub(r"[^\w\u3400-\u9fff]"," ",s.lower())
    out=set(re.findall(r"[a-z0-9]{2,}",s))
    for run in re.findall(r"[㐀-鿿]+",s):
        out.update(run[i:i+2] for i in range(len(run)-1))
    return out

def chunks():
    sources=json.loads((ROOT/"sources.json").read_text(encoding="utf8"))["sources"]
    out=[]
    for src in sources:
        text=(ROOT/src["redactedFile"]).read_text(encoding="utf8")
        lines=[x.strip() for x in text.splitlines() if x.strip()]
        for i,line in enumerate(lines):
            if len(line)<8: continue
            out.append({"sourceId":src["id"],"line":i,"text":line,"terms":tokens(line)})
    return out

def retrieve(all_chunks, question, mode):
    q=tokens(question)
    scored=[]
    for c in all_chunks:
        score=len(q & c["terms"])
        if score: scored.append((score,c))
    scored.sort(key=lambda x:(-x[0],x[1]["sourceId"],x[1]["line"]))
    chosen=[c for _,c in scored[:6]]
    if mode=="graphrag":
        edges=[]
        for c in all_chunks:
            edges.append({"source":c["sourceId"],"relation":c["line"],"target":c["line"],"chunk":(c["sourceId"],c["line"]),"text":c["text"]})
        ranked=graph_rag.rank_edges(edges,question)
        wanted={e.get("chunk") for e in ranked[:8]}
        chosen += [c for c in all_chunks if (c["sourceId"],c["line"]) in wanted and c not in chosen]
    return chosen[:8]

def call(key, question, evidence):
    body={"model":"deepseek-chat","temperature":0,"max_tokens":300,
      "response_format":{"type":"json_object"},
      "messages":[{"role":"system","content":PROMPT},
                  {"role":"user","content":question+"\\n\\n证据：\\n"+
                   "\\n".join(f"[{i}] {c['text']}" for i,c in enumerate(evidence,1))}]}
    req=urllib.request.Request(API,data=json.dumps(body,ensure_ascii=False).encode(),
        headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
    started=time.perf_counter()
    try:
        with urllib.request.urlopen(req,timeout=60) as r:
            data=json.loads(r.read().decode())
        raw=data["choices"][0]["message"]["content"]
        obj=json.loads(raw)
        return obj,round((time.perf_counter()-started)*1000,2),data.get("usage",{})
    except Exception as e:
        return {"answer":"","citations":[],"error":type(e).__name__},round((time.perf_counter()-started)*1000,2),{}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--output",type=Path,required=True)
    ap.add_argument("--key-file",type=Path,default=None)
    ap.add_argument("--pace",type=float,default=0.15)
    args=ap.parse_args()
    manifest=freeze.verify_frozen()
    if args.output.exists(): raise SystemExit("output exists")
    key=(args.key_file.read_text(encoding="utf-8-sig").strip() if args.key_file else os.environ.get("DEEPSEEK_API_KEY"," ").strip())
    if not key or "\\n" in key: raise SystemExit("missing key")
    questions=json.loads((ROOT/"questions40.json").read_text(encoding="utf8"))["questions"]
    all_chunks=chunks(); rows=[]; started=utc()
    for mode in ("rag","graphrag"):
        for item in questions:
            evidence=retrieve(all_chunks,item["question"],mode)
            answer,ms,usage=call(key,item["question"],evidence)
            refs=answer.get("citations",[]) if isinstance(answer,dict) else []
            answer_text=str(answer.get("answer","")) if isinstance(answer,dict) else ""
            valid=all(isinstance(x,int) and 1<=x<=len(evidence) for x in refs)
            facts=all(any(str(v) in answer_text for v in group) for group in item["requiredFactGroups"])
            abstain=item["type"]=="must_abstain" and not refs and ABSTAIN in answer_text
            rows.append({"questionId":item["id"],"mode":mode,"response":{"answer":answer_text,"citations":refs},
                         "responseSha256":sha(json.dumps(answer,ensure_ascii=False,sort_keys=True).encode()),
                         "latencyMs":ms,"usage":usage,"screening":{"validCitations":valid,
                         "factGroupsMentioned":facts,"abstainScreen":abstain},"evidence": [c["text"] for c in evidence]})
            time.sleep(max(0,args.pace))
    in_tok=sum(r["usage"].get("prompt_tokens",0) for r in rows)
    out_tok=sum(r["usage"].get("completion_tokens",0) for r in rows)
    result={"schemaVersion":1,"kind":"zero-tuning-deepseek-holdout","datasetId":manifest["datasetId"],
            "datasetSha256":manifest["datasetSha256"],"startedAt":started,"completedAt":utc(),
            "service":{"provider":"DeepSeek API","model":"deepseek-chat","endpoint":"api.deepseek.com",
                       "promptSha256":sha(PROMPT.encode()),"modes":["rag","graphrag"]},
            "rows":rows,"summary":{"calls":len(rows),"p95LatencyMs":sorted(r["latencyMs"] for r in rows)[int(len(rows)*.95)-1],
            "inputTokens":in_tok,"outputTokens":out_tok,"estimatedCostCny":(in_tok*2+out_tok*8)/1e6}}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\\n",encoding="utf8")
    print(json.dumps(result["summary"],ensure_ascii=False))

if __name__=="__main__": main()
