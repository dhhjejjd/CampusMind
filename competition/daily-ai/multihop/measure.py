"""Synthetic, paired graph expansion experiment. No cloud requests by default."""
import argparse
import hashlib
import json
import math
import statistics
import os
import random
import re
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AI = ROOT.parents[2] / "ai-service"
sys.path.insert(0, str(AI))
os.environ["GRAPH_DENSE_ENCODER"] = "0"
import content
import graph_rag
import knowledge

ARCHIVE = ROOT / "run.jsonl"
RECEIPT_SHA = "892a46ff2a71266233f90f5cbf5b13ba2d07c49f6727c33fa97ff4588eb4f181"
PROTOCOL_SHA = "5127410738aa087b33987651489c2c6ac6dca46a46ca25e786d30dc97cbb9bbd"
SNAPSHOTS = {
    name: ROOT / "archive" / name
    for name in ("knowledge.py", "graph_rag.py", "content.py")
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fixture():
    topics = "木刻 摄影 陶艺 扎染 编曲 印刷 剪辑 布展 装帧 摄像 雕塑 版画".split()
    groups = "青芽 日晷 泉眼 秋叶 星火 山雀 育苗 新舟 飞鱼 萤灯 奔马 林海".split()
    kits = "柳叶 方格 晴空 风车 砂岩 麦田 向阳 靛蓝 玉石 棉花 行星 松果".split()
    facts, cases = [], []
    for i, (topic, group, kit) in enumerate(zip(topics, groups, kits)):
        event, team, box = topic + "工坊", group + "组", kit + "箱"
        facts.extend([f"{event}的负责团队是{team}。", f"{team}的工具包是{box}。",
                      f"{box}的归还点是储物柜{(i * 7) % 12 + 21}号。"])
        prompts = [f"{event}的负责团队是谁？", f"{event}的负责团队使用什么工具包？",
                   f"{event}的负责团队使用的工具包应送到哪个归还点？",
                   f"{event}的负责团队使用的工具包的归还截止时间是什么？"]
        for hops in ([1, 3, 0] if i < 6 else [2, 3]):
            cases.append(dict(question=prompts[(hops - 1) % 4], hops=hops,
                              gold=facts[3*i:3*i+hops]))
    rng = random.Random(90211)
    rng.shuffle(facts)
    rng.shuffle(cases)
    for case in cases:
        case["gold"] = [facts.index(f) for f in case["gold"]]
    return facts, cases


def retrieve(facts, question):
    tokens = content.keywords
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute("CREATE VIRTUAL TABLE docs USING fts5(body)")
        conn.executemany("INSERT INTO docs VALUES (?)", [(" ".join(tokens(f)),) for f in facts])
        sparse = [i-1 for i, in conn.execute(
            "SELECT rowid FROM docs WHERE docs MATCH ? ORDER BY rank,rowid LIMIT 32",
            (" OR ".join(dict.fromkeys(tokens(question))),))]
    finally:
        conn.close()
    vector = graph_rag.semantic_vector
    q = vector(question)
    hashed = sorted(range(len(facts)), key=lambda i: -graph_rag.cosine_similarity(
        q, vector(facts[i])))[:32]
    base = content.rrf(sparse, hashed)
    edges = []
    for i, fact in enumerate(facts):
        a, r, b = re.fullmatch(r"(.+?)的(.+?)是(.+?)。", fact).groups()
        edges.append(dict(source=a, relation=r, target=b, idx=i))
    frontier = {e["source"] for e in edges if e["source"] in question}
    expanded = []
    for _ in range(3):
        layer = graph_rag.rank_edges([e for e in edges if e["source"] in frontier], question)
        expanded.extend(e["idx"] for e in layer)
        frontier = {e["target"] for e in layer}
    return {"rag": base[:6], "graph": list(dict.fromkeys(expanded + base))[:6]}


def request(question, sources):
    system = knowledge.SYSTEM + "需要完整的关系链。按推理顺序逐行照录每条相关原句，句末紧跟编号，不解释。缺一环也须拒答。"
    prompt = question + "\n" + "\n".join(f"[{i}] {s}" for i, s in enumerate(sources, 1))
    return dict(model="deepseek-chat", thinking={"type": "disabled"}, temperature=0,
                max_tokens=192, messages=[dict(role="system", content=system),
                                         dict(role="user", content=prompt)])


def judge(raw, selected, facts, gold):
    sources = [dict(ref=j, chunk=i, text=facts[i]) for j, i in enumerate(selected, 1)]
    try:
        verified = knowledge.verify_answer(raw, sources)
    except ValueError:
        return "invalid_citations", []
    cited = [s["chunk"] for s in verified["sources"]]
    if verified.get("abstained"):
        ok = not gold and not cited and raw == verified["answer"] == knowledge.ABSTENTION_MESSAGE
        return ("correct" if ok else "missed"), cited
    if not gold:
        return "false_answer", cited
    # Enforce the requested order, exact text, local reference and no added claims.
    if set(cited) != set(gold):
        return "wrong_chain", cited
    expected = "\n".join(f"{facts[i]}[{selected.index(i)+1}]" for i in gold)
    if raw != expected:
        return "wrong_chain", cited
    return "correct", cited


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True).encode()


