import asyncio
import hmac
import ipaddress
import logging
import os
import re
import threading
import time
import traceback
from contextlib import asynccontextmanager, contextmanager
from typing import Literal
from uuid import UUID, uuid4

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from starlette.concurrency import run_in_threadpool

import store

@asynccontextmanager
async def lifespan(app):
    store.init()
    # Build the verified, read-only regulation index before accepting traffic so
    # the first Policy Guard request does not pay the JSON/graph cold-load cost.
    try:
        from policy_snapshot import policy_index
        await run_in_threadpool(policy_index)
    except Exception as error:
        # A failed warm-up must not prevent the service from starting. Policy
        # Guard will return its existing fail-safe `unavailable` result later.
        LOGGER.warning("policy index warmup unavailable: %s", type(error).__name__)
    client=httpx.AsyncClient(timeout=4.0,trust_env=False)
    app.state.identity_client=client
    app.state.redis_client=None
    try:
        if PORTABLE:
            import portable
            stop=threading.Event()
            thread=threading.Thread(target=portable.worker,args=(stop,),daemon=True)
            thread.start()
            try:yield
            finally:
                stop.set()
                await run_in_threadpool(thread.join,3)
        else:yield
    finally:
        redis_client=getattr(app.state,"redis_client",None)
        app.state.redis_client=None
        if redis_client is not None:
            aclose=getattr(redis_client,"aclose",None)
            if callable(aclose):
                try:await aclose()
                except Exception:pass
        await client.aclose()

