"""Disposable, loopback-only two-node integration fixture. No demo DB reuse."""
import os,sys,subprocess as sp,tempfile,time,psutil,urllib.request as url,socket,json
from pathlib import Path
root=Path(__file__).resolve().parents[2]
os.chdir(root)
tools=Path(os.environ.get("CAMPUS_ANDROID_TOOLS",str(Path.home()/".campusmind-android-tools")))
tomcat=Path(os.environ.get('CM_TOMCAT','../tomcat/apache-tomcat-10.1.34')).resolve()
h2=Path(os.environ.get('CM_H2',str(Path.home()/'.m2/repository/com/h2database/h2/2.2.224/h2-2.2.224.jar')))
python=Path(os.environ.get('CM_LIBRARY_PYTHON','../campus-ai-check/Scripts/python.exe')).resolve()
assert h2.exists() and (tomcat/'conf/server.xml').exists() and python.exists()
log=Path('work/mobile174')
log.mkdir(exist_ok=True,parents=True)
env={k:v for k,v in os.environ.items() if not k.upper().startswith(('CAMPUS_','DEEPSEEK','OPENAI','OLLAMA','DIFY','CM_'))}
env.update(CM_REAL_ROTATION='true' if '--rotations' in sys.argv else 'false',CAMPUS_ATTENDANCE_ENV='synthetic174',CAMPUS_LIBRARY_PYTHON=str(python))
def pick():
 with socket.socket() as s:
  s.bind(('127.0.0.1',0))
  return str(s.getsockname()[1])
def run(cmd,**kwargs):sp.run(list(map(str,cmd)),check=True,**kwargs)
def start(port,data,extra):
 f=open(log/(port+'.local'),'wb')
 proc=sp.Popen([sys.executable,'local_run.py','--tomcat',str(tomcat),'--h2',str(h2),'--port',port,'--rmi-port',rmi,'--rmi-service-port',svc,'--data',str(data),*extra],env=env,stdout=f,stderr=f)
 children.append(proc)
 for _ in range(145):
  if proc.poll()!=None:break
  try:
   with url.urlopen('http://127.0.0.1:'+port+'/api/board',timeout=2) as r:
    if isinstance(json.load(r)['events'],list):
     print('ready',port,flush=True)
     return
  except Exception:time.sleep(.75)
 raise RuntimeError('isolated service startup failed '+port)
def main():
 with tempfile.TemporaryDirectory(prefix='cm174-',ignore_cleanup_errors=True) as d:
  data=Path(d)
  try:
   start(first,data,[])
   for child in psutil.Process(children[0].pid).children():
    args=child.cmdline()
    if 'org.h2.tools.Server' in args:db=args[args.index('-tcpPort')+1]
   start(second,data/'secondary',['--second','--shared-h2-port',db])
   vault=data/'private-accounts.json'
   if '--interactive' in sys.argv:
    print('fixture accepting checks',flush=True)
    for _ in range(1200):
     flag=log/'run174'
     if flag.exists():
      choice=flag.read_text('utf-8-sig').strip()
      flag.unlink()
      if choice=='stop':break
      try:checks(vault,data,choice)
      except Exception as e: print('FAIL',type(e).__name__,flush=True)
     time.sleep(1)
   else:
    if '--rotation-only' in sys.argv:checks(vault,data,'attendance')
    else:
     checks(vault,data,'library')
     checks(vault,data,'attendance')
  finally:
   for p in reversed(children):
    if p.poll()!=None:continue
    parent=psutil.Process(p.pid)
    tree=parent.children(recursive=True)
    for t in reversed(tree+[parent]):
     try:t.terminate()
     except psutil.NoSuchProcess:pass
    psutil.wait_procs(tree+[parent],timeout=6)
def checks(vault,data,choice):
 cp=os.pathsep.join(map(str,[data,tools/'json.jar',tools/'zxing.jar']))
 def j(test,sources,args=(),extra={}):
  run(['javac','--release','17','-encoding','UTF-8','-cp',cp,'-d',data,*['android/src/'+p+'.java' for p in sources],'android/tools/'+test+'.java'])
  run(['java','-cp',cp,'app.campusmind.mobile.'+test,*args],env=dict(env,**extra))
 if choice in ('all','attendance'):
  j('AttendanceProbe',['Api','QrCodec','GateProtocol','PlanApi','TicketAction'],[vault,first,second])
 if choice in ('all','library'):
  student=json.loads(vault.read_text('utf8'))
  j('LibraryProbe',['Api','LibraryApi'],['--isolated'],{'CM_USER':'s001','CM_PASSWORD':student['s001'],'CM_BASE':'http://127.0.0.1:'+first,'CM_SECOND_USER':'s002','CM_SECOND_PASSWORD':student['s002']})
 print('complete',choice,flush=True)
if __name__=='__main__':
 first,second,rmi,svc=[pick() for _ in range(4)]
 children=[]
 main()