def prepare():
    facts, cases = fixture()
    jobs = []
    for i, case in enumerate(cases):
        selected = retrieve(facts, case["question"])
        for arm in (["graph", "rag"] if i % 2 else ["rag", "graph"]):
            ids = selected[arm]
            payload = request(case["question"], [facts[j] for j in ids])
            jobs.append((dict(case=i, arm=arm, selected=ids, prompt_sha=sha(encode(payload))), payload))
    cap = sum((len(encode(p)) + 512)*4 + p["max_tokens"]*16 for _, p in jobs)
    if cap > 2_000_000:
        raise ValueError("Budget exceeded")
    return facts, cases, jobs, cap


def live(jobs, cap, output):
    import httpx
    require(sha(encode([fixture(), [j for j, _ in jobs]])) == PROTOCOL_SHA, "protocol drift")
    key = os.environ["DEEPSEEK_API_KEY"].strip()
    require(bool(key), "missing API key")
    meta = dict(reserved_micro_cny=cap, utc=datetime.now(timezone.utc).isoformat(),
                hashes={p.name: sha(p.read_bytes()) for p in [
                    Path(__file__), AI/"knowledge.py", AI/"graph_rag.py", AI/"content.py"]},
                protocol=sha(encode([fixture(), [j for j, _ in jobs]])))
    def call(job):
        identifiers, payload = job
        row = dict(identifiers)
        start = time.monotonic()
        try:
            resp = client.post("https://api.deepseek.com/chat/completions", json=payload)
            row["status"] = resp.status_code
            resp.raise_for_status()
            data = resp.json()
            raw = data["choices"][0]["message"]["content"]
            row.update(model=data["model"], prompt_tokens=data["usage"]["prompt_tokens"],
                       output_tokens=data["usage"]["completion_tokens"],
                       text=raw, response_sha=sha(raw.encode()))
        except Exception as exc:
            row["error"] = type(exc).__name__
        row["ms"] = round((time.monotonic()-start)*1000)
        return row

    with output.open("x", encoding="utf-8", newline="\n") as out, httpx.Client(
            timeout=55, trust_env=False, follow_redirects=False, headers={"Authorization": "Bearer "+key}) as client:
        print(encode(meta).decode(), file=out, flush=True)
        with ThreadPoolExecutor(max_workers=5) as pool:
            for result in pool.map(call, jobs):
                print(encode(result).decode(), file=out, flush=True)


