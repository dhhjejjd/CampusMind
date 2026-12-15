from pathlib import Path
import zipfile,hashlib,shutil,re
root=Path(__file__).resolve().parents[2]
dest=root/'outputs/mobile176'
dest.mkdir(exist_ok=True,parents=True)
items={}
for spec in ['src/*.java','tools/*.java','tools/*.py','device/*.java','device/*.xml','res/*/*.xml','*.md','*.txt','AndroidManifest.xml','build.py','CampusMind.apk','CampusMind-check.apk']:
 for item in (root/'android').glob(spec):
  assert not item.is_symlink()
  if item.name not in ('Acceptance174.md','pack174.py'):items[item.relative_to(root).as_posix()]=item.read_bytes()
for log in ['validation','check']:
 key='work/mobile176/'+log+'.log'
 items[key]=(root/key).read_bytes()
assert b'PASS remove one' in items['work/mobile176/validation.log']
assert hashlib.sha256(items['android/CampusMind.apk']).hexdigest().encode() in items['work/mobile176/check.log']
for name,content in items.items():
 assert not re.search(rb'(?i)sk-[a-z0-9]{24,}|-----BEGIN (?:RSA |EC )?PRIVATE KEY|[a-z]:[/\\]users[/\\][0-9]+|eyJ[0-9a-z_-]{30,}\.[0-9a-z_-]{18,}',content),name
for name in ['CampusMind.apk','CampusMind-check.apk','README.md','Acceptance176.md']:
 shutil.copyfile(root/'android'/name,dest/name)
for log in ('validation','check'):
 shutil.copyfile(root/'work/mobile176'/(log+'.log'),dest/(log+'.log'))
with zipfile.ZipFile(dest/'CampusMind-Android-0.4.zip','w',zipfile.ZIP_DEFLATED) as z:
 for key,value in sorted(items.items()):z.writestr(key,value)
 z.writestr('SHA256.txt',''.join(hashlib.sha256(value).hexdigest()+'  '+key+'\n' for key,value in sorted(items.items())))
with zipfile.ZipFile(dest/'CampusMind-Android-0.4.zip') as z:
 assert z.testzip() is None
 assert all(z.read(key)==v for key,v in items.items())
print('verified internal archive',len(items),'files')
