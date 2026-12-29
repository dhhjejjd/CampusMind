import hmac
import ipaddress
import logging
import os
import re
import threading
import traceback
from contextlib import asynccontextmanager, contextmanager

import httpx
from fastapi import HTTPException, Request
from starlette.concurrency import run_in_threadpool

import store

PORTABLE=os.getenv("CAMPUS_LIBRARY_MODE")=="portable"
LOGGER=logging.getLogger("campus.ai")
_HTTP_METHODS={"GET","HEAD","POST","PUT","PATCH","DELETE","OPTIONS"}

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
