"""Build the internal 0.7 Android handoff from verified, allowlisted files only."""
import hashlib,re,shutil,sys,zipfile
from pathlib import Path
root=Path(__file__).resolve().parents[2]
src=root/'android'
dest=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else src/'dist190'
assert dest!=src
dest.mkdir(parents=True,exist_ok=True)
items={}
for spec in ('src/*.java','tools/*.java','tools/bootstrap.py','tools/pack190.py','tools/device_build.py',
             'tools/check174.py','tools/lab174.py','tools/lab176.py','device/*.java','device/*.xml',
             'res/*/*.xml','Acceptance177.md','Acceptance180.md','Acceptance190.md','Library.md','Notifications.md','README.md','ZXing-LICENSE.txt',
             'AndroidManifest.xml','build.py','CampusMind.apk','CampusMind-check.apk','check190.log'):
 for item in src.glob(spec):
  assert item.is_file() and not item.is_symlink() and item.resolve().is_relative_to(src)
  items[item.relative_to(root).as_posix()]=item.read_bytes()
evidence=items['android/check190.log']
assert b'PASS 256 synthetic QR' in evidence and evidence.count(b'PASS mobile177')==3 and evidence.count(b'PASS mobile180')==1 and b'FAIL' not in evidence
for name in ('CampusMind.apk','CampusMind-check.apk'):
 assert hashlib.sha256(items['android/'+name]).hexdigest().encode() in evidence
for key,blob in items.items():
 assert not re.search(rb'(?i)sk-[a-z0-9]{24,}|-----BEGIN (?:RSA |EC )?PRIVATE KEY|[a-z]:[/\\]users[/\\][0-9]+|eyJ[0-9a-z_-]{30,}\.[0-9a-z_-]{18,}',blob),key
for name in ('CampusMind.apk','CampusMind-check.apk','README.md','Acceptance190.md','check190.log'):
 shutil.copyfile(src/name,dest/name)
path=dest/'CampusMind-Android-0.7.zip'
with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
 for key,value in sorted(items.items()):z.writestr(key,value)
 z.writestr('SHA256.txt',''.join(hashlib.sha256(value).hexdigest()+'  '+key+'\n' for key,value in sorted(items.items())))
with zipfile.ZipFile(path) as z:
 assert z.testzip() is None and all(z.read(key)==v for key,v in items.items())
print('PASS archive',len(items),'files plus SHA256.txt',hashlib.sha256(path.read_bytes()).hexdigest())
