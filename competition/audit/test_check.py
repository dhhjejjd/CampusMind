"""Regression cases contain synthetic identifiers only."""
import base64, importlib.util, io, json, tempfile, unittest, zipfile
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location("competition_audit_check", Path(__file__).with_name("check.py"))
assert _SPEC and _SPEC.loader
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)
Audit = _MOD.Audit
MAX_DEPTH = _MOD.MAX_DEPTH

def archive(name, body):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w") as z:z.writestr(name,body)
    return buf.getvalue()

class Cases(unittest.TestCase):
    def scan(self,name,b,terms=()):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/name
            p.write_bytes(b)
            a=Audit(terms)
            a.scan(p,name)
            return a.report()
    def test_clean(self):
        self.assertEqual(self.scan("good.json",b'{"version":1}')["status"],0)
    def test_nested(self):
        token="sk-"+"SYNTHETIC"*4
        b=archive("demo.docx",archive("word/document.xml",("<w:t>中国石</w:t><w:t>油大学</w:t>"+token).encode()))
        r=self.scan("demo.zip",b)
        self.assertIn("body.school",r["hits"])
        self.assertIn("body.key_material",r["hits"])
        self.assertNotIn("SYNTHETIC",json.dumps(r))
    def test_encoded(self):
        self.assertIn("body.campus",self.scan("app.js",br"\u5510\u5c9b\u6e7e")["hits"])
        self.assertIn("body.profile_path",self.scan("a.txt",r"C:\Users\Test".encode("utf16"))["hits"])
    def test_file_name(self):
        _legacy=base64.b64decode("dXBjLWdlbw==").decode()
        r=self.scan("sample.zip",archive(_legacy+".json",b'{}'))
        self.assertIn("path.school",r["hits"])
        self.assertNotIn(_legacy,json.dumps(r))
    def test_terms(self):
        r=self.scan("code.js",b"myFakeName",["myfakename"])
        self.assertIn("body.private_term",r["hits"])
        self.assertNotIn("myFakeName",json.dumps(r))
    def test_manual(self):
        self.assertEqual(self.scan("demo.mp4",b"movie")["status"],2)
        self.assertEqual(self.scan("bad.zip",b"broken")["status"],2)
        self.assertIn("body.metadata",self.scan("demo.jpg",b"Exif\x00\x00")["hits"])
    def test_depth(self):
        b=b"pass"
        for _ in range(MAX_DEPTH+2):b=archive("artifact.zip",b)
        self.assertEqual(self.scan("deep.zip",b)["status"],2)
    def test_traversal(self):
        self.assertIn("unsafe_entry",self.scan("demo.zip",archive("../x",b""))["hits"])
    def test_author(self):
        self.assertIn("body.office_author",self.scan("core.xml",b"<dc:creator>example</dc:creator>")["hits"])
if __name__=="__main__":
    unittest.main()
