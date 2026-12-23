import json,urllib.request,zipfile,hashlib,sys,time
from pathlib import Path
root=Path(__file__).resolve().parents[2]
def get(path):
 with urllib.request.urlopen('http://127.0.0.1:18088/'+path,timeout=3) as r:return r.read()
def verify():
 with zipfile.ZipFile(root/'target/ROOT.war') as z:
  info=dict(line.split('=',1) for line in z.read('WEB-INF/release.properties').decode().splitlines() if '=' in line)
  path='ui-dist/assets/'+info['ui']
  if get('')!=z.read('index.html') or get(path)!=z.read(path):raise ValueError('Unexpected application or outdated build')
  data=json.loads(get('api/board'))
  if not isinstance(data.get('events'),list) or not data.get('updated'):raise ValueError('Invalid board snapshot')
  print(info['build'],info['ui'],'board events',len(data['events']))
for i in range(60 if '--wait' in sys.argv else 1):
 try:verify();break
 except Exception as e:
  print('Waiting:',type(e).__name__,str(e)[:90],flush=True)
  if i==59 or '--wait' not in sys.argv:sys.exit(1)
  time.sleep(2)
