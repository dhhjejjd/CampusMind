from attendance_revocation import login,send,tokens,check,ports
import time,urllib.parse,urllib.request,urllib.error,json
for u in ['club','gate','s003']:login(u)
r=send(0,'club','attendance/status',dict(id=1))[1];t=r['serverTime']
send(0,'club','attendance/configure',dict(id=1,revision=r['revision'],register=0,show=t,start=t,stop=t+120,entrance='West',mode='public'))
code=send(0,'gate','attendance/issue',dict(id=1,entrance='West'))[1]['code']
r=urllib.request.Request('http://127.0.0.1:18285/api/attendance/verify',data=urllib.parse.urlencode(dict(id=1,mode='public',entrance='West',code=code)).encode(),headers={'Authorization':'Bearer '+tokens['s003']})
try:urllib.request.urlopen(r);raise AssertionError('foreign environment accepted')
except urllib.error.HTTPError as e:check('shared DB plus distinct environment rejects challenge',e.code==400 and '码已过期或场次' in json.load(e)['error'])
draft=send(0,'s003','auth/prepareAction',dict(id=1,action='join'))[1]['code']
check('agent draft revoked',send(0,'s003','auth/discardAction',dict(intent=draft))[0]==200)
check('other node rejects revoked draft',send(1,'s003','join?id=1',dict(intent=draft))[0]==400)
