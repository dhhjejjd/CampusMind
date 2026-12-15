"""Real API and browser on a disposable portable database only. No existing accounts."""
from unittest.mock import patch
import contextlib, concurrent.futures, json, os, subprocess, sys
sys.dont_write_bytecode=True
import plan_save175 as lab
from plan_save175 import require,call

def verify(port,vault):
    require(vault.parent.name.startswith('cm175-') and port not in lab.BLOCKED, 'local synthetic fixture only')
    pw=json.loads(vault.read_text('utf8'))
    def login(uid):
        return call(port,'/api/auth/login',form={'user':uid,'password':pw[uid]})[1]['token']
    a,b=login('s001'),login('s002')
    try:
        def read(uid,token):
            return call(port,'/api/auth/card?account='+uid,token)[1]
        def save(fields,status=200):
            return call(port,'/api/auth/profile',a,fields,expected=(status,) if isinstance(status,int) else status)
        before=read('s002',b)
        one=read('s001',a)
        me=call(port,'/api/auth/me',a)[1]
        call(port,'/api/auth/card?account=s001',expected=(401,403))
        call(port,'/api/auth/card?account=s002',a,expected=(403,))
        form=dict(display='初春',revision=one['revision'],account='s001',picture='keep')
        save(dict(form,account='s002'),403)
        save(dict(form,picture='replace',avatar='dGVzdA=='),400)
        for name in [' ', 'a\u202Eb','长'*25]:
            save(dict(form,display=name),400)
        require(read('s001',a)==one,'invalid edit was persisted')
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            codes=list(pool.map(lambda v:save(dict(form,display=v),(200,409))[0],['春日','小溪']))
        require(sorted(codes)==[200,409],'one edit should win')
        after=read('s001',a)
        require(after['revision']==one['revision']+1 and after['name'] in ('春日','小溪'),'inconsistent save')
        save(dict(form,revision=after['revision'],role='admin',personalized=0))
        me2=call(port,'/api/auth/me',a)[1]
        require(me['role']==me2['role'] and me['user']==me2['user'] and me['profile']['personalized']==me2['profile']['personalized'],'unrelated fields changed')
        require(read('s002',b)==before,'other user changed')
        print('PASS independent accounts, empty/bidi/long name, bad photo, concurrent 200/409, fixed identity and consent',flush=True)
        subprocess.run(['node','lab/profile183.cjs'],check=True,timeout=100,env=dict(os.environ,CAMPUS_FIXTURE_PORT=str(port),CAMPUS_UI_ACCOUNTS=str(vault)))
    finally:
        for token in (a,b):
            with contextlib.suppress(Exception):
                call(port,'/api/auth/logout',token,{})
if __name__=='__main__':
    with patch.object(lab,'checks',verify),patch.object(lab,'PLAN','/api/auth/card'):
        lab.isolated()
