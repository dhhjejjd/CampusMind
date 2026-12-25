"""Local delivery check. Pass --fresh for a brand new isolated server run."""
import hashlib,os,sys,subprocess as sp,tempfile,zipfile,re
from pathlib import Path
root=Path(__file__).resolve().parents[2]
os.chdir(root)
tools=Path(os.environ.get("CAMPUS_ANDROID_TOOLS",str(Path.home()/".campusmind-android-tools")))
app=Path('android/CampusMind.apk')
runner=Path('android/CampusMind-check.apk')
base=Path('work/mobile174')
if '--apk-only' not in sys.argv:base.mkdir(parents=True,exist_ok=True)
evidence=base/'rotations.log'
def run(*args):
 out=sp.check_output(list(map(str,args)),timeout=90)
 print(out.decode('utf8','replace').strip(),flush=True)
def check():
 with tempfile.TemporaryDirectory() as d:
  cp=os.pathsep.join(map(str,[d,tools/'json.jar',tools/'zxing.jar']))
  files=['android/src/'+n+'.java' for n in ('Api','LibraryApi','QrCodec','TaskNotice','GateProtocol','PlanApi','TicketAction','Today','RoundApi')]
  tests=['QrTest','NoticeProbe','LibraryProbe','Mobile177Probe','TodayProbe','QrProbe','AttendanceProbe','PlanProbe','RoundProbe']
  run('javac','--release','17','-proc:none','-encoding','UTF-8','-d',d,'-cp',cp+os.pathsep+str(tools/'android.jar'),*files,*['android/tools/'+n+'.java' for n in tests])
  for name in tests[:6]:run('java','-cp',cp,'app.campusmind.mobile.'+name)
 run('java','-cp',tools/'apksig.jar','android/tools/VerifyPair.java',app,runner)
 data=sp.check_output([str(tools/'aapt2.exe'),'dump','badging',str(app)]).decode('utf8','replace')
 assert "versionName='0.13'" in data and "versionCode='13'" in data and "minSdkVersion:'26'" in data and "targetSdkVersion:'34'" in data
 assert set(re.findall("uses-permission: name='android.permission.([^']+)'",data))=={'INTERNET','CAMERA','POST_NOTIFICATIONS'}
 for path in [app,runner]:
  with zipfile.ZipFile(path) as z:
   assert z.testzip() is None and not any(x.endswith(('.p12','.jks','.pass','.pem','.env','.key')) for x in z.namelist())
   dex=z.read('classes.dex')
   assert not re.search(rb'sk-[a-zA-Z0-9]{20,}|-----BEGIN (?:RSA |EC )?PRIVATE KEY|[A-Z]:[/\\]Users[/\\]',dex)
   if path==app:
    assert 'assets/ZXing-LICENSE.txt' in z.namelist()
    for name in ['Main','SitePair','ResumeTasks','CameraScan','QrCodec','GateProtocol','EntryPass','TaskNotice','Library','LibraryApi','PlanApi','PlanPage','TicketAction','Today','RoundApi','RoundPage','PeerApi','PeerPage','StudyRoom','HelpApi','HelpCapture','HelpPage']:
     assert ('Lapp/campusmind/mobile/'+name+';').encode() in dex
    assert b'Landroid/webkit/WebView;' not in dex
   else:assert b'Lapp/campusmind/mobile/check/Check;' in dex
  print('PASS',path.name,hashlib.sha256(path.read_bytes()).hexdigest())
 if '--apk-only' in sys.argv:return
 if '--fresh' in sys.argv:
  with (base/'rotation-tmp.log').open('wb') as out:
   sp.run([sys.executable,'-u','android/tools/lab174.py','--rotations'],stdout=out,check=True)
  (base/'rotation-tmp.log').replace(evidence)
 print('Review of isolated lab output')
 text=evidence.read_text('utf-8-sig')
 for label in ['complete library','complete attendance','PASS second student','PASS isolated student','PASS isolated synthetic','PASS pre-open','PASS QR encode/decode','PASS real rotation 1','PASS real rotation 2','PASS real rotation 3','PASS purpose switch','PASS closed rule','PASS create, review']:
  assert label in text,label
 assert 'FAIL' not in text and 'Exception' not in text
 print(text.strip())
 if (root/'lab/regressions/health134.py').exists():run(sys.executable,'lab/regressions/health134.py')
if __name__=='__main__':check()
