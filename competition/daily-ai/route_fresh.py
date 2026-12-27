"""Opt-in rerun on public development inputs. Persist only labels and excerpt offsets."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import argparse
import hashlib
import os
import json
from pathlib import Path
import re
import sys
import textwrap
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lab"))
import replay246 as replay

CORPUS = "02a99011b0921c52020e77a4b3df09e338be45c248feab7af4086e4ec04bfc34"
LABELS = {"boundary", "containment", "travel", "and", "or", "other"}
PROMPT = textwrap.dedent(replay.SOURCE.read_text("utf8").split('String CONTRAST = """\n')[1].split('"""')[0]).rstrip() + "\n"
CACHE = ROOT / "work" / "route-fresh" / hashlib.sha256(PROMPT.encode()).hexdigest()[:16]
# The request asks for the stable chat route. The provider receipt records
# the resolved deployment name separately, so requested and returned names are
# intentionally not conflated.
MODEL = "deepseek-chat"
RETURNED_MODEL = "deepseek-flash"
RECEIPT = Path(__file__).with_name("routing_development.json")
ROWS_SHA = "7902cd546cefc9981248248509ba46e2f47fcb646bf76dafd7f41fa1cdfafbd7"


def canonical(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def strict_object(fields):
    result = dict(fields)
    replay.require(len(result) == len(fields), "duplicate JSON key")
    return result


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def call(client, case):
    import httpx
    path = CACHE / (case["id"] + ".json")
    if path.exists():
        return json.loads(path.read_text("utf8"))
    start = time.monotonic()
    row = dict(id=case["id"], textHash=sha(case["text"]), promptHash=sha(PROMPT),
               utc=datetime.now(timezone.utc).isoformat(), inputTokens=0, outputTokens=0)
    try:
        r = client.post("https://api.deepseek.com/chat/completions", json={
            "model": MODEL, "temperature": 0, "max_tokens": 240, "thinking": {"type":"disabled"},
            "response_format":{"type":"json_object"},
            "messages":[{"role":"system","content":PROMPT},{"role":"user","content":case["text"]}]})
        row["status"] = r.status_code
        r.raise_for_status()
        data = r.json()
        row.update(inputTokens=data["usage"]["prompt_tokens"], outputTokens=data["usage"]["completion_tokens"],
                   model=data["model"])
        if not re.fullmatch(r"deepseek[-.a-zA-Z0-9]+", row["model"]):
            del row["model"]
            raise ValueError()
        raw = data["choices"][0]["message"]["content"]
        row["responseHash"] = sha(raw)
        obj = json.loads(raw, object_pairs_hook=strict_object)
        if set(obj) != {"first","second","evidence","alternative"} or any(obj[k] not in LABELS for k in ("first","second")):
            raise ValueError()
        refs = {}
        for k in ("evidence","alternative"):
            quote = obj[k]
            i = case["text"].find(quote)
            refs[k] = [i, i + len(quote)] if i >= 0 else None
        row.update(first=obj["first"], second=obj["second"], **refs)
    except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError) as error:
        row["error"] = type(error).__name__
    row["ms"] = round((time.monotonic()-start)*1000,2)
    with path.open("x", encoding="utf8") as output:
        output.write(canonical(row))
    return row


def live():
    import httpx
    replay.require(replay.digest()==CORPUS, "public corpus changed")
    cases = replay.cases()
    # Conservative budget at 2/8 CNY per million tokens, 1 token/byte plus protocol.
    bound = sum((len((PROMPT+c["text"]).encode())+256)*2+240*8 for c in cases)/1e6
    replay.require(bound < 2, "estimated budget exceeded")
    CACHE.mkdir(parents=True, exist_ok=True)
    if all((CACHE / (case["id"] + ".json")).is_file() for case in cases):
        return
    key = os.environ["DEEPSEEK_API_KEY"].strip()
    replay.require(bool(key), "missing API key")
    with httpx.Client(timeout=30,trust_env=False,headers={"Authorization":"Bearer "+key}) as client:
        first = call(client,cases[0])
        print(first.get("status"), first.get("error"), first.get("model"),flush=True)
        if not first.get("responseHash"):
            raise SystemExit(1)
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(lambda c:call(client,c),cases[1:]))


def reconstruct(case, row):
    replay.require(row["id"] == case["id"] and row["textHash"] == sha(case["text"])
                   and row["promptHash"] == sha(PROMPT), "input mismatch")
    replay.require(row["status"] == 200 and "error" not in row and row["model"] == RETURNED_MODEL,
                   "unexpected transport, provider or model")
    replay.require(all(type(row[k]) is int and row[k] > 0 for k in ("inputTokens", "outputTokens")),
                   "invalid token usage")
    replay.require(row["first"] in LABELS and row["second"] in LABELS, "invalid label")

    def excerpt(span):
        if span is None:
            # Non-contiguous model quotes cannot be restored. Force the same
            # conservative rejection instead of guessing words or dropping rows.
            return "\x00"
        replay.require(type(span) is list and len(span) == 2 and all(type(v) is int for v in span)
                       and 0 <= span[0] <= span[1] <= len(case["text"]), "invalid span")
        return case["text"][slice(*span)]

    body = canonical(dict(first=row["first"], second=row["second"],
                          evidence=excerpt(row["evidence"]), alternative=excerpt(row["alternative"])))
    if row["evidence"] is not None and row["alternative"] is not None:
        replay.require(sha(body) == row["responseHash"], "reply hash mismatch")
    return dict(textHash=row["textHash"], reply=body, ms=row["ms"],
                cny=(2 * row["inputTokens"] + 8 * row["outputTokens"]) / 1e6)


def measure(rows):
    replay.require(replay.digest() == CORPUS and len(rows) == 120, "invalid public corpus")
    replay.require(sha(canonical([dict(sorted(row.items())) for row in rows])) == ROWS_SHA,
                   "recorded rows changed")
    pairs = list(zip(replay.cases(), rows, strict=True))
    calls = [reconstruct(case, row) for case, row in pairs]
    scores = replay.summarize(dict(model=MODEL, source=replay.SHA, corpus=CORPUS, results=calls))
    errors = [c["id"] for c, r in pairs if r["first"] not in ("other", c["gold"])]
    deferred = sum(r["first"] == "other" for r in rows)
    first = dict(correct=len(rows) - len(errors) - deferred, wrong=len(errors),
                 manual=deferred, errors=errors)
    incomplete = [r["id"] for r in rows if r["evidence"] is None or r["alternative"] is None]
    return dict(first=first, nonContiguous=incomplete,
                **{key: scores[key] for key in ("rules", "model", "hybrid", "correctDelta", "wrongDelta")})


def verify(payload):
    replay.require(payload["kind"] == "synthetic-development-rerun" and payload["modelRequested"] == MODEL
                   and payload["corpus"] == CORPUS and payload["source"] == replay.SHA,
                   "implementation, model or corpus changed")
    scores = measure(payload["rows"])
    replay.require(scores == payload["metrics"], "recorded metrics changed")
    return scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--report", action="store_true", help="also compare every private cache entry")
    mode.add_argument("--live", action="store_true", help="paid collection in a local cache only")
    args = parser.parse_args()
    if args.live:
        live()
    else:
        data = json.loads(RECEIPT.read_text("utf8"), object_pairs_hook=strict_object)
        if args.report:
            cached = [json.loads(p.read_text("utf8"), object_pairs_hook=strict_object)
                      for p in sorted(CACHE.glob("*.json"))]
            replay.require(cached == data["rows"], "local cache differs from public receipt")
        print(json.dumps(verify(data), indent=2, allow_nan=False))