def verify_inputs(meta, rows, facts, cases, jobs, cap):
    require(meta["protocol"] == PROTOCOL_SHA == sha(encode([(facts, cases), [j for j, _ in jobs]])),
            "question, retrieval or prompt drift")
    require(len(rows) == len(jobs) == 60 and len(cases) == 30 and len(facts) == 36, "incomplete pairs")
    require(meta["reserved_micro_cny"] == cap, "invalid reservation")
    for name in ("knowledge.py", "graph_rag.py", "content.py"):
        # The collection machine used a mix of LF and CRLF line endings.
        candidates = []
        current = AI / name
        if current.is_file():
            candidates.append(current.read_bytes())
        snapshot = SNAPSHOTS.get(name)
        if snapshot and snapshot.is_file():
            candidates.append(snapshot.read_bytes())
        hashes = set()
        for data in candidates:
            lf = data.replace(b"\r\n", b"\n")
            hashes.update((sha(data), sha(lf), sha(lf.replace(b"\n", b"\r\n"))))
        require(meta["hashes"][name] in hashes, "service source drift: " + name)
    for row, (job, payload) in zip(rows, jobs, strict=True):
        require(all(row.get(k) == v for k, v in job.items()) and job["prompt_sha"] == sha(encode(payload)),
                "wrong case, arm, source selection or prompt")
        require(len(row["selected"]) == len(set(row["selected"])) == 6, "invalid context")
        require("error" not in row and row.get("status") == 200 and row.get("model") == "deepseek-flash",
                "invalid or failed response, cannot report complete comparison")
        require(sha(row["text"].encode()) == row["response_sha"], "response hash mismatch")
        require(all(type(row[k]) is int and row[k] >= 0 for k in ("ms", "prompt_tokens", "output_tokens")),
                "invalid timings or usage")


def replay(facts, cases, jobs, cap, path=ARCHIVE):
    raw = path.read_text(encoding="utf8")
    if path == ARCHIVE:
        require(sha(raw.encode()) == RECEIPT_SHA, "archived receipt changed")
    meta, *rows = map(json.loads, raw.splitlines())
    verify_inputs(meta, rows, facts, cases, jobs, cap)
    results = {"rag": {}, "graph": {}}
    summary = {
        "protocol": meta["protocol"],
        "collectorSourceAtCapture": meta["hashes"]["measure.py"],
        "currentScorerMatchesCollectorBytes": meta["hashes"]["measure.py"] == sha(Path(__file__).read_bytes()),
    }
    for row in rows:
        i = row["case"]
        label, _ = judge(row["text"], row["selected"], facts, cases[i]["gold"])
        results[row["arm"]][i] = label
    for arm, labels in results.items():
        selected = [row for row in rows if row["arm"] == arm]
        latency = sorted(r["ms"] for r in selected)
        by_hops = {}
        for hops in range(4):
            group = [labels[i] for i, case in enumerate(cases) if case["hops"] == hops]
            by_hops[str(hops)] = [group.count("correct"), len(group)]
        summary[arm] = {
            "correct": list(labels.values()).count("correct"), "total": len(labels),
            "correctByHops": by_hops,
            "exactChainsAmongAnswerable": sum(by_hops[str(i)][0] for i in (1, 2, 3)),
            "abstainedWhenAnswerable": sum(label == "missed" and bool(cases[i]["gold"])
                                          for i, label in labels.items()),
            "failures": {i: label for i, label in labels.items() if label != "correct"},
            "p50Ms": statistics.median(latency), "p95Ms": latency[math.ceil(.95 * len(latency)) - 1],
            "estimatedCNY": sum(2*r["prompt_tokens"] + 8*r["output_tokens"] for r in selected) / 1e6,
        }
    graph, rag = results["graph"], results["rag"]
    summary["graphWins"] = sum(graph[i] == "correct" and rag[i] != "correct" for i in graph)
    summary["graphLosses"] = sum(graph[i] != "correct" and rag[i] == "correct" for i in graph)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", type=Path, metavar="NEW_FILE",
                        help="paid rerun, requires DEEPSEEK_API_KEY and a new output file")
    args = parser.parse_args()
    facts, cases, jobs, cap = prepare()
    if args.live:
        live(jobs, cap, args.live)
    print(json.dumps(replay(facts, cases, jobs, cap, args.live or ARCHIVE), indent=2))

