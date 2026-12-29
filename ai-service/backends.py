import json
import atexit
import os
import threading
from functools import lru_cache

import httpx

DOCS="campus_documents_v1"
FACES="campus_faces_v1"

_UPSTREAM_CLIENTS: list[httpx.Client] = []
_UPSTREAM_LOCK = threading.Lock()


def _new_upstream_client(url: str, timeout: float, api_key: str = "") -> httpx.Client:
    headers = {"Authorization": "Bearer " + api_key} if api_key else {}
    client = httpx.Client(timeout=timeout, headers=headers, trust_env=False)
    with _UPSTREAM_LOCK:
        _UPSTREAM_CLIENTS.append(client)
    return client


@lru_cache(maxsize=8)
def upstream_client(url: str, timeout: float, api_key: str = "") -> httpx.Client:
    # The cache key includes URL, timeout, and credential so test/runtime config
    # changes cannot accidentally reuse a client for another upstream.
    return _new_upstream_client(url, timeout, api_key)


def _close_upstream_clients() -> None:
    with _UPSTREAM_LOCK:
        clients = list(_UPSTREAM_CLIENTS)
        _UPSTREAM_CLIENTS.clear()
    for client in clients:
        try:
            client.close()
        except Exception:
            pass


atexit.register(_close_upstream_clients)

@lru_cache
def qclient():
    return httpx.Client(base_url=os.getenv("QDRANT_URL","http://qdrant:6333"),timeout=30,
                        headers={"api-key":os.environ["QDRANT_KEY"]})

def qcall(method,path,**kwargs):
    response=qclient().request(method,path,**kwargs)
    response.raise_for_status()
    return response.json().get("result")

def collection(name,size):
    path="/collections/"+name
    reply=qclient().get(path)
    if reply.status_code==404:
        created=qclient().put(path,json={
            "vectors":{"size":size,"distance":"Cosine","on_disk":True},
            "on_disk_payload":True,
            "hnsw_config":{"m":16,"ef_construct":128,"on_disk":True},
        })
        if created.status_code!=409: created.raise_for_status()
    elif not reply.is_success:reply.raise_for_status()
    for field in ("owner_uid","scope","doc","ref"):
        qcall("PUT",path+"/index?wait=true",json={"field_name":field,"field_schema":"keyword"})

def filters(owner,scope,**conditions):
    return {"must":[{"key":k,"match":{"value":v}} for k,v in {"owner_uid":owner,"scope":scope,**conditions}.items()]}

def put(name,points):
    qcall("PUT",f"/collections/{name}/points?wait=true",json={"points":points})

def remove(name,where):
    qcall("POST",f"/collections/{name}/points/delete?wait=true",json={"filter":where})

def nearest(name,vector,where,limit):
    return qcall("POST",f"/collections/{name}/points/search",json={
        "vector":vector,"filter":where,"limit":limit,"with_payload":True})

@lru_cache
def encoder():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(os.getenv("EMBED_MODEL","/models/bge-small-zh-v1.5"),device="cpu",local_files_only=True)

@lru_cache
def reranker():
    from sentence_transformers import CrossEncoder
    return CrossEncoder(os.getenv("RERANK_MODEL","/models/bge-reranker-base"),device="cpu",max_length=512,local_files_only=True)

def encode(texts):
    return encoder().encode(texts,normalize_embeddings=True,batch_size=8).tolist()

def generate(system,prompt):
    provider=os.getenv("AI_LLM_PROVIDER","disabled")
    messages=[{"role":"system","content":system},{"role":"user","content":prompt}]
    model=os.environ["AI_LLM_MODEL"]
    if provider=="ollama":
        url=os.environ["AI_LLM_URL"].rstrip("/")+"/api/chat"
        r=upstream_client(url,100).post(url,json={
            "model":model,"messages":messages,"stream":False,"options":{"temperature":0}})
        r.raise_for_status()
        return r.json()["message"]["content"]
    if provider!="openai": raise ValueError("unknown provider")
    url=os.environ["AI_LLM_URL"].rstrip("/")+"/chat/completions"
    key=os.getenv("AI_LLM_KEY","")
    r=upstream_client(url,100,key).post(url,
                 json={"model":model,"messages":messages,"temperature":0,"max_tokens":1100})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]

def dify(question,context,owner):
    import hashlib
    url=os.environ["DIFY_URL"].rstrip("/")+"/workflows/run"
    r=upstream_client(url,120,os.environ["DIFY_KEY"]).post(url,json={
        "inputs":{"question":question,"context":json.dumps(context,ensure_ascii=False)},
        "response_mode":"blocking","user":hashlib.sha256(owner.encode()).hexdigest()})
    r.raise_for_status()
    data=r.json()["data"]
    if data["status"]!="succeeded":raise ValueError("workflow failed")
    return data["outputs"]["answer"]

def generate_stream(system,prompt):
    provider=os.getenv("AI_LLM_PROVIDER","disabled")
    if provider not in ("ollama","openai"):raise ValueError("unknown provider")
    local=provider=="ollama"
    url=os.environ["AI_LLM_URL"].rstrip("/")+("/api/chat" if local else "/chat/completions")
    data={"model":os.environ["AI_LLM_MODEL"],"stream":True,"messages":[{"role":"system","content":system},{"role":"user","content":prompt}]}
    finished=False
    key=os.getenv("AI_LLM_KEY","") if not local else ""
    with upstream_client(url,100,key).stream("POST",url,json=data) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line or (not local and not line.startswith("data:")):continue
            raw=line if local else line[5:].strip()
            if raw=="[DONE]":finished=True;break
            frame=json.loads(raw)
            if frame.get("error"):raise ValueError("upstream stream failed")
            if local:
                content=frame.get("message",{}).get("content","")
                finished=bool(frame.get("done"))
            else:
                choices=frame.get("choices",[])
                content=choices[0].get("delta",{}).get("content","") if choices else ""
                if choices and choices[0].get("finish_reason")=="stop":finished=True
            if content:yield content
            if finished:break
    if not finished:raise ValueError("incomplete upstream stream")
