"""Rebuild the locally produced offline bundle in an empty directory."""
import hashlib,os,shutil,subprocess,sys,tempfile,zipfile
from pathlib import Path
npm=shutil.which('npm')
assert npm
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix='rebuild182-') as d:
    folder=Path(d)
    with zipfile.ZipFile(root/'outputs/contest182/CampusMind.zip') as z:
        assert not z.testzip()
        assert len(z.namelist())==len(set(z.namelist()))
        for p in z.namelist():
            assert (folder/p).resolve().is_relative_to(folder)
        z.extractall(folder)
        lines=(folder/'SHA256.txt').read_text().splitlines()
        manifest=dict(line.split('  ',1)[::-1] for line in lines)
        assert set(manifest)==set(z.namelist())-{'SHA256.txt'}
        for name,h in manifest.items():
            assert hashlib.sha256((folder/name).read_bytes()).hexdigest()==h
    assert (folder/'study.html').read_bytes()==(folder/'competition/study.html').read_bytes()
    def run(*args):
        subprocess.run([npm,*args],cwd=d,check=True)
    run('ci','--no-audit','--no-fund',*(['--offline'] if '--offline' in sys.argv else []))
    run('run','build')
    run('test')
    compiled=(folder/'outputs/contest173/CampusMind.html').read_bytes()
    assert compiled==(folder/'CampusMind.html').read_bytes(), 'unexpected HTML drift'
    run('run','test:browser')
    print('PASS offline archive checksums, clean HTML rebuild and browser checks',hashlib.sha256(compiled).hexdigest())
