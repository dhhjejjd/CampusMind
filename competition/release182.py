"""Private release record, produced only after clean checkout and local verification."""
import hashlib,json,subprocess,zipfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
def git(*args):
    return subprocess.check_output(['git',*args],cwd=root).decode('utf8').strip()
def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
if git('status','--porcelain'):
    raise SystemExit('Commit the verified sources first')
commit=git('rev-parse','HEAD')
if git('rev-parse','batch-182^{}')!=commit:
    raise SystemExit('Review against batch-182')
out=root/'outputs/contest182'
internal=out/'internal'
paths=['target/ROOT.war','outputs/contest182/CampusMind.zip',
       *['outputs/contest182/internal/'+name for name in ['CampusMind.apk','CampusMind-check.apk','CampusMind-Android-0.6.zip']]]
checks=git('ls-files','lab/venue*181.*','lab/*17[789].cjs','lab/*180.cjs','lab/*176.py',
           'android/tools/*.java','android/tools/*.py','competition/*182.py','competition/planner/*','competition/replay182/*').splitlines()
with zipfile.ZipFile(root/paths[0]) as z:
    assert 'build=182-cloud' in z.read('WEB-INF/release.properties').decode()
    assert z.testzip() is None
with zipfile.ZipFile(root/paths[4]) as z:
    assert not z.testzip()
    for target in paths[2:4]:
        assert z.read('android/'+Path(target).name)==(root/target).read_bytes()
with zipfile.ZipFile(root/paths[1]) as z:
    assert not z.testzip()
    for name in z.namelist():
        if name=='SHA256.txt':continue
        p={'CampusMind.html':'outputs/contest173/CampusMind.html','study.html':'competition/study.html'}.get(name,name)
        if '/' not in p:p='competition/offline182/'+p
        assert z.read(name)==(root/p).read_bytes().replace(b'\r\n',b'\n')
record={'release':'batch-182','commit':commit,'algorithm':'sha256','scope':'Internal only. Only CampusMind.zip is an offline review candidate.',
        'artifacts':{p:digest(root/p) for p in paths},
        'source_lf':{p:hashlib.sha256((root/p).read_bytes().replace(b'\r\n',b'\n')).hexdigest() for p in checks}}
(internal/'release.json').write_text(json.dumps(record,indent=2)+'\n','utf8')
print(commit,len(paths),'artifacts',len(checks),'test and replay inputs')
