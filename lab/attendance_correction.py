"""Requires disposable local seed activity 1. Run after the HTTP suite."""
from attendance_revocation import send,check,login,root,tokens,ports
import time,zipfile,io,urllib.request as http,pathlib
for u in ['club','admin','gate','s001','s002']:login(u)
def op(n,u,action,**d):return send(n,u,'attendance/'+action,dict(id=1,**d))
now=int(time.time());rev=op(0,'club','status')[1]['revision']
check('configure personal mode',op(0,'club','configure',revision=rev,entrance='West',mode='personal',register=0,show=now,start=now,stop=now+600)[0]==200)
for u in ['s001','s002']:check('book '+u,send(0,u,'join?id=1',{})[0]==200)
if time.time()%30>26:time.sleep(4)
code=op(0,'s001','issue',entrance='West')[1]['code']
check('valid personal code accepted by assigned worker on second node',op(1,'gate','verify',mode='personal',entrance='West',code=code)[1]['status']=='accepted')
check('manual checkin requires reason',op(0,'gate','manual',entrance='West',student='s002',reason='')[0]==400)
check('manual checkin accepted',op(0,'gate','manual',entrance='West',student='s002',reason='设备无法使用')[1]['status']=='accepted')
rec=op(1,'admin','lookup',student='s002')[1]['records'][0]
check('manual record contains operator, times and reason',rec['operator_id']=='gate' and rec['reason']=='设备无法使用' and rec['occurred']<=rec['processed'])
d=dict(ticket=rec['ticket_id'],student='s002',processed=rec['processed'],reason='登记对象有误')
check('gate cannot approve correction',op(0,'gate','correct',**d)[0]==403)
check('admin correction committed',op(0,'admin','correct',**d)[1]['status']=='corrected')
check('duplicate correction has no second result',op(1,'admin','correct',**d)[0]==400)
board=send(1,'','board')[1];check('corrected board reconciles',next(e for e in board['events'] if e['id']==1)['arrived']==1)
for role in ['club','admin']:
 check(role+' cannot issue personal credential',op(0,role,'issue',entrance='West')[0]==403)
req=http.Request('http://127.0.0.1:%d/api/export?id=1&purpose=roster'%ports[0],headers={'Authorization':'Bearer '+tokens['club']})
with http.urlopen(req) as r,zipfile.ZipFile(io.BytesIO(r.read())) as z:
 check('all XLSX members omit sampled credential',all(code.encode() not in z.read(n) for n in z.namelist()))
# Allow Tomcat access-log buffer to flush. Check both release nodes.
time.sleep(2)
for base in [root,root.parent/(root.name+'-node2')]:
 logs=list(base.glob('tomcat-*/logs/localhost_access_log*'))
 check(base.name+' access log present without sampled credential',bool(logs) and any(b'attendance' in f.read_bytes() for f in logs) and all(code.encode() not in f.read_bytes() for f in logs))
