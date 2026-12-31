"""SQLite manifest is authoritative for visibility; the durable outbox contains opaque job IDs."""
import collections
import hashlib
import os
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(os.getenv("DATA_DIR", "/data"))
_WAL_LOCK = threading.Lock()
_WAL_SEEN = set()
_AUDIT_BATCH_LIMIT = 64
MAX_INDEX_TRIES = 4
MAX_CLEANUP_TRIES = 12

def _db_path():
    return (ROOT / "manifest.db").resolve()

def _configure_connection(con, ensure_wal=False):
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=15000")
    if ensure_wal:
        con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.execute("PRAGMA secure_delete=ON")

@contextmanager
def db():
    path = _db_path()
    path_key = str(path)
    need_wal = True
    try:
        st = path.stat()
        need_wal = (path_key, st.st_ino, st.st_size > 0) not in _WAL_SEEN
    except OSError:
        need_wal = True
    con = sqlite3.connect(path_key, timeout=30)
    try:
        _configure_connection(con, ensure_wal=need_wal)
        if need_wal:
            try:
                st = path.stat()
                if st.st_size > 0:
                    with _WAL_LOCK:
                        if len(_WAL_SEEN) > 256:
                            _WAL_SEEN.clear()
                        _WAL_SEEN.add((path_key, st.st_ino, True))
            except OSError:
                pass
        with con:
            yield con
    finally:
        con.close()

def init():
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with db() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        c.execute("PRAGMA busy_timeout=15000")
        c.execute("PRAGMA secure_delete=ON")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS file_revision(owner TEXT,scope TEXT,id TEXT,version INTEGER,ext TEXT,body BLOB,PRIMARY KEY(owner,scope,id,version));
        CREATE TABLE IF NOT EXISTS doc(owner TEXT,scope TEXT,id TEXT,version INTEGER,
          state TEXT,ext TEXT,body BLOB,PRIMARY KEY(owner,scope,id));
        CREATE TABLE IF NOT EXISTS doc_name(owner TEXT,scope TEXT,id TEXT,name TEXT NOT NULL,PRIMARY KEY(owner,scope,id));
        CREATE TABLE IF NOT EXISTS job(id TEXT PRIMARY KEY,owner TEXT,scope TEXT,doc TEXT,
          version INTEGER,sent INTEGER DEFAULT 0,tries INTEGER DEFAULT 0,
          next_attempt INTEGER DEFAULT 0,cleanup_pending INTEGER DEFAULT 0,
          cleanup_epoch INTEGER DEFAULT 0,cleanup_tries INTEGER NOT NULL DEFAULT 0);
        CREATE INDEX IF NOT EXISTS pending ON job(sent);
        CREATE TABLE IF NOT EXISTS chunk(owner TEXT,scope TEXT,doc TEXT,version INTEGER,
          id TEXT PRIMARY KEY,text TEXT,location TEXT,heading TEXT);
        CREATE INDEX IF NOT EXISTS tenant ON chunk(owner,scope,doc,version);
        CREATE TABLE IF NOT EXISTS audit(at TEXT DEFAULT CURRENT_TIMESTAMP,actor TEXT,operation TEXT,outcome TEXT);
        CREATE TABLE IF NOT EXISTS face(owner TEXT PRIMARY KEY,ref TEXT);
        CREATE TABLE IF NOT EXISTS doc_meta(owner TEXT,scope TEXT,id TEXT,folder TEXT,favorite INT,tags TEXT,
          PRIMARY KEY(owner,scope,id));
        """)
        # Serialize migrations when the API and its worker start together.
        c.execute("BEGIN IMMEDIATE")
        columns = {r["name"] for r in c.execute("PRAGMA table_info(job)")}
        for name in ("next_attempt", "cleanup_pending", "cleanup_epoch", "cleanup_tries"):
            if name not in columns:
                c.execute(f"ALTER TABLE job ADD COLUMN {name} INTEGER NOT NULL DEFAULT 0")
        columns={r["name"] for r in c.execute("PRAGMA table_info(audit)")}
        for name in ("target","request_id"):
            if name not in columns:
                try:c.execute(f"ALTER TABLE audit ADD COLUMN {name} TEXT DEFAULT ''")
                except sqlite3.OperationalError:
                    if name not in {r["name"] for r in c.execute("PRAGMA table_info(audit)")}:raise

class _AuditRequest:
    __slots__ = ("row", "done", "error")
    def __init__(self, row):
        self.row = row
        self.done = threading.Event()
        self.error = None

def _write_audit_batch(target_path, rows):
    sql = "INSERT INTO audit(actor,operation,outcome,target,request_id) VALUES(?,?,?,?,?)"
    if target_path == str(_db_path()):
        with db() as c:
            c.executemany(sql, rows)
        return
    con = sqlite3.connect(target_path, timeout=30)
    try:
        _configure_connection(con, ensure_wal=False)
        with con:
            con.executemany(sql, rows)
    finally:
        con.close()

class _AuditBatcher:
    def __init__(self):
        self._lock = threading.Lock()
        self._queue = collections.deque()
        self._flushing = False
        self.transactions = 0
        self.rows_written = 0

    def submit(self, target_path, row):
        req = _AuditRequest(row)
        with self._lock:
            self._queue.append((target_path, req))
            if self._flushing:
                is_leader = False
            else:
                self._flushing = True
                is_leader = True
        if not is_leader:
            req.done.wait()
            if req.error is not None:
                raise req.error
            return
        self._drain()
        if req.error is not None:
            raise req.error

    def _drain(self):
        while True:
            batch = []
            with self._lock:
                if not self._queue:
                    self._flushing = False
                    return
                target_path = self._queue[0][0]
                while self._queue and len(batch) < _AUDIT_BATCH_LIMIT and self._queue[0][0] == target_path:
                    batch.append(self._queue.popleft()[1])
            err = None
            try:
                _write_audit_batch(target_path, [item.row for item in batch])
                with self._lock:
                    self.transactions += 1
                    self.rows_written += len(batch)
            except Exception as exc:
                err = exc
            for item in batch:
                item.error = err
                item.done.set()

_AUDIT_BATCHER = _AuditBatcher()

def _pseudonym(value):
    return hashlib.sha256(value.encode()).hexdigest() if value else ""

def audit(owner, operation, outcome, target="", request_id=""):
    row = (_pseudonym(owner), operation, outcome, _pseudonym(target), request_id)
    _AUDIT_BATCHER.submit(str(_db_path()), row)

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
        c.execute("DELETE FROM job WHERE owner=? AND scope=? AND doc=? AND version=? "
                  "AND sent=2 AND cleanup_pending=0", (*key, expected))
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

def due(job, *, dispatched_only=False):
    # Legacy failed jobs can be scheduled, but their old broker deliveries
    # must not bypass the outbox's cleanup budget.
    with db() as c:
        return c.execute("SELECT 1 FROM job WHERE id=? AND next_attempt<=unixepoch() "
                         "AND (sent IN (0,1) OR (? AND sent=2 AND cleanup_pending=1 AND cleanup_tries<?))",
                         (job, not dispatched_only, MAX_CLEANUP_TRIES)).fetchone() is not None


def _queue_cleanup(c, row, *, already_due=False):
    """Reserve one retry in the caller's write transaction. Never reset index tries."""
    attempts = row["cleanup_tries"]
    if attempts >= MAX_CLEANUP_TRIES:
        # Keep the unresolved marker for inspection. Audit and terminal state
        # commit together, so a crash or a duplicate delivery cannot log twice.
        changed = c.execute("UPDATE job SET sent=3 WHERE id=? AND sent<>3", (row["id"],))
        if changed.rowcount:
            c.execute("INSERT INTO audit(actor,operation,outcome,target,request_id) VALUES(?,?,?,?,?)",
                      (_pseudonym(row["owner"]), "cleanup_dead_letter", "failed",
                       _pseudonym(row["doc"]), row["id"]))
        return False
    delay = 0 if already_due else min(3600, 2 << attempts)
    c.execute("UPDATE job SET sent=0,cleanup_tries=cleanup_tries+1,next_attempt=unixepoch()+? "
              "WHERE id=?", (delay, row["id"]))
    return True


