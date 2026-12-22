"""Development replay only. Preserve the first-pass scores."""
import json
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
import infer
from score import check, predict, expected

OUT = ROOT / ".private"
OLD = '"after":null'
NEW = '"after":null,"weekday":null'
DESCRIPTION = "weekday为周一至周日之一，不限用null。"


def batches():
    original = json.loads((ROOT.parent/"report.json").read_bytes())
    hashes = {r["batch"]:r["request_sha256"] for r in original["batches"]}
    jobs = []
    seen = set()
    for name, group, body in infer.jobs():
        if name.startswith("context"):
            check(infer.digest(body)==hashes[name])
            data = json.loads(body)
            system,user = data["messages"]
            check(system["content"].count(OLD)==2)
            system["content"] = system["content"].replace(OLD,NEW)+DESCRIPTION
            check(len(group)==10 and json.loads(user["content"])==[{"turns":x["turns"]} for x in group])
            check(all(x["task"]=="context" for x in group))
            seen.update(x["id"] for x in group)
            jobs.append((name,group,infer.dumps(data).encode()))
    check(len(seen)==100 and len(jobs)==10)
    return jobs


if __name__=="__main__" and sys.argv[1:]==["--paid-context-only"]:
    jobs=batches()
    infer.OUT=OUT
    infer.KEY=(Path.home()/".zhixing-campus/key-deepseek").read_text(encoding="utf-8-sig").strip()
    check(bool(infer.KEY))
    OUT.mkdir()
    (OUT/"locked.json").write_text(infer.dumps({n:infer.digest(b) for n,_,b in jobs}),encoding="utf8")
    if "error" not in infer.run(jobs[0]):
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(infer.run,jobs[1:]))