PORTABLE=os.getenv("CAMPUS_LIBRARY_MODE")=="portable"
app=FastAPI(title="CampusMind AI Service",lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
latency=Histogram("campus_ai_request_seconds","HTTP service latency",["operation"])
calls=Counter("campus_ai_requests","HTTP results",["operation","status"])
LOGGER=logging.getLogger("campus.ai")
_HTTP_METHODS={"GET","HEAD","POST","PUT","PATCH","DELETE","OPTIONS"}

inference_slots=threading.BoundedSemaphore(int(os.getenv("AI_CONCURRENCY","2")))

@contextmanager
def inference_slot():
    if not inference_slots.acquire(blocking=False):
        raise HTTPException(429,"inference capacity busy",headers={"Retry-After":"2"})
    try:yield
    finally:inference_slots.release()

def log_failure(request,stage,error):
    def safe(value,limit):
        text="".join(ch if ch.isprintable() and ch not in "\r\n\t" else "?" for ch in str(value))
        return text[:limit]
    frames=[
        f"{os.path.basename(frame.filename) or '<unknown>'}:{frame.lineno}:{frame.name}"
        for frame in traceback.extract_tb(error.__traceback__)[-12:]
    ]
    route=request.scope.get("route")
    LOGGER.error(
        "request failed request_id=%s method=%s route=%s stage=%s exception=%s frames=%s",
        safe(getattr(request.state,"trace_id","unknown"),64),
        safe(request.method if request.method in _HTTP_METHODS else "OTHER",16),
        safe(getattr(route,"path",None) or "unmatched",256),
        safe(stage,32),
        safe(type(error).__name__,128),
        safe(",".join(frames) or "none",2048),
    )

@app.middleware("http")
async def observe(request,call_next):
    trace=str(uuid4())
    request.state.trace_id=trace
    started=time.monotonic()
    try:
        r=await call_next(request)
    except Exception as error:
        log_failure(request,"request",error)
        r=JSONResponse({"detail":"dependency unavailable"},status_code=503)
    op=getattr(request.scope.get("route"),"name","unknown")
    if op=="face_action" and request.path_params.get("action") in {"enroll","verify"}:
        op="face_"+request.path_params["action"]
    if op not in ("health","metrics"):
        calls.labels(op,str(r.status_code)).inc()
        latency.labels(op).observe(time.monotonic()-started)
        await run_in_threadpool(store.audit,getattr(request.state,"uid","anonymous"),op,
            str(r.status_code)+":"+getattr(request.state,"outcome","ok" if r.status_code<400 else "denied" if r.status_code<500 else "unavailable"),
            str(request.path_params.get("uid","")),trace)
    r.headers["X-Request-ID"]=trace
    r.headers["Cache-Control"]="private, no-store"
    return r

@app.get("/health")
def health():
    with store.db() as c:c.execute("SELECT 1").fetchone()
    return {"status":"ok"}

_DEFAULT_IDENTITY_URLS="http://gateway/api/auth/me,http://web1:8080/api/auth/me,http://web2:8080/api/auth/me"
_PRIVATE_NETS=(
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
)

def identity_urls():
    raw=os.getenv("IDENTITY_URLS")
    if raw is None or not raw.strip():
        raw=os.getenv("IDENTITY_URL")
    if raw is None or not raw.strip():
        raw=_DEFAULT_IDENTITY_URLS
    urls=[item.strip() for item in raw.split(",") if item.strip()]
    return urls or [u.strip() for u in _DEFAULT_IDENTITY_URLS.split(",")]

async def fetch_identity(client,token):
    urls=identity_urls()
    last_error=None
    last_response=None
    for url in urls:
        try:
            r=await client.get(url,headers={"Authorization":token})
        except (httpx.TransportError,httpx.TimeoutException) as error:
            last_error=error
            continue
        if r.status_code in (401,403):
            return r
        if r.status_code>=500:
            last_response=r
            continue
        return r
    if last_response is not None:
        return last_response
    raise last_error

async def get_redis(request:Request):
    # One ASGI lifespan owns one client. Construction has no await point,
    # so tasks on the serving loop cannot race during first use.
    state=request.app.state
    if state.redis_client is None:
        from redis.asyncio import Redis
        state.redis_client=Redis.from_url(
            os.getenv("CAMPUS_REDIS","redis://redis:6379"), socket_timeout=3
        )
    return state.redis_client

def require_internal(request:Request):
    token=(os.getenv("INTERNAL_API_TOKEN") or os.getenv("METRICS_TOKEN") or "").strip()
    if token:
        auth=request.headers.get("Authorization","")
        internal=request.headers.get("X-Internal-Token","")
        supplied=internal if internal else auth[7:] if auth.startswith("Bearer ") else ""
        if not supplied:
            raise HTTPException(401,"internal token required")
        if not hmac.compare_digest(supplied.encode("utf-8"),token.encode("utf-8")):
            raise HTTPException(403,"invalid internal token")
        return True
    # Internal endpoints fail closed when operators forget to configure a token.
    # A loopback-only escape hatch is available for disposable local development
    # and tests, but it must be explicitly enabled and never trusts a private
    # Docker/LAN address by default.
    allow_loopback = os.getenv("INTERNAL_API_ALLOW_LOOPBACK", "").strip().lower() in {"1", "true", "yes", "on"}
    if allow_loopback:
        host=(request.client.host if request.client else "") or ""
        if host.lower() in {"localhost", "testclient"}:
            return True
        try:
            ip=ipaddress.ip_address(host)
        except ValueError:
            raise HTTPException(403,"internal endpoint restricted")
        if isinstance(ip,ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
            ip=ip.ipv4_mapped
        if ip.is_loopback:
            return True
    raise HTTPException(503,"internal token not configured")

def require_gateway_token(request: Request):
    """Sensitive gateway calls cannot use the metrics or loopback exceptions."""
    token = os.getenv("INTERNAL_API_TOKEN", "").strip()
    if not token:
        raise HTTPException(503, "internal token not configured")
    supplied = request.headers.getlist("X-Internal-Token")
    if not supplied:
        raise HTTPException(401, "internal token required")
    if len(supplied) != 1 or not hmac.compare_digest(supplied[0].encode(), token.encode()):
        raise HTTPException(403, "invalid internal token")


@app.get("/metrics",dependencies=[Depends(require_internal)])
def metrics():return Response(generate_latest(),media_type=CONTENT_TYPE_LATEST)

async def owner(request:Request,uid:str):
    token=request.headers.get("Authorization","")
    if not token.startswith("Bearer ") or len(token)>4096:raise HTTPException(401)
    r=await fetch_identity(request.app.state.identity_client,token)
    if r.status_code in (401,403):raise HTTPException(401)
    r.raise_for_status()
    actual=r.json()["user"]
    request.state.uid=actual
    if actual!=uid:raise HTTPException(403)
    if request.method not in ("GET","HEAD"):
        if PORTABLE:
            import portable
            portable.limit(actual)
            return actual
        import hashlib
        bucket="ai-budget:"+hashlib.sha256(actual.encode()).hexdigest()
        redis=await get_redis(request)
        count=await redis.eval("local n=redis.call('incr',KEYS[1]); if n==1 then redis.call('expire',KEYS[1],60) end; return n",1,bucket)
        if count>30:raise HTTPException(429,"request budget exceeded")
    return actual

def scope_name(scope:str):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}",scope):raise HTTPException(422,"invalid scope")
    return scope

async def body(request,limit):
    data=bytearray()
    async for piece in request.stream():
        if len(data)+len(piece)>limit:raise HTTPException(413)
        data.extend(piece)
    if not data:raise HTTPException(422,"empty body")
    return bytes(data)

@app.exception_handler(store.VersionConflict)
async def conflict(request,exc):
    return JSONResponse({"detail":"文档状态已变化，请刷新列表后再操作"},status_code=409)

DOC="/users/{uid}/scopes/{scope}/documents/{doc}"
@app.put(DOC,status_code=202)
async def upload(doc:UUID,format:Literal["pdf","doc","docx","xls","xlsx","txt","md"],request:Request,
                 uid=Depends(owner),scope=Depends(scope_name),expectedVersion:int|None=None):
    data=await body(request,8*1024*1024)
    name=request.query_params.get("name","").strip()
    if len(name)>180 or any(ord(ch)<32 for ch in name):raise HTTPException(422,"invalid name")
    try:return await run_in_threadpool(store.enqueue,uid,scope,str(doc),format,data,name,expectedVersion)
    except store.QuotaExceeded:raise HTTPException(413,"document quota exceeded")

@app.delete(DOC,status_code=202)
def delete(doc:UUID,uid=Depends(owner),scope=Depends(scope_name),expectedVersion:int|None=None):
    try:return store.enqueue(uid,scope,str(doc),"",None,expected=expectedVersion)
    except KeyError:raise HTTPException(404)

@app.post(DOC+"/retry",status_code=202)
def retry_index(doc:UUID,expectedVersion:int,uid=Depends(owner),scope=Depends(scope_name)):
    try:return store.retry(uid,scope,str(doc),expectedVersion)
    except KeyError:raise HTTPException(404)

@app.get(DOC)
def status(doc:UUID,uid=Depends(owner),scope=Depends(scope_name)):
    with store.db() as c:r=c.execute("SELECT version,state FROM doc WHERE owner=? AND scope=? AND id=?",(uid,scope,str(doc))).fetchone()
    if not r:raise HTTPException(404)
    return dict(r)

@app.get("/users/{uid}/documents")
def documents(uid=Depends(owner)):
    with store.db() as c:
        return [dict(row,portable=PORTABLE) for row in c.execute("""SELECT d.id,d.scope,d.ext,d.state,d.version,length(d.body)+coalesce((SELECT sum(length(h.body)) FROM file_revision h WHERE h.owner=d.owner AND h.scope=d.scope AND h.id=d.id),0) bytes,
            (SELECT group_concat(h.version) FROM file_revision h WHERE h.owner=d.owner AND h.scope=d.scope AND h.id=d.id) history,m.folder,m.favorite,m.tags,
            coalesce(n.name,d.id || '.' || d.ext) name FROM doc d LEFT JOIN doc_meta m USING(owner,scope,id) LEFT JOIN doc_name n
            ON d.owner=n.owner AND d.scope=n.scope AND d.id=n.id WHERE d.owner=? AND d.body IS NOT NULL ORDER BY d.rowid DESC""",(uid,))]

class RetrievalQuery(BaseModel):
    model_config=ConfigDict(extra="forbid")
    question:str=Field(min_length=1,max_length=1200)
    mode:Literal["rag","local","global","hybrid"]="hybrid"


class PolicyGuardRequest(BaseModel):
    """These are categories computed by Java, never raw OCR or student records."""
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["leave", "eligibility", "space", "todo", "repair"]
    slots: dict[str, object]


class LeaveSlots(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    reason: Literal["illness", "other"]
    exam: bool
    leaveDays: int = Field(ge=1, le=7)


class ScholarshipSlots(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    rankBand: Literal["top10", "top30", "other"]
    exceptionalEvidence: bool


def _unique_fields(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("duplicate fields")
    return data


def _guard_result(status, clauses=(), proof=""):
    return {"status": status, "clauses": list(clauses), "needsProof": bool(proof), "proofReason": proof}


def _find_clause(index, query, title, *conditions):
    """Ranking selects candidates. Only the original text can establish applicability."""
    from datetime import date
    today = date.today()
    for hit in index.search_adaptive_v2(query, limit=8)["evidence"]:
        row = index.clauses.get(hit["clauseId"])
        if not row or any(row.get(k) != hit.get(k) for k in ("docId", "heading", "article", "text")):
            continue
        until = str(row.get("until") or "")
        if until and len(until) == 4:
            until += "-01-01"
        if (row.get("effectiveYear") or 0) > today.year or (until and date.fromisoformat(until) <= today):
            continue
        # Do not infer a proof requirement from an unrelated top-ranked passage.
        snippet = row["text"][:480]
        if len(snippet) < len(row["text"]) and "。" in snippet:
            snippet = snippet[:snippet.rindex("。") + 1]
        if (row["heading"].endswith(title) and row["article"] and
                all(part in snippet for part in conditions)):
            return {"clauseId": row["clauseId"], "title": row["heading"],
                    "article": row["article"], "snippet": snippet}
    return None


def _check_policy(slots):
    # The index contains only the verified public policy snapshot. Never consult
    # personal documents, a user-selected scope, a cloud model or a private graph.
    from policy_snapshot import policy_index
    index = policy_index()
    if isinstance(slots, ScholarshipSlots):
        rule = _find_clause(index, "本专科生国家奖学金申请 学习成绩排名 综合考评成绩排名 证明材料",
                            "本专科生国家奖学金评审办法", "前10%", "前30%", "证明材料须经学校审核盖章确认")
        if not rule:
            return _guard_result("no_match")
        proof = ""
        if slots.rankBand == "top30":
            proof = ("已声明有突出表现材料，请核对学校审核盖章。" if slots.exceptionalEvidence else
                     "前 30% 例外申请须有特别突出的表现，并提交经学校审核盖章的详细证明材料。")
        return _guard_result("matched", [rule], proof)

    if slots.reason == "illness":
        rule = _find_clause(index, "学生因病请假 病假 医院诊断 审批", "学生请假管理办法",
                            "因病请假", "二级甲等以上医院诊断", "病假三天以内，由所在学院辅导员审批",
                            "病假在三天以上至二周以内，经辅导员同意后报学院主管领导审批")
        proof = "病假须经二级甲等以上医院诊断，并经学院审核同意。"
    else:
        rule = _find_clause(index, "学生因事请假 事假 书面申请 证明材料", "学生请假管理办法",
                            "因事请假", "书面申请", "能证明请假理由的材料", "事假三天以内，由所在学院辅导员批准",
                            "事假在三天以上至二周以内，经辅导员同意后报学院主管领导审批")
        proof = "如按事假办理，须提交书面申请并附能证明请假理由的材料。"
    clauses = []
    reasons = []
    if rule:
        clauses.append(rule)
        if slots.leaveDays > 3:
            proof += "超过三天，请经辅导员同意后报学院主管领导审批。"
        else:
            proof += "三天以内请向所在学院辅导员办理。"
        reasons.append(proof)
    if slots.exam:
        defer = _find_clause(index, "学生因病等特殊情况不能参加正常的期末考试 缓考 书面申请 证明材料",
                             "本科生学籍管理规定", "须在考试前提出书面申请并提交相应的证明材料", "方可缓考")
        if defer:
            clauses.append(defer)
            reasons.append("缓考还须在考试前提出书面申请并提交相应证明材料。")
    if not clauses:
        return _guard_result("no_match")
    return _guard_result("matched", clauses, "甲校示例，实际以本校规定为准。" + "".join(reasons))


_POLICY_GUARD_TIMEOUT = 2.0


@app.post("/internal/policy-guard", dependencies=[Depends(require_gateway_token)])
async def policy_guard(request: Request):
    """Bound, internal, read-only lookups. Loss of evidence never grants approval."""
    import json
    if request.query_params:
        raise HTTPException(422, "query parameters not allowed")
    try:
        raw = await asyncio.wait_for(body(request, 1024), timeout=2)
        query = PolicyGuardRequest.model_validate(json.loads(raw, object_pairs_hook=_unique_fields))
        if query.kind == "leave":
            slots = LeaveSlots.model_validate(query.slots)
        elif query.kind == "eligibility":
            slots = ScholarshipSlots.model_validate(query.slots)
        elif query.slots:
            raise ValueError("unexpected slots")
        else:
            return _guard_result("no_match")
    except (ValueError, RecursionError, asyncio.TimeoutError):
        raise HTTPException(422, "invalid policy guard request") from None
    try:
        return await asyncio.wait_for(run_in_threadpool(_check_policy, slots), timeout=_POLICY_GUARD_TIMEOUT)
    except Exception as exc:
        log_failure(request, "policy-guard", exc)
        return _guard_result("unavailable")


class Question(RetrievalQuery):
    workflow:bool=False
    document:UUID|None=None

@app.post("/users/{uid}/scopes/{scope}/retrieve")
def retrieve_sources(q:RetrievalQuery,uid=Depends(owner),scope=Depends(scope_name)):
    """The workflow needs current evidence only, never an answer or a provider prompt."""
    with inference_slot():
        snapshot=store.ready(uid,scope)
        if not snapshot:
            return {"sources":[]}
        if PORTABLE:
            import portable
            data=portable.extract(uid,scope,q.question)
        else:
            import knowledge
            data=knowledge.retrieve(uid,scope,q.question,q.mode)
        sources=data["sources"]
        if snapshot!=store.ready(uid,scope) or any(
            s["document"] not in snapshot or s["version"]!=snapshot[s["document"]] for s in sources
        ):
            raise HTTPException(409,"document changed")
        return {"sources":[{k:s[k] for k in (
            "ref","document","version","chunk","location","heading","text"
        )} for s in sources]}

class TtsRequest(BaseModel):
    model_config=ConfigDict(extra="forbid")
    text:str=Field(min_length=1,max_length=420)

@app.post("/users/{uid}/scopes/{scope}/ask")
def ask(q:Question,uid=Depends(owner),scope=Depends(scope_name)):
    if PORTABLE:
        import portable
        return portable.extract(uid,scope,q.question,str(q.document) if q.document else None)
    import knowledge
    with inference_slot():return knowledge.answer(uid,scope,q.question,q.mode,q.workflow)

@app.post("/users/{uid}/tts")
async def tts(q:TtsRequest,uid=Depends(owner)):
    import tts as voice
    with inference_slot():
        audio=await run_in_threadpool(voice.synthesize,q.text)
    return Response(audio,media_type="audio/wav",headers={"Content-Disposition":"inline","Cache-Control":"private, no-store"})

@app.get("/users/{uid}/scopes/{scope}/graph")
def graph(q:str="",mode:Literal["local","global","hybrid"]="hybrid",uid=Depends(owner),scope=Depends(scope_name)):
    if len(q)>1200:raise HTTPException(422)
    snapshot=store.ready(uid,scope)
    if PORTABLE:
        import portable
        result=portable.document_graph(uid,scope,q)
    else:
        import graph_rag
        result=graph_rag.search(uid,scope,snapshot,q,mode)
    if snapshot!=store.ready(uid,scope):raise HTTPException(409,"document changed")
    nodes={}
    links=[]
    for edge in result["edges"]:
        pair=[]
        for key in ("source","target"):
            label=edge[key]
            ident=store.point_id(uid,scope,edge["doc"],snapshot[edge["doc"]],label)
            nodes[ident]={"id":ident,"label":label,"document":edge["doc"]}
            pair.append(ident)
        links.append({"source":pair[0],"target":pair[1],"label":edge["relation"],"chunk":edge["chunk"]})
    return {**result,"nodes":list(nodes.values()),"links":links}

@app.get("/internal/face-ready",dependencies=[Depends(require_internal)])
def face_ready():
    import face
    return {"ready":face.configured()}

ocr_slots = threading.BoundedSemaphore(2)


@app.post("/internal/extract-text", dependencies=[Depends(require_gateway_token)])
async def extract_text(request: Request):
    """Only raw image bytes enter OCR. The transaction draft is handled by Java."""
    import image_extract
    types = request.headers.getlist("content-type")
    media_type = types[0].split(";", 1)[0].strip().lower() if len(types) == 1 else ""
    if media_type not in image_extract.IMAGE_FORMATS:
        raise HTTPException(400, "unsupported image media type")
    if not ocr_slots.acquire(blocking=False):
        raise HTTPException(503, "OCR busy", headers={"Retry-After": "2"})
    try:
        deadline = time.monotonic() + image_extract.OCR_TIMEOUT
        try:
            data = await asyncio.wait_for(body(request, image_extract.MAX_BYTES), timeout=5)
        except HTTPException:
            raise HTTPException(400, "invalid image size") from None
        except asyncio.TimeoutError:
            raise HTTPException(400, "image upload timed out") from None
        text, engine = await run_in_threadpool(image_extract.extract_text, data, media_type, deadline)
        return {"text": text, "engine": engine}
    except ValueError:
        raise HTTPException(400, "expected a readable image with 2 to 300 characters") from None
    except image_extract.OCRUnavailable:
        raise HTTPException(503, "OCR unavailable") from None
    finally:
        ocr_slots.release()

@app.get("/users/{uid}/face")
def face_status(uid=Depends(owner)):
    import face
    return face.status(uid)

@app.delete("/users/{uid}/face")
def face_delete(uid=Depends(owner)):
    import face
    return face.erase(uid)

@app.post("/users/{uid}/face/{action}")
async def face_action(action:Literal["enroll","verify"],request:Request,uid=Depends(owner)):
    import face
    from PIL import UnidentifiedImageError
    if action=="enroll" and request.headers.get("X-Consent")!="face-enrollment-v1":
        raise HTTPException(422,"explicit enrollment consent required")
    data=await body(request,3*1024*1024)
    try:
        with inference_slot():
            result=await run_in_threadpool(face.enroll if action=="enroll" else face.verify,uid,data)
        request.state.outcome=("consent-v1" if action=="enroll" else "matched" if result["matched"] else "not-matched")
        return result
    except (face.Rejected,UnidentifiedImageError):
        request.state.outcome="rejected"
        raise HTTPException(422,"capture or enrollment rejected")

@app.get(DOC+"/content")
def download(doc:UUID,uid=Depends(owner),scope=Depends(scope_name)):
    with store.db() as c:
        row=c.execute("SELECT ext,body FROM doc WHERE owner=? AND scope=? AND id=? AND body IS NOT NULL",(uid,scope,str(doc))).fetchone()
    if not row:raise HTTPException(404)
    return Response(bytes(row["body"]),media_type="application/octet-stream",
                    headers={"Content-Disposition":f'attachment; filename="{doc}.{row["ext"]}"'})

@app.post("/internal/face-check",dependencies=[Depends(require_gateway_token)])
async def login_face(request:Request):
    import hashlib
    import face
    from PIL import UnidentifiedImageError
    local_ticket=request.headers.get("X-Campus-Face-Ticket")
    if local_ticket is not None:
        import face_ticket
        uid=request.headers.get("X-Campus-Face-User","")
        if not face_ticket.consume_local(uid,local_ticket):raise HTTPException(401)
    else:
        token=request.headers.get("Authorization","")
        if not re.fullmatch(r"Bearer [A-Za-z0-9_-]{43}",token):raise HTTPException(401)
        redis=await get_redis(request)
        uid=await redis.getdel("campus:face-login:"+hashlib.sha256(token[7:].encode()).hexdigest())
        if not uid:raise HTTPException(401)
        uid=uid.decode()
    request.state.uid=uid
    photo=await body(request,3*1024*1024)
    try:
        with inference_slot():result=await run_in_threadpool(face.verify,request.state.uid,photo)
    except (face.Rejected,UnidentifiedImageError):raise HTTPException(422)
    matched=bool(result["matched"])
    request.state.outcome="matched" if matched else "not-matched"
    return {"matched":matched}

@app.post("/users/{uid}/scopes/{scope}/ask/stream")
def stream_answer(q:Question,request:Request,uid=Depends(owner),scope=Depends(scope_name)):
    if PORTABLE:
        import portable,json
        with inference_slot():
            result=portable.extract(uid,scope,q.question,str(q.document) if q.document else None)
        return Response(json.dumps({"type":"done","data":result},ensure_ascii=False)+"\n",media_type="application/x-ndjson")
    import knowledge
    import json
    from fastapi.responses import StreamingResponse
    def event(kind,data,**extra):
        payload={"type":kind,"data":data}
        if extra:payload.update(extra)
        return json.dumps(payload,ensure_ascii=False)+"\n"
    def stream():
        try:
            with inference_slot():
                yield event("status","正在检索当前知识域")
                if q.workflow:
                    yield event("status","正在执行 Dify 工作流")
                    answer=knowledge.answer(uid,scope,q.question,q.mode,True)
                    yield event("done",answer)
                    return
                ctx=knowledge.retrieve(uid,scope,q.question,q.mode)
                if "answer" in ctx:
                    yield event("done",ctx);return
                sources=ctx["sources"]
                valid_ids={int(r["ref"]) for r in sources}
                # Sentence/clause-gated incremental streaming: flush deltas as soon as
                # each cited clause or honest abstention sentence passes grounding &
                # citation validation, preserving low TTFT while never leaking unverified
                # or out-of-range claims.
                text=""
                pending_text=""
                pending_deltas=[]
                for delta in knowledge.be.generate_stream(knowledge.SYSTEM,ctx["prompt"]):
                    if ctx["manifest"]!=store.ready(uid,scope):raise ValueError("index changed")
                    if not delta:continue
                    text+=delta
                    pending_text+=delta
                    pending_deltas.append(delta)
                    if len(text)>32000:raise ValueError("answer too long")
                    inline_refs={int(n) for n in re.findall(r"\[(\d+)\]",pending_text)}
                    if not inline_refs.issubset(valid_ids):
                        raise ValueError("invalid citations")
                    tail_after_close=pending_text.rsplit("]",1)[-1]
                    has_open_bracket="[" in tail_after_close
                    clause_closed=bool(re.search(r"(?:\[\d+\][。！？!?\n；;]*|[。！？!?\n])\s*$",pending_text))
                    if not has_open_bracket and clause_closed and knowledge.verify_streaming_segment(pending_text,sources):
                        for item in pending_deltas:
                            yield event("delta",item)
                        pending_deltas.clear()
                        pending_text=""
                if ctx["manifest"]!=store.ready(uid,scope):
                    raise ValueError("index changed")
                verified=knowledge.verify_answer(text,sources)
                if not verified.get("abstained"):
                    for item in pending_deltas:
                        yield event("delta",item)
                yield event("done",verified)
        except Exception as error:
            log_failure(request,"stream",error)
            yield event("error","回复中断或引用未通过校验，请重试",retract=True)
    return StreamingResponse(stream(),media_type="application/x-ndjson",headers={"X-Accel-Buffering":"no","Cache-Control":"private, no-store"})

@app.get(DOC+"/preview")
def preview(doc:UUID,uid=Depends(owner),scope=Depends(scope_name)):
    import portable
    key=str(doc)
    version=store.ready(uid,scope).get(key)
    if version is None:
        raise HTTPException(404,"资料不可用")
    result=portable.extract(uid,scope,"",key,True)
    if not result["sources"] or store.ready(uid,scope).get(key)!=version or any(
            item["version"]!=version or item["document"]!=key for item in result["sources"]):
        raise HTTPException(404,"资料不可用")
    return result

class Edit(BaseModel):
    model_config=ConfigDict(extra="forbid")
    action:Literal["edit","trash","restore","history"]
    previous:int=0
    version:int=Field(ge=1)
    name:str=Field(default="",max_length=180)
    folder:str=Field(default="",max_length=100)
    favorite:bool=False
    tags:str=Field(default="",max_length=120)

@app.post(DOC+"/edit")
def edit(doc:UUID,edit:Edit,uid=Depends(owner),scope=Depends(scope_name)):
    key=(uid,scope,str(doc))
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        old=c.execute("SELECT version,state,ext FROM doc WHERE owner=? AND scope=? AND id=? AND body IS NOT NULL",key).fetchone()
        if not old:raise HTTPException(404)
        if old['version']!=edit.version:raise HTTPException(409)
        if edit.action=="history":
            h=c.execute("SELECT body,ext FROM file_revision WHERE owner=? AND scope=? AND id=? AND version=?",(*key,edit.previous)).fetchone()
            if not h:raise HTTPException(404)
            return Response(bytes(h["body"]),media_type="application/octet-stream",headers={"Content-Disposition":f'attachment; filename="{doc}-v{edit.previous}.{h["ext"]}"'})
        if edit.action=="edit":
            name=edit.name.strip()
            if not name.lower().endswith("."+old['ext']) or any(ord(ch)<32 or ch in "/\\" for ch in name):raise HTTPException(422)
            c.execute("INSERT OR REPLACE INTO doc_name VALUES(?,?,?,?)",(*key,name))
            c.execute("INSERT OR REPLACE INTO doc_meta VALUES(?,?,?,?,?,?)",(*key,edit.folder.strip(),int(edit.favorite),edit.tags.strip()))
        else:
            if (edit.action=="restore")!=(old['state']=="trash"):raise HTTPException(409)
            state="trash" if edit.action=="trash" else "pending"
            new_version=edit.version+1
            job_id=str(uuid4())
            c.execute("UPDATE doc SET version=?,state=? WHERE owner=? AND scope=? AND id=?",(new_version,state,*key))
            c.execute("DELETE FROM chunk WHERE owner=? AND scope=? AND doc=?",key)
            if state=="trash":
                table=store.lexical_table(uid,scope)
                if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
                    c.execute(f"DELETE FROM {table} WHERE doc=?",(str(doc),))
                # Portable worker ignores sent=2 so it will not re-ready a trashed document;
                # distributed outbox worker picks up sent=0 and prunes vectors/graph nodes.
                sent=2 if PORTABLE else 0
                c.execute("INSERT INTO job(id,owner,scope,doc,version,sent) VALUES(?,?,?,?,?,?)",(job_id,*key,new_version,sent))
            else:
                c.execute("INSERT INTO job(id,owner,scope,doc,version) VALUES(?,?,?,?,?)",(job_id,*key,new_version))
            return {"ok":True,"version":new_version,"state":state,"job":job_id}
    return {"ok":True}
