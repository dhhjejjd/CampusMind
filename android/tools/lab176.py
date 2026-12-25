"""Disposable, loopback-only two-node integration fixture. No demo DB reuse."""
import os,sys,subprocess as sp,tempfile,time,psutil,urllib.request as url,socket,json
from pathlib import Path
root=Path(__file__).resolve().parents[2]
os.chdir(root)
tools=Path(os.environ.get("CAMPUS_ANDROID_TOOLS",str(Path.home()/".campusmind-android-tools")))
tomcat=Path(os.environ.get('CM_TOMCAT','../tomcat/apache-tomcat-10.1.34')).resolve()
h2=Path(os.environ.get('CM_H2',str(Path.home()/'.m2/repository/com/h2database/h2/2.2.224/h2-2.2.224.jar')))
assert h2.exists() and (tomcat/'conf/server.xml').exists()
env={k:v for k,v in os.environ.items() if not k.upper().startswith(('CAMPUS_','AI_','DASHSCOPE','DEEPSEEK','OPENAI','OLLAMA','DIFY','CM_'))}
def pick():
 with socket.socket() as s:
  s.bind(('127.0.0.1',0))
  return str(s.getsockname()[1])
def run(cmd,**kwargs):sp.run(list(map(str,cmd)),check=True,**kwargs)
def start(port,data,extra):
 f=sp.DEVNULL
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
 with tempfile.TemporaryDirectory(prefix='cm176-',ignore_cleanup_errors=True) as d:
  data=Path(d)
  env.update(CAMPUS_SECRET_DIR=d,CAMPUS_ATTENDANCE_ENV='synthetic176')
  try:
   start(first,data,[])
   for child in psutil.Process(children[0].pid).children():
    args=child.cmdline()
    if 'org.h2.tools.Server' in args:db=args[args.index('-tcpPort')+1]
   start(second,data/'secondary',['--second','--shared-h2-port',db])
   vault=data/'private-accounts.json'
   cp=os.pathsep.join(map(str,[data,tools/'json.jar']))
   run(['javac','--release','17','-encoding','UTF-8','-cp',cp,'-d',data,'android/src/Api.java','android/src/PlanApi.java','android/src/TicketAction.java','android/tools/PlanProbe.java'])
   run(['java','-cp',cp,'app.campusmind.mobile.PlanProbe',vault,first,second],env=env)
  finally:
   for p in reversed(children):
    if p.poll()!=None:continue
    parent=psutil.Process(p.pid)
    tree=parent.children(recursive=True)
    for t in reversed(tree+[parent]):
     try:t.terminate()
     except psutil.NoSuchProcess:pass
    psutil.wait_procs(tree+[parent],timeout=6)
if __name__=='__main__':
 first,second,rmi,svc=[pick() for _ in range(4)]
 assert len(set([first,second,rmi,svc]))==4 and not {'18088','18880'}.intersection([first,second,rmi,svc])
 children=[]
 main()
