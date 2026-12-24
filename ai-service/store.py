"""SQLite manifest is authoritative for visibility; the durable outbox contains opaque job IDs."""
import hashlib
import os
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(os.getenv("DATA_DIR", "/data"))

@contextmanager
def db():
    con = sqlite3.connect(ROOT / "manifest.db", timeout=30)
    con.row_factory = sqlite3.Row
    try:
        with con:
            yield con
    finally:
        con.close()

def init():
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with db() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS file_revision(owner TEXT,scope TEXT,id TEXT,version INTEGER,ext TEXT,body BLOB,PRIMARY KEY(owner,scope,id,version));
        CREATE TABLE IF NOT EXISTS doc(owner TEXT,scope TEXT,id TEXT,version INTEGER,
          state TEXT,ext TEXT,body BLOB,PRIMARY KEY(owner,scope,id));
        CREATE TABLE IF NOT EXISTS doc_name(owner TEXT,scope TEXT,id TEXT,name TEXT NOT NULL,PRIMARY KEY(owner,scope,id));
        CREATE TABLE IF NOT EXISTS doc_meta(owner TEXT,scope TEXT,id TEXT,folder TEXT,favorite INT,tags TEXT,
          PRIMARY KEY(owner,scope,id));
        CREATE TABLE IF NOT EXISTS job(id TEXT PRIMARY KEY,owner TEXT,scope TEXT,doc TEXT,
          version INTEGER,sent INTEGER DEFAULT 0,tries INTEGER DEFAULT 0);
        CREATE INDEX IF NOT EXISTS pending ON job(sent);
        CREATE TABLE IF NOT EXISTS chunk(owner TEXT,scope TEXT,doc TEXT,version INTEGER,
          id TEXT PRIMARY KEY,text TEXT,location TEXT,heading TEXT);
        CREATE INDEX IF NOT EXISTS tenant ON chunk(owner,scope,doc,version);
        CREATE TABLE IF NOT EXISTS audit(at TEXT DEFAULT CURRENT_TIMESTAMP,actor TEXT,operation TEXT,outcome TEXT);
        CREATE TABLE IF NOT EXISTS face(owner TEXT PRIMARY KEY,ref TEXT);
        CREATE TABLE IF NOT EXISTS doc_meta(owner TEXT,scope TEXT,id TEXT,folder TEXT,favorite INT,tags TEXT,
          PRIMARY KEY(owner,scope,id));
        """)
        if not any(r["name"]=="next_attempt" for r in c.execute("PRAGMA table_info(job)")):
            try:c.execute("ALTER TABLE job ADD COLUMN next_attempt INTEGER DEFAULT 0")
            except sqlite3.OperationalError:
                if not any(r["name"]=="next_attempt" for r in c.execute("PRAGMA table_info(job)")):raise
        columns={r["name"] for r in c.execute("PRAGMA table_info(audit)")}
        for name in ("target","request_id"):
            if name not in columns:
                try:c.execute(f"ALTER TABLE audit ADD COLUMN {name} TEXT DEFAULT ''")
                except sqlite3.OperationalError:
                    if name not in {r["name"] for r in c.execute("PRAGMA table_info(audit)")}:raise

def audit(owner, operation, outcome, target="", request_id=""):
    def pseudonym(value):
        return hashlib.sha256(value.encode()).hexdigest() if value else ""
    with db() as c:
        c.execute("INSERT INTO audit(actor,operation,outcome,target,request_id) VALUES(?,?,?,?,?)",
                  (pseudonym(owner),operation,outcome,pseudonym(target),request_id))

class QuotaExceeded(ValueError):pass

class VersionConflict(Exception):pass

def retry(owner,scope,doc,expected):
    # BEGIN IMMEDIATE makes the failed -> pending transition exclusive across workers.
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        key=(owner,scope,doc)
        row=c.execute("SELECT state,version FROM doc WHERE owner=? AND scope=? AND id=? AND body IS NOT NULL",key).fetchone()
        if not row:raise KeyError(doc)
        if row["state"]!="failed" or row["version"]!=expected:raise VersionConflict()
        version=expected+1
        job=str(uuid.uuid4())
        c.execute("UPDATE doc SET version=?,state='pending' WHERE owner=? AND scope=? AND id=?",(version,*key))
        c.execute("DELETE FROM job WHERE owner=? AND scope=? AND doc=? AND sent=2",key)
        c.execute("INSERT INTO job(id,owner,scope,doc,version) VALUES(?,?,?,?,?)",(job,*key,version))
        return {"document":doc,"version":version,"job":job}

def enqueue(owner, scope, doc, ext, body, name=None, expected=None):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        key = (owner, scope, doc)
        old = c.execute("SELECT version,state,ext,body FROM doc WHERE owner=? AND scope=? AND id=?", key).fetchone()
        if expected is not None and ((old["version"] if old else 0)!=expected or (old and old["body"] is None)):
            raise VersionConflict()
        if name and body is not None:
            c.execute("INSERT OR REPLACE INTO doc_name VALUES(?,?,?,?)",(*key,name))
        if body is None:
            c.execute("DELETE FROM doc_name WHERE owner=? AND scope=? AND id=?",key)
        if body is None and not old:
            raise KeyError(doc)
        if old and old["state"]!="failed" and old["ext"]==ext and old["body"]==body:
            job=c.execute("SELECT id FROM job WHERE owner=? AND scope=? AND doc=? AND version=?",(*key,old[0])).fetchone()
            return {"document":doc,"version":old[0],"job":job[0] if job else None}
        if body is None:
            c.execute("DELETE FROM file_revision WHERE owner=? AND scope=? AND id=?",key)
        elif old and old["body"] is not None and old["body"]!=body:
            c.execute("INSERT OR IGNORE INTO file_revision VALUES(?,?,?,?,?,?)",(*key,old["version"],old["ext"],old["body"]))
            c.execute("DELETE FROM file_revision WHERE owner=? AND scope=? AND id=? AND version NOT IN (SELECT version FROM file_revision WHERE owner=? AND scope=? AND id=? ORDER BY version DESC LIMIT 3)",(*key,*key))
        if body is not None:
            used,count=c.execute("SELECT coalesce(sum(length(body)),0),count(body) FROM doc WHERE owner=? AND NOT(scope=? AND id=?)",key).fetchone()
            used+=c.execute("SELECT coalesce(sum(length(body)),0) FROM file_revision WHERE owner=?",(owner,)).fetchone()[0]
            if used+len(body)>64*1024*1024 or count>=256:raise QuotaExceeded()
        table=lexical_table(owner,scope)
        c.execute(f"CREATE VIRTUAL TABLE IF NOT EXISTS {table} USING fts5(id UNINDEXED,doc UNINDEXED,terms)")
        if old:c.execute(f"DELETE FROM {table} WHERE doc=?",(doc,))
        version = old[0]+1 if old else 1
        c.execute("INSERT OR REPLACE INTO doc VALUES(?,?,?,?,?,?,?)",
                  (*key,version,"pending" if body is not None else "deleting",ext,body))
        job = str(uuid.uuid4())
        c.execute("INSERT INTO job(id,owner,scope,doc,version) VALUES(?,?,?,?,?)",(job,*key,version))
        return {"document":doc,"version":version,"job":job}

def ready(owner, scope):
    with db() as c:
        return {r["id"]:r["version"] for r in c.execute(
            "SELECT id,version FROM doc WHERE owner=? AND scope=? AND state='ready'",(owner,scope))}

def point_id(owner, scope, doc, version, ordinal):
    import json
    return str(uuid.uuid5(uuid.NAMESPACE_URL,json.dumps([owner,scope,doc,version,ordinal])))


def lexical_table(owner,scope):
    import json
    digest=hashlib.sha256(json.dumps([owner,scope]).encode()).hexdigest()
    return "fts_"+digest

def sparse_search(c,owner,scope,question):
    from content import keywords
    terms=list(dict.fromkeys(keywords(question)))[:48]
    if not terms:return []
    table=lexical_table(owner,scope)
    expression=" OR ".join('"'+t+'"' for t in terms)
    return [r[0] for r in c.execute(f"SELECT id FROM {table} WHERE {table} MATCH ? ORDER BY bm25({table}) LIMIT 40",(expression,))]

def due(job):
    # Redeliveries must not bypass the retry delay or restart terminal failures.
    with db() as c:
        return c.execute("SELECT 1 FROM job WHERE id=? AND sent<>2 AND next_attempt<=unixepoch()",(job,)).fetchone() is not None
