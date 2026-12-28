from pathlib import Path
import argparse, os, re, subprocess as sp, zipfile, hashlib, secrets, shutil, tempfile
base=Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument('--variant', choices=('standard', 'review'), default='standard')
parser.add_argument('--review-origin')
parser.add_argument('--release', action='store_true', help='Use the team review signing key')
args = parser.parse_args()
review = args.variant == 'review'
if review != (args.review_origin is not None) or (args.release and not review):
    parser.error('Review builds require --variant review and --review-origin together')

def review_origin(value):
    match = re.fullmatch(r'https://([A-Za-z0-9.-]+)(?::([0-9]{1,5}))?/?', value)
    if not match or len(value) > 280:
        parser.error('Expected an HTTPS domain origin without a path or credentials')
    host = match.group(1).lower()
    labels = host.split('.')
    port = int(match.group(2) or '443')
    if (len(host) > 253 or len(labels) < 2 or not re.fullmatch('[a-z]{2,}', labels[-1])
            or labels[-1] in ('localhost', 'local', 'internal', 'invalid')
            or not all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', part) for part in labels)
            or not 1 <= port <= 65535):
        parser.error('Invalid review domain or port')
    return 'https://' + host + ('' if port == 443 else ':' + str(port))

origin = review_origin(args.review_origin) if review else None
if args.release:
    expected = os.environ.get('CAMPUS_REVIEW_ORIGIN', '')
    host = origin.split('/')[2].split(':')[0]
    reserved = ('example.com', 'example.org', 'example.net', 'example', 'test')
    if (not expected or origin != review_origin(expected)
            or any(host == suffix or host.endswith('.' + suffix) for suffix in reserved)
            or not os.environ.get('CAMPUS_REVIEW_KEY') or not os.environ.get('CM_BUILD_PASS')):
        parser.error('Release requires a confirmed domain, CAMPUS_REVIEW_KEY and CM_BUILD_PASS')
    key = Path(os.environ['CAMPUS_REVIEW_KEY']).resolve()
    if not key.is_file():
        parser.error('Review signing key missing')

os.chdir(base)
tools=Path(os.environ.get('CAMPUS_ANDROID_TOOLS',str(Path.home()/'.campusmind-android-tools')))
if os.environ.get('JAVA_HOME'):
 os.environ['PATH']=str(Path(os.environ['JAVA_HOME'])/'bin')+os.pathsep+os.environ['PATH']
def run(*cmd):sp.run(list(map(str,cmd)),check=True)
tools = tools.resolve()
tools.mkdir(parents=True, exist_ok=True)
workspace = tempfile.TemporaryDirectory(dir=tools)
out = Path(workspace.name)
c = out / 'classes'
c.mkdir()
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
resources = Path('res')
manifest = Path('AndroidManifest.xml')
if review:
    resources = shutil.copytree(resources, out / 'res')
    (resources / 'xml/network.xml').write_text(
        '<network-security-config><base-config cleartextTrafficPermitted="false"/></network-security-config>',
        encoding='utf8')
    manifest_text = manifest.read_text(encoding='utf8')
    if 'package="app.campusmind.mobile"' not in manifest_text or 'android:name=".Main"' not in manifest_text:
        raise SystemExit('Unexpected Android manifest')
    manifest_text = manifest_text.replace('package="app.campusmind.mobile"', 'package="app.campusmind.mobile.review"')
    manifest_text = manifest_text.replace('android:name=".Main"', 'android:name="app.campusmind.mobile.Main"')
    manifest_text = manifest_text.replace('android:label="CampusMind"', 'android:label="CampusMind 评审版"')
    manifest = out / 'AndroidManifest.xml'
    manifest.write_text(manifest_text, encoding='utf8')
run(aapt,'compile','--dir',resources,'-o',out/'res.zip')
unsigned=out/'unsigned.apk'
run(aapt,'link','-o',unsigned,'-I',lib,'--manifest',manifest,out/'res.zip')
with zipfile.ZipFile(unsigned,'a') as z:
 z.write('ZXing-LICENSE.txt','assets/ZXing-LICENSE.txt')
 z.write('Ocr200.md','assets/ocr/Ocr200.md',zipfile.ZIP_DEFLATED)
 profile=os.environ.get('CAMPUS_PROFILE','standard')
 if review:
  profile='blind-review'
  z.writestr('assets/review-origin.txt', origin)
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
if not args.release:
    name = 'review-test' if review else 'demo'
    key = tools / (name + '.p12')
    pass_file = tools / (name + '.pass')
    if not key.exists():
        os.environ['CM_BUILD_PASS'] = secrets.token_hex(32)
        run('keytool','-genkeypair','-keystore',key,'-alias','demo','-storepass:env','CM_BUILD_PASS',
            '-keyalg','RSA','-keysize','2048','-validity','1500','-dname','CN=CampusMind ' + name)
        pass_file.write_text(os.environ['CM_BUILD_PASS'])
    else:
        os.environ['CM_BUILD_PASS'] = pass_file.read_text()
output = Path('CampusMind-review.apk' if review else 'CampusMind.apk')
if args.release:
    output = Path('CampusMind-review-release.apk')
signed = out / 'signed.apk'
run('java','-cp',tools/'apksig.jar','tools/Sign.java',key,unsigned,signed)
with tempfile.NamedTemporaryFile(dir=base, delete=False) as staged:
    staged.write(signed.read_bytes())
Path(staged.name).replace(output)
print(output, hashlib.sha256(output.read_bytes()).hexdigest())
workspace.cleanup()
