"""Real WAR on a disposable H2 database. Only synthetic notices and users."""
import json
import os
import subprocess
import time
from unittest.mock import patch

import plan_save175 as fixture


def verify(port, vault):
    passwords = json.loads(vault.read_text('utf-8-sig'))
    def token(user):
        return fixture.call(port, '/api/auth/login', form={'user':user,'password':passwords[user]})[1]['token']
    club = token('club')
    text = '数据库实践课，周五下午，16 名学生，两人一组，8 台电脑，需要助教。'
    endpoint = '/api/notice-draft'
    for uid in ('s001','admin','gate'):
        fixture.call(port,endpoint,token(uid),{'text':text,'consent':'1'},(403,))
    fixture.call(port,endpoint,club,{'text':text},(403,))
    fixture.call(port,endpoint,club,{'text':'密码：示例','consent':'1'},(400,))
    fixture.call(port,endpoint,club,{'text':text,'consent':'1'},(503,))
    print('PASS role, consent, sensitive text, unconfigured cloud',flush=True)
    def snapshot():
        state=fixture.call(port,'/api/state',club)[1]
        fixture.require(state['mode']=='本机集成','fixture')
        return {x['id']:x['phase'] for x in state['events']}
    before=snapshot()
    start=int(time.time())+21*86400
    draft={'title':'事务检查','capacity':16,'place':'文理楼','starts':start,'ends':start+3600,
           'deadline':start-3600,'noticePlan':1,'noticeTeam':2,'noticeDevices':6,'noticePerGroup':1}
    for changes in ({},{'noticeTeam':7},{'noticeAssistants':'0'},{'noticeDevices':8,'deadline':1}):
        fixture.call(port,'/api/create',club,{**draft,**changes},(400,))
        fixture.require(snapshot()==before,'failed create must roll back')
    for key in ['title','place','capacity','starts','ends','deadline']:
        params={**draft,'noticeDevices':8}
        del params[key]
        fixture.call(port,'/api/create',club,params,(400,))
        fixture.require(snapshot()==before,'missing fields must not use defaults')
    print('PASS capacity, ranges, expired deadline and missing fields leave no draft',flush=True)
    subprocess.run(['node','lab/notice_ui186.cjs'],timeout=155,check=True,
                   env=dict(os.environ,CAMPUS_FIXTURE_PORT=str(port),CAMPUS_UI_ACCOUNTS=str(vault)))
    after=snapshot()
    ids=after.keys()-before.keys()
    fixture.require(len(ids)==1 and after[next(iter(ids))]=='draft','one draft only')
    items=fixture.call(port,'/compat/canvas?event='+str(next(iter(ids))),club)[1]
    fixture.require({obj['title'] for obj in items['objects']}=={
        '核对分组安排 · 每组最多 2 人','落实电脑 8 台 · 每组一台','确认助教 1 人'},'checklist')
    fixture.require(len(items['history'])==len(items['objects'])==3,'one history per task')
    print('PASS one saved draft and three recorded tasks, no submit or publish',flush=True)


if __name__=='__main__':
    with patch.object(fixture,'checks',verify):
        fixture.isolated()
