"""A disposable H2 fixture is backdated, without altering server or host time."""
from attendance_revocation import login,send,check
import sys,secrets,hashlib,subprocess,time
dbport=int(sys.argv[4])
def expire(code):
    digest=hashlib.sha256(code.encode()).hexdigest()
    jdbc=f'jdbc:h2:tcp://127.0.0.1:{dbport}/./campus;MODE=MySQL;DATABASE_TO_LOWER=TRUE'
    r=subprocess.run([sys.argv[5],'-cp','../h2.jar','org.h2.tools.Shell','-url',jdbc,'-user','sa','-password','','-sql',f"UPDATE campus_time_action SET expires=1 WHERE digest='{digest}'"],capture_output=True,check=True)
    assert b'1' in r.stdout
for u in ['operations','s003']:login(u)
user='qa'+secrets.token_hex(6);pw=secrets.token_urlsafe(22)
x=send(0,'operations','auth/issueInvite',dict(user=user))[1]['code'];expire(x)
check('expired invite rejected server-side',send(1,'','auth/register',dict(user=user,password=pw,invite=x))[0]==400)
x=send(0,'operations','auth/issueReset',dict(user='s003'))[1]['code'];expire(x)
check('expired password reset rejected server-side',send(1,'','auth/recover',dict(user='s003',password=pw,reset=x))[0]==400)
x=send(0,'s003','auth/prepareAction',dict(id=1,action='join'))[1]['code'];expire(x)
check('stale agent confirmation rejected server-side',send(1,'s003','join?id=1',dict(intent=x))[0]==400)
