import json,os,time,uuid,urllib.parse as up,urllib.request as ur
from pathlib import Path
from urllib.error import HTTPError
base=os.environ.get('CAMPUS_URL','http://127.0.0.1:18088').rstrip('/')
pw=json.loads(Path(os.environ['CAMPUS_TEST_CREDENTIALS']).read_text('utf-8-sig'))
client=ur.build_opener(ur.ProxyHandler({}));tokens={};checks=[]
def api(endpoint,user='',fields=None,expect=200):
    req=ur.Request(base+'/'+endpoint,up.urlencode(fields).encode() if fields!=None else None,headers={'Authorization':'Bearer '+tokens[user]} if user else {})
    try:
        with client.open(req,timeout=100) as r:code=r.status;data=json.load(r)
    except HTTPError as err:
        code=err.code;raw=err.read()
        try:data=json.loads(raw)
        except ValueError:data={'error':str(raw[:350])}
    if code!=expect:raise RuntimeError((endpoint,code,data.get('error','unexpected')))
    return data
def ck(name,result):
    if not result:raise AssertionError(name)
    checks.append(name)
