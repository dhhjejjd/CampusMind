"""Disposable FastAPI upload -> FTS5/BM25 -> llama.cpp CLI. No server or external calls."""
import argparse, pathlib, tempfile, sys, subprocess, re, json
from uuid import uuid4
from unittest.mock import patch
from fastapi.testclient import TestClient
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"ai-service"))
import app, store, knowledge
from content import chunks

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--cli',required=True)
    parser.add_argument('--model',required=True)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp, patch.object(store,'ROOT',pathlib.Path(tmp)):
        app.app.dependency_overrides[app.owner]=lambda uid:uid
        with TestClient(app.app) as client:
            for owner,scope,venue in [('student','course','讲堂群'),('student','other','体育馆'),('peer','course','田径场')]:
                doc=str(uuid4())
                data=('# 验收用模拟活动\n星河阅读会的签到地点是'+venue+'。').encode()
                r=client.put(f'/users/{owner}/scopes/{scope}/documents/{doc}?format=md&expectedVersion=0',content=data)
                r.raise_for_status()
                with store.db() as c:
                    body=c.execute('SELECT body FROM doc WHERE owner=? AND scope=? AND id=?',(owner,scope,doc)).fetchone()[0]
                rows=[dict(row,id=store.point_id(owner,scope,doc,1,i)) for i,row in enumerate(chunks('md',body))]
                knowledge.publish_chunks(owner,scope,doc,1,rows,False,r.json()['job'])
        question="星河阅读会的签到地点是哪里？"
        with store.db() as c:
            ids=store.sparse_search(c,'student','course',question)
            assert len(ids)==1
            row=c.execute("SELECT text,location FROM chunk WHERE owner='student' AND scope='course' AND id=?",(ids[0],)).fetchone()
        assert '讲堂群' in row[0] and '体育馆' not in row[0] and '田径场' not in row[0]
        prompt=f"{knowledge.SYSTEM}只回答地点并在末尾注明 [1]。\n资料 [1] {row[0]}\n问题：{question}"
        path=pathlib.Path(tmp)/'prompt.txt'
        path.write_text(prompt,encoding='utf8')
        result=subprocess.run([args.cli,'-m',args.model,'-f',str(path),'--single-turn','--color','off','--temp','0','-n','48','-c','1024','-t','4','--no-display-prompt','--no-warmup'],capture_output=True,timeout=100)
        if result.returncode:raise RuntimeError(result.stderr.decode(errors='replace')[-400:])
        raw=result.stdout.decode('utf8').replace('\r','')
        # Exclude CLI banner, echoed prompt and speed footer from citation verification.
        answer=raw.rsplit('问题：'+question,1)[-1].split('[ Prompt:')[0].strip()
        assert '资料 [1]' not in answer and 'Loading model' not in answer
        print(json.dumps(dict(model=pathlib.Path(args.model).name,mode='BM25 + CLI',answer=answer,location=row[1]),ensure_ascii=False))
        assert "讲堂群" in answer and re.findall(r"\[(\d+)\]",answer)==['1']
        assert all(word not in answer for word in ('体育馆','田径场','<|im_start|>'))
        print('PASS real local generation and reference on synthetic input (identity dependency overridden, no MQ/vector/graph)')
if __name__=='__main__':main()
