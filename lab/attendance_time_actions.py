from attendance_revocation import login,send,tokens,check,ports
import secrets,time,json,urllib.request as http,urllib.error,os,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
for u in ['operations','s003','s002']:login(u)
user='qa'+secrets.token_hex(5);password=secrets.token_urlsafe(22)
status,x=send(0,'operations','auth/issueInvite',{'user':user});assert status==200
check('reserved registration requires bound invitation',send(1,'','auth/register',dict(user=user,password=password))[0]==400)
check('one-time invite consumed',send(1,'','auth/register',dict(user=user,password=password,invite=x['code']))[0]==200)
check('registration replay rejected',send(0,'','auth/register',dict(user=user,password=password,invite=x['code']))[0]==400)
reset=send(0,'operations','auth/issueReset',{'user':user})[1]['code']
check('reset revoked',send(0,'operations','auth/revokeLink',{'user':user})[0]==200 and send(1,'','auth/recover',dict(user=user,password=password,reset=reset))[0]==400)
reset=send(0,'operations','auth/issueReset',{'user':user})[1]['code']
with ThreadPoolExecutor(2) as pool:statuses=list(pool.map(lambda n:send(n,'','auth/recover',dict(user=user,password=password,reset=reset))[0],(0,1)))
check('concurrent reset consumed once',sorted(statuses)==[200,400])
pending=send(0,'s002','auth/prepareAction',dict(id=1,action='cancel'))[1]['code']
check('other identity cannot confirm agent intent',send(1,'s003','cancel?id=1',dict(intent=pending))[0]==400)
check('student confirms agent intent',send(1,'s002','cancel?id=1',dict(intent=pending))[0]==200)
check('consumed agent intent cannot cancel again',send(0,'s002','cancel?id=1',dict(intent=pending))[0]==400)
testcode=secrets.token_urlsafe(32)
r=http.Request('http://127.0.0.1:%d/student-intent.jsp'%ports[0],headers={'Authorization':'Bearer '+tokens['s003']},data=urllib.parse.urlencode({'q':'查一下'+testcode}).encode())
try:http.urlopen(r);raise AssertionError('unexpected model call')
except urllib.error.HTTPError as e:check('model rejects credential-shaped input before inference',e.code==400 and testcode not in e.read().decode())
env=dict(os.environ,CAMPUS_BASE='http://127.0.0.1:%d'%ports[0],CAMPUS_TOKEN=tokens['s003'])
def mcp(method,params):
 msg=json.dumps(dict(jsonrpc='2.0',id=1,method=method,params=params))+'\n'
 out=subprocess.run([sys.executable,'lab/campus_mcp.py'],input=msg,env=env,text=True,capture_output=True,check=True)
 return json.loads(out.stdout)['result']
tools={t['name'] for t in mcp('tools/list',{})['tools']}
check('agent tool list read/draft only for attendance', {k for k in tools if 'attendance' in k}=={'attendance_status','attendance_accommodation_draft'})
check('agent status tool returns no credential','code' not in json.loads(mcp('tools/call',{'name':'attendance_status','arguments':{'event':1}})['content'][0]['text']))
