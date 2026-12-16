from .review241 import verify_runtime, digest, safe
import tempfile
import unittest
import zipfile
import hashlib
from pathlib import Path


class Review(unittest.TestCase):
    def test_paths(self):
        for path in ['../a','/b', 'a\\b','D:/d','a./b','con.jpg','x//y','foo/.']:
            self.assertFalse(safe(path))

    def test_manifest(self):
        h = hashlib.sha256(b'ok').hexdigest()
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'fixture.zip'
            for variant in ('ok', 'extra', 'alias', 'changed', 'repeated'):
                with zipfile.ZipFile(path,'w') as z:
                    z.writestr('ROOT.war', 'bad' if variant=='changed' else 'ok')
                    z.writestr('CampusMind.apk','ok')
                    if variant in ('alias','extra'):
                        z.writestr('root.WAR' if variant=='alias' else 'other','ok')
                    z.writestr('SHA256.txt',f'{h}  ROOT.war\n{h}  CampusMind.apk\n' +
                               (f'{h}  ROOT.war\n' if variant=='repeated' else ''))
                if variant=='ok':
                    self.assertEqual(verify_runtime(path,digest(path))['ROOT.war'],h)
                    self.assertRaises(ValueError,verify_runtime,path,'0'*64)
                else:
                    self.assertRaises(ValueError,verify_runtime,path,digest(path))
