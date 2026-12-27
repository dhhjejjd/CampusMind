"""Offline same-source comparison. Reads authorized synthetic outputs, never calls a model."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import random
import subprocess
import tempfile
import zipfile

from frozen244 import cases, digest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src/main/java/campus/HelpDiagnosis.java"


def source_hash(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


SHA = source_hash(SOURCE)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def inputs(record, source=SOURCE):
    require(digest() == (ROOT/"lab/frozen244.sha256").read_text().strip(), "changed corpus")
    rows = [{"text": x["text"], "index": i} for i,x in enumerate(cases())]
    if record is None:
        return rows
    require(record["corpus"] == digest() and record["source"] == source_hash(source), "version mismatch")
    require(isinstance(record["model"], str) and record["model"].strip(), "missing model name")
    require(len(record["results"]) == len(rows), "include every failure")
    for row, data in zip(rows, record["results"]):
        require(hashlib.sha256(row["text"].encode()).hexdigest() == data["textHash"], "wrong text order")
        require(data["reply"] is None or isinstance(data["reply"], str), "expected raw reply or null")
        row["reply"] = data["reply"]
        for key in ["ms", "cny"]:
            value = data[key]
            require(type(value) in (int, float) and math.isfinite(value) and value >= 0, "invalid metrics")
    return rows


def replay(rows, source=SOURCE):
    raw = "".join(json.dumps(x, ensure_ascii=False)+"\n" for x in rows)
    war = Path(os.environ.get("CAMPUS_WAR", ROOT / "target/ROOT.war"))
    require(war.is_file() and war.stat().st_size > 0,
            "target/ROOT.war is missing; run mvn -B package or set CAMPUS_WAR to a built WAR")
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(war) as archive:
            for name in archive.namelist():
                if name.startswith(("WEB-INF/classes/", "WEB-INF/lib/")) and not name.endswith("/"):
                    archive.extract(name, tmp)
        cp = os.pathsep.join([".", "WEB-INF/classes", "WEB-INF/lib/*"])
        subprocess.run(["javac", "-proc:none", "-encoding", "UTF-8", "-d", ".", "-cp", cp,
                        str(source), str(ROOT/"lab/Replay246.java")], cwd=tmp, check=True)
        result = subprocess.check_output(["java", "-cp", cp, "campus.Replay246"], cwd=tmp, input=raw.encode())
    outputs = [json.loads(line) for line in result.decode().splitlines()]
    require(len(outputs) == len(rows), "incomplete replay")
    return outputs


def summarize(record, source=SOURCE):
    rows, gold = replay(inputs(record, source), source), cases()
    out = {"source": source_hash(source), "corpus": digest(), "cloud": "pending", "endToEnd": "pending"}
    metrics = {}
    for name in (["legacy","rules"] if record is None else ["legacy","rules", "model", "hybrid"]):
        scores = []
        for expected, prediction in zip(gold, rows):
            choice = prediction[name]
            scores.append("manual" if choice == "other" else "correct" if choice == expected["gold"] else "wrong")
        metrics[name] = scores
        out[name] = {key: scores.count(key) for key in ("correct", "wrong", "manual")}
        out[name]["errors"] = [r["id"] for r, score in zip(gold, scores) if score=="wrong"]
        out[name]["overreach"] = sum(1 for r, score in zip(gold, scores) if r["gold"]=="other" and score=="wrong")
    out["localChanges"] = [r["id"] for r, row in zip(gold, rows) if row["legacy"] != row["rules"]]
    out["byLabel"] = {
        key: {v: sum(r["gold"] == key and score == v for r, score in zip(gold, metrics["rules"]))
              for v in ("correct", "wrong", "manual")}
        for key in sorted({r["gold"] for r in gold})
    }
    if record is not None:
        out["cloud"] = "imported synthetic responses only"
        out["modelName"] = record["model"]
        for name in ["model","hybrid"]:
            used = [data for r, data in zip(rows,record["results"]) if name=="model" or r["used"]]
            out[name].update(calls=len(used), failed=sum(d["reply"] is None for d in used),
                costCNY=sum(d["cny"] for d in used),
                providerP95=sorted(d["ms"] for d in used)[math.ceil(len(used)*.95)-1] if used else None)
        pairs = list(zip(metrics["rules"], metrics["hybrid"]))
        out["losses"] = [r["id"] for r,(a,b) in zip(gold,pairs) if a=="correct" and b!="correct"]
        out["wins"] = [r["id"] for r,(a,b) in zip(gold,pairs) if a!="correct" and b=="correct"]
        for score in ("correct", "wrong"):
            rng = random.Random(244)
            diff = [(b==score)-(a==score) for a,b in pairs]
            by_family = [sum(diff[i:i+2])/2 for i in range(0,120,2)]
            draws = sorted(sum(rng.choices(by_family,k=60))/60 for _ in range(5000))
            out[score+"Delta"] = [sum(diff)/120, draws[124], draws[4874]]
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--responses", type=Path)
    parser.add_argument("--self-test",action="store_true")
    args = parser.parse_args()
    if args.self_test:
        fake = dict(model="failure-fixture",source=SHA,corpus=digest(),results=[
            dict(textHash=hashlib.sha256(x["text"].encode()).hexdigest(),reply=None,ms=0,cny=0) for x in cases()])
        data = summarize(fake)
        require(data["model"]["failed"] == 120 and data["model"]["manual"] == 120, "invented predictions")
        require(data["correctDelta"] == data["wrongDelta"] == [0,0,0] and 0 < data["hybrid"]["calls"] < 120, "gating")
        fake["results"].reverse()
        try:
            inputs(fake)
        except ValueError:
            print("PASS failure-only transport, paired resampling, no duplicate calls, shifted input rejected")
        else:
            raise AssertionError("wrong order accepted")
    else:
        print(json.dumps(summarize(json.loads(args.responses.read_text("utf8")) if args.responses else None)))
