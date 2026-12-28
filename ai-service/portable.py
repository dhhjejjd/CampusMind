"""Single-machine document mode. No outbound inference or dependency on Redis."""
import time, re, threading, collections
import content, store
from fastapi import HTTPException

lock=threading.Lock()
budgets=collections.defaultdict(collections.deque)
def limit(uid):
    with lock:
        q=budgets[uid]
        now=time.monotonic()
        while q and q[0]<now-60:q.popleft()
        if len(q)>=30:raise HTTPException(429)
        q.append(now)

def index(job):
    key=tuple(job[k] for k in ('owner','scope','doc','version'))
    with store.db() as c:
        row=c.execute('SELECT ext,body FROM doc WHERE owner=? AND scope=? AND id=? AND version=?',key).fetchone()
    chunks=[]
    if row and row['body']:
        try:
            chunks=list(content.chunks(row['ext'],row['body']))
        except Exception:
            chunks=[]
    with store.db() as c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute('SELECT 1 FROM doc WHERE owner=? AND scope=? AND id=? AND version=?',key).fetchone():
            c.execute('DELETE FROM chunk WHERE owner=? AND scope=? AND doc=?',key[:3])
            for n,item in enumerate(chunks):
                c.execute('INSERT INTO chunk VALUES(?,?,?,?,?,?,?,?)',(*key,store.point_id(*key,n),item['text'],item['location'],item['heading']))
            state='deleted' if not row['body'] else ('ready' if chunks else 'failed')
            c.execute('UPDATE doc SET state=? WHERE owner=? AND scope=? AND id=? AND version=?',(state,*key))
        c.execute('UPDATE job SET sent=2 WHERE id=?',(job['id'],))

def worker(stop):
    while not stop.is_set():
        try:
            with store.db() as c:
                job = c.execute("SELECT * FROM job WHERE sent IN (0,1) AND cleanup_pending=0 "
                                "AND next_attempt<=unixepoch() ORDER BY rowid LIMIT 1").fetchone()
            if job:index(job)
            else:stop.wait(1)
        except Exception:
            stop.wait(3)

def extract(uid,scope,question,doc=None,preview=False):
    with store.db() as c:
        rows=c.execute("""SELECT x.*,n.name FROM chunk x JOIN doc d ON d.owner=x.owner AND d.scope=x.scope AND d.id=x.doc AND d.version=x.version
        LEFT JOIN doc_name n ON n.owner=x.owner AND n.scope=x.scope AND n.id=x.doc
        WHERE x.owner=? AND x.scope=? AND d.state='ready' AND d.body IS NOT NULL AND (? IS NULL OR x.doc=?) ORDER BY x.rowid""",(uid,scope,doc,doc))
        terms=set(re.findall(r'(?=([一-鿿]{2}))',question.lower()))
        terms.discard('')
        terms.update(re.findall('[a-z0-9_]+',question.lower()))
        if not terms:terms=set(content.keywords(question))
        hits=[]
        for row in rows:
            title_text=(' '.join((row['name'] or '',row['heading'] or ''))).lower()
            text=(title_text+' '+(row['text'] or '').lower()).strip()
            score=sum(len(w)+(2 if w in title_text else 0) for w in terms if w in text)
            if preview or score or re.search('概要|总结|概括|提纲',question):
                hits.append((score,dict(document=row['doc'],chunk=row['id'],version=row['version'],location=row['location'],heading=row['name'] or row['heading'],text=row['text'])))
                if preview and len(hits)>=100:break
                if not preview and len(hits)>40:hits=sorted(hits,key=lambda h:-h[0])[:8]
    if not preview:hits=sorted(hits,key=lambda h:-h[0])[:5]
    refs=[dict(d,ref=i) for i,(_,d) in enumerate(hits,1)]
    answer='本地原文检索 · 未调用生成模型\n'+'\n'.join(f"[{r['ref']}] {r['heading']} · {r['location']}\n{r['text'][:280]}" for r in refs) if refs else '当前范围未找到匹配原文，请换用文档中的关键词。'
    return {'answer':answer,'sources':refs}


def document_graph(uid, scope, query):
    """Local structural links only. A section is not an inferred entity."""
    edges = []
    with store.db() as db:
        rows = db.execute("""
            SELECT * FROM (
              SELECT x.doc, x.id, x.location, x.heading, coalesce(n.name,d.id) AS name,
                     row_number() OVER (PARTITION BY x.doc ORDER BY x.rowid) AS ordinal,
                     d.rowid AS added
              FROM chunk x JOIN doc d ON d.owner=x.owner AND d.scope=x.scope
                AND d.id=x.doc AND d.version=x.version
              LEFT JOIN doc_name n ON n.owner=d.owner AND n.scope=d.scope AND n.id=d.id
              WHERE x.owner=? AND x.scope=? AND d.state='ready' AND d.body IS NOT NULL
                AND (?='' OR instr(lower(x.text),lower(?))>0 OR instr(lower(x.heading),lower(?))>0 OR instr(lower(n.name),lower(?))>0)
            ) WHERE ordinal<=6 ORDER BY added DESC,ordinal LIMIT 120
        """, (uid, scope, query, query, query, query))
        for row in rows:
            title = row["heading"] or row["location"] or "正文"
            edges.append(dict(doc=row["doc"], chunk=row["id"], source=row["name"],
                              target=f'第{row["ordinal"]}段 · {title[:60]}', relation="包含"))
    return dict(portable=True, edges=edges, communities=[])