def pending_jobs():
    """Reconcile uncompleted cleanups from older workers before publication."""
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        rows = c.execute("SELECT * FROM job WHERE next_attempt<=unixepoch() "
                         "AND (sent=0 OR (sent=2 AND cleanup_pending=1)) ORDER BY rowid LIMIT 16").fetchall()
        return [r["id"] for r in rows if r["sent"] == 0 or _queue_cleanup(c, r, already_due=True)]


def fail_job(job):
    """Only the current published attempt can consume an indexing or cleanup retry."""
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT * FROM job WHERE id=? AND sent IN (0,1) AND next_attempt<=unixepoch()",
                        (job,)).fetchone()
        if not row:
            return
        if row["cleanup_tries"] and row["cleanup_pending"]:
            _queue_cleanup(c, row)
            return
        tries = row["tries"] + 1
        if tries < MAX_INDEX_TRIES:
            c.execute("UPDATE job SET sent=0,tries=?,next_attempt=unixepoch()+? WHERE id=?",
                      (tries, 1 << tries, job))
            return
        c.execute("UPDATE doc SET state='failed' WHERE owner=? AND scope=? AND id=? AND version=? "
                  "AND state IN ('pending','deleting')",
                  (row["owner"], row["scope"], row["doc"], row["version"]))
        c.execute("UPDATE job SET sent=2,tries=? WHERE id=?", (tries, job))
        if row["cleanup_pending"]:
            _queue_cleanup(c, row)

def mark_cleanup(job):
    """Durably remember that a stale job still needs exact-index cleanup."""
    with db() as c:
        c.execute("UPDATE job SET cleanup_pending=1,cleanup_epoch=cleanup_epoch+1 WHERE id=? AND sent<>3", (job,))
        row = c.execute("SELECT cleanup_epoch FROM job WHERE id=? AND sent<>3", (job,)).fetchone()
        return row[0] if row else None

def cleanup_epoch(job):
    with db() as c:
        row = c.execute("SELECT cleanup_pending,cleanup_epoch FROM job WHERE id=?", (job,)).fetchone()
        return (bool(row[0]), row[1]) if row else (False, None)

def clear_cleanup(job, epoch):
    """Clear only the cleanup generation that was actually deleted."""
    with db() as c:
        return c.execute("UPDATE job SET cleanup_pending=0 WHERE id=? AND cleanup_pending=1 "
                         "AND sent<>3 AND cleanup_epoch=?", (job, epoch)).rowcount == 1

def finish_job(job):
    """Delete a completed outbox row only when no newer cleanup is pending."""
    with db() as c:
        deleted = c.execute("DELETE FROM job WHERE id=? AND sent<>3 AND cleanup_pending=0", (job,)).rowcount == 1
        if not deleted:
            row = c.execute("SELECT * FROM job WHERE id=? AND sent IN (0,1) AND next_attempt<=unixepoch() "
                            "AND cleanup_pending=1", (job,)).fetchone()
            if row:
                _queue_cleanup(c, row)
        return deleted
