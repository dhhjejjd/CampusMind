from pathlib import Path
import os,subprocess as sp,zipfile,hashlib,secrets,shutil
base=Path(__file__).resolve().parent
os.chdir(base)
tools=Path(os.environ.get('CAMPUS_ANDROID_TOOLS','D:/CampusMindTools'))
os.environ['PATH']=os.environ.get('JAVA_HOME','D:/soft')+'/bin'+os.pathsep+os.environ['PATH']
def run(*cmd):sp.run(list(map(str,cmd)),check=True)
out=tools/'work'
out.mkdir(exist_ok=True)
import tempfile
c=Path(tempfile.mkdtemp(dir=out))
c.mkdir(exist_ok=True)
lib=tools/'android.jar'
qr=tools/'zxing.jar'
if not qr.is_file() or hashlib.sha256(qr.read_bytes()).hexdigest()!='8d8064c1636fdaef7189dd9055c7d59950a8940a12f2293956446ec3c109fd82':
 raise SystemExit('Run python tools/bootstrap.py to verify the ZXing dependency')
run('javac','--release', '17','-proc:none','-encoding','UTF-8','-cp',os.pathsep.join(map(str,[lib,qr])),'-d',c,*Path('src').glob('*.java'))
run('java','-cp',tools/'r8.jar','com.android.tools.r8.D8','--min-api','26','--lib',lib,'--output',out,qr,*(c/'app').rglob('*.class'))
run(tools/'aapt2.exe','compile','--dir','res','-o',out/'res.zip')
unsigned=out/'unsigned.apk'
run(tools/'aapt2.exe','link','-o',unsigned,'-I',lib,'--manifest','AndroidManifest.xml',out/'res.zip')
with zipfile.ZipFile(unsigned,'a') as z:
 z.write('ZXing-LICENSE.txt','assets/ZXing-LICENSE.txt')
 z.write(out/'classes.dex','classes.dex',zipfile.ZIP_DEFLATED)
key=tools/'demo.p12'
if not key.exists():
 os.environ['CM_BUILD_PASS']=secrets.token_hex(32)
 run('keytool','-genkeypair','-keystore',key,'-alias','demo','-storepass:env','CM_BUILD_PASS','-keyalg','RSA','-keysize','2048','-validity','1500','-dname','CN=CampusMind Demo')
 (tools/'demo.pass').write_text(os.environ['CM_BUILD_PASS'])
else:os.environ['CM_BUILD_PASS']=(tools/'demo.pass').read_text()
run('java','-cp',tools/'apksig.jar','tools/Sign.java',key,unsigned,'CampusMind.apk')
print(hashlib.sha256(Path('CampusMind.apk').read_bytes()).hexdigest())
