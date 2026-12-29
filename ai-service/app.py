import asyncio
import os
import re
import threading
import time
from typing import Literal
from uuid import UUID, uuid4

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from starlette.concurrency import run_in_threadpool

import store
import face_handlers
from app_runtime import (
    LOGGER, body, fetch_identity, identity_urls, inference_slot, lifespan, log_failure,
    require_gateway_token, require_internal, scope_name,
)
from policy_guard import (
    LeaveSlots, PolicyGuardRequest, ScholarshipSlots, _check_policy,
    _guard_result, _unique_fields,
)

app=FastAPI(title="CampusMind AI Service",lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
latency=Histogram("campus_ai_request_seconds","HTTP service latency",["operation"])
calls=Counter("campus_ai_requests","HTTP results",["operation","status"])
PORTABLE=os.getenv("CAMPUS_LIBRARY_MODE")=="portable"


async def get_redis(request: Request):
    state = request.app.state
    if state.redis_client is None:
        from redis.asyncio import Redis
        state.redis_client = Redis.from_url(
            os.getenv("CAMPUS_REDIS", "redis://redis:6379"), socket_timeout=3
        )
    return state.redis_client


async def owner(request: Request, uid: str):
    token = request.headers.get("Authorization", "")
    if not token.startswith("Bearer ") or len(token) > 4096:
        raise HTTPException(401)
    response = await fetch_identity(request.app.state.identity_client, token)
    if response.status_code in (401, 403):
        raise HTTPException(401)
    response.raise_for_status()
    actual = response.json()["user"]
    request.state.uid = actual
    if actual != uid:
        raise HTTPException(403)
    if request.method not in ("GET", "HEAD"):
        if PORTABLE:
            import portable
            portable.limit(actual)
            return actual
        import hashlib
        bucket = "ai-budget:" + hashlib.sha256(actual.encode()).hexdigest()
        redis = await get_redis(request)
        count = await redis.eval(
            "local n=redis.call('incr',KEYS[1]); if n==1 then redis.call('expire',KEYS[1],60) end; return n",
            1, bucket,
        )
        if count > 30:
            raise HTTPException(429, "request budget exceeded")
    return actual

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

@app.get("/metrics",dependencies=[Depends(require_internal)])
def metrics():return Response(generate_latest(),media_type=CONTENT_TYPE_LATEST)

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
    return await face_handlers.extract_text(request, ocr_slots, body, run_in_threadpool)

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
    return await face_handlers.action(
        action, request, uid, body, inference_slot, run_in_threadpool
    )

@app.get(DOC+"/content")
def download(doc:UUID,uid=Depends(owner),scope=Depends(scope_name)):
    with store.db() as c:
        row=c.execute("SELECT ext,body FROM doc WHERE owner=? AND scope=? AND id=? AND body IS NOT NULL",(uid,scope,str(doc))).fetchone()
    if not row:raise HTTPException(404)
    return Response(bytes(row["body"]),media_type="application/octet-stream",
                    headers={"Content-Disposition":f'attachment; filename="{doc}.{row["ext"]}"'})

@app.post("/internal/face-check",dependencies=[Depends(require_gateway_token)])
async def login_face(request:Request):
    return await face_handlers.login_check(
        request, body, get_redis, inference_slot, run_in_threadpool
    )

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
