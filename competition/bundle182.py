"""Create a deterministic offline demo from allowlisted sources, never the private project tree."""
import hashlib, os, subprocess, sys, tempfile, zipfile
from pathlib import Path

root=Path(__file__).resolve().parents[1]
os.chdir(root)
dest=root/'outputs/contest182'
dest.mkdir(parents=True,exist_ok=True)
files=['competition/planner/'+s for s in ['entry.ts','Studio.vue','browser.cjs','study.cjs','bridge179.cjs','build.mjs']]
files+=['ui/src/components/JourneyChoices.vue','ui/src/services/journey.ts','ui/src/services/geo.ts']
files+=['competition/study.html']
def load(p):
    s=root/p
    if s.is_symlink() or not s.resolve().is_relative_to(root) or not s.is_file():
        raise ValueError(p)
    return s.read_bytes().replace(b'\r\n',b'\n')
parts={f:load(f) for f in files}
parts.update({f:load('competition/offline182/'+f) for f in ['README.md','package.json','package-lock.json']})
parts['study.html']=parts['competition/study.html']
parts['CampusMind.html']=load('outputs/contest173/CampusMind.html')
parts['SHA256.txt']=''.join(hashlib.sha256(parts[s]).hexdigest()+'  '+s+'\n' for s in sorted(parts)).encode()
with tempfile.TemporaryDirectory() as tmp:
    zpath=Path(tmp)/'CampusMind.zip'
    with zipfile.ZipFile(zpath,'w') as z:
        for name,b in sorted(parts.items()):
            z.writestr(zipfile.ZipInfo(name,date_time=(2000,1,1,0,0,0)),b,zipfile.ZIP_DEFLATED,compresslevel=9)
    with zipfile.ZipFile(zpath) as z:
        if z.testzip() or set(z.namelist())!=set(parts): raise ValueError("archive")
        for name in parts:
            if z.read(name)!=parts[name]:raise ValueError(name)
    subprocess.run([sys.executable,'-B','competition/audit/check.py',str(zpath),'--report',str(dest/'internal-audit.json')],check=True)
    (dest/zpath.name).write_bytes(zpath.read_bytes())
    print('offline archive',len(parts),'members',hashlib.sha256(zpath.read_bytes()).hexdigest())
