from pathlib import Path
import os,subprocess as sp,zipfile,hashlib,secrets,shutil
base=Path(__file__).resolve().parent
os.chdir(base)
tools=Path(os.environ.get('CAMPUS_ANDROID_TOOLS',str(Path.home()/'.campusmind-android-tools')))
if os.environ.get('JAVA_HOME'):
 os.environ['PATH']=str(Path(os.environ['JAVA_HOME'])/'bin')+os.pathsep+os.environ['PATH']
def run(*cmd):sp.run(list(map(str,cmd)),check=True)
out=tools/'work'
out.mkdir(exist_ok=True)
import tempfile
c=Path(tempfile.mkdtemp(dir=out))
c.mkdir(exist_ok=True)
# Only the build host fetches dependencies. A complete cache supports offline rebuilds.
def dependency(name,url,sha256):
 import urllib.request
 path=tools/name
 if not path.is_file():
  with urllib.request.urlopen(url,timeout=60) as response:
   data=response.read(32*1024*1024)
  if hashlib.sha256(data).hexdigest()!=sha256:raise SystemExit('Invalid download: '+name)
  temp=c/name
  temp.write_bytes(data)
  temp.replace(path)
 if hashlib.sha256(path.read_bytes()).hexdigest()!=sha256:raise SystemExit('Invalid local dependency: '+name)
 return path
raw='https://raw.githubusercontent.com/'
aar=dependency('tesseract4android-4.9.0.aar',
 'https://jitpack.io/cz/adaptech/tesseract4android/tesseract4android/4.9.0/tesseract4android-4.9.0.aar',
 'bce5d6413a1a5ae3d7240033fbbc851ba3217d0a08d9769400e17a077f42cb2a')
assets={}
for name,digest in [('chi_sim.traineddata','a5fcb6f0db1e1d6d8522f39db4e848f05984669172e584e8d76b6b3141e1f730'),
                    ('eng.traineddata','7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2')]:
 assets[name]=dependency('fast-4.1.0-'+name,raw+'tesseract-ocr/tessdata_fast/4.1.0/'+name,digest)
for name,url,digest in [
 ('Apache-2.0.txt','adaptech-cz/Tesseract4Android/4.9.0/LICENSE','c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4'),
 ('leptonica-1.85.0.txt','DanBloomberg/leptonica/1.85.0/leptonica-license.txt','87829abb5bbb00b55a107365da89e9a33f86c4250169e5a1e5588505be7d5806'),
 ('libpng-1.6.48.txt','pnggroup/libpng/v1.6.48/LICENSE','16d9daaafbf63a31a5bdc91d4600972548fef5aaa1244202393288dbd079c49a')]:
 assets[name]=dependency('ocr-'+name,raw+url,digest)
with zipfile.ZipFile(aar) as native:
 tess=Path(native.extract('classes.jar',c))
lib=tools/'android.jar'
qr=tools/'zxing.jar'
if not qr.is_file() or hashlib.sha256(qr.read_bytes()).hexdigest()!='8d8064c1636fdaef7189dd9055c7d59950a8940a12f2293956446ec3c109fd82':
 raise SystemExit('Run python tools/bootstrap.py to verify the ZXing dependency')
run('javac','--release', '17','-proc:none','-encoding','UTF-8','-cp',os.pathsep.join(map(str,[lib,qr,tess])),'-d',c,*Path('src').glob('*.java'))
run('java','-cp',tools/'r8.jar','com.android.tools.r8.D8','--min-api','26','--lib',lib,'--output',out,qr,tess,*(c/'app').rglob('*.class'))
aapt=os.environ.get('CM_AAPT2',tools/'aapt2.exe')
run(aapt,'compile','--dir','res','-o',out/'res.zip')
unsigned=out/'unsigned.apk'
run(aapt,'link','-o',unsigned,'-I',lib,'--manifest','AndroidManifest.xml',out/'res.zip')
with zipfile.ZipFile(unsigned,'a') as z:
 z.write('ZXing-LICENSE.txt','assets/ZXing-LICENSE.txt')
 z.write('Ocr200.md','assets/ocr/Ocr200.md',zipfile.ZIP_DEFLATED)
 profile=os.environ.get('CAMPUS_PROFILE','standard')
 if profile not in ('standard','blind-review','competition-demo'):raise SystemExit('Unsupported CAMPUS_PROFILE: '+profile)
 profile_file=Path('assets/profiles')/(profile+'.json')
 if not profile_file.is_file():raise SystemExit('Missing profile: '+str(profile_file))
 z.write(profile_file,'assets/campus-profile.json',zipfile.ZIP_DEFLATED)
 for name,path in assets.items():z.write(path,'assets/ocr/'+name,zipfile.ZIP_DEFLATED)
 with zipfile.ZipFile(aar) as native:
  for abi in ('arm64-v8a','armeabi-v7a','x86','x86_64'):
   for library in ('jpeg','pngx','leptonica','tesseract'):
    path=abi+'/lib'+library+'.so'
    z.writestr('lib/'+path,native.read('jni/'+path),zipfile.ZIP_DEFLATED)
 z.write(out/'classes.dex','classes.dex',zipfile.ZIP_DEFLATED)
key=tools/'demo.p12'
if not key.exists():
 os.environ['CM_BUILD_PASS']=secrets.token_hex(32)
 run('keytool','-genkeypair','-keystore',key,'-alias','demo','-storepass:env','CM_BUILD_PASS','-keyalg','RSA','-keysize','2048','-validity','1500','-dname','CN=CampusMind Demo')
 (tools/'demo.pass').write_text(os.environ['CM_BUILD_PASS'])
else:os.environ['CM_BUILD_PASS']=(tools/'demo.pass').read_text()
run('java','-cp',tools/'apksig.jar','tools/Sign.java',key,unsigned,'CampusMind.apk')
print(hashlib.sha256(Path('CampusMind.apk').read_bytes()).hexdigest())
