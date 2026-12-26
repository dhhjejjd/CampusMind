"""Private release gate. Never prints matched text, untrusted filenames or exceptions."""
import argparse
import base64
import collections
import gzip
import hashlib
import html
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata
from urllib.parse import unquote
import zipfile

MAX_FILES = 80000
MAX_DEPTH = 6
MAX_ENTRY = 128 * 1024**2
MAX_TOTAL = 1024**3
MEDIA = set("png webp gif jpg jpeg heic tiff bmp ico svg webm mov mp4 m4v mkv mp3 wav ogg aac flac glb gltf".split())
ARCHIVES = set("jar war zip apk aab apks aar docx xlsx pptx docm xlsm pptm epub odt".split())
TEXT = set("js ts vue jsx tsx mjs cjs css xml rels json jsonl geojson yml yaml tsv csv sql txt md java kt kts gradle properties log html htm jsp py ps1 sh cmd map svg mf toml conf ini env".split())
SIGNALS = {
    "school": base64.b64decode("5Lit5Zu955+z5rK55aSn5a2mfGNoaW5hXHMqdW5pdmVyc2l0eVxzKm9mXHMqcGV0cm9sZXVtfCg/Ol58W15hLXpdKXVwY1wuZWR1XC5jbnwoPzpefFsvLi1dKXVwYy1nZW8=").decode("utf-8"),
    "campus": base64.b64decode("5ZSQ5bKb5rm+fOWUkOWztueBo3x0YW5nWy1fIF0/ZGFvfOmdkuWym+ilv+a1t+WyuHzpnZLlspvluILpu4TlspvljLp86ZW/5rGfKOilv3zkuJwp6LevXHMqNjZccyrlj7c=").decode("utf-8"),
    "institution": r"[\u4e00-\u9fff]{2,12}(?:大学|学院|中学)(?!生)|[a-z0-9-]+\.edu\.cn\b",
    "profile_path": r"(?:[a-z]:[/\\]+users|/(?:users|home))[/\\]+[^\s/\\]{2,}",
    "personal_field": r"(?:学号|指导教师|学生姓名|参赛者|参赛队员|队长|姓名|班级)[ \t]*[:：=][ \t]*[\u4e00-\u9fff0-9a-z]{2,}",
    "possible_student_id": r"(?<!\d)20?2[0-9]\d{7,8}(?!\d)",
    "coordinates": r"(?<!\d)(?:120\.[01]\d{4,}|35\.9\d{4,})(?!\d)|(?:latitude|longitude|lat|lng|lon)[\"' ]{0,4}[:=]\s*-?\d{1,3}\.\d{4,}",
    "key_material": r"sk-[A-Za-z0-9_-]{18,}|-----BEGIN (?:[A-Z0-9]+ )?PRIVATE KEY-----|eyJ[\w-]{10,}\.[\w-]{12,}\.[\w-]{12,}",
    "credential_assignment": r"(?:api[-_]?key|password|passwd|secret|access_token)[\"']?\s*[:=]\s*[\"'][^$\"'{}\s]{6,}[\"']",
    "contact": r"(?<![a-z0-9_.+-])[a-z0-9_.+-]+@[a-z0-9.-]+\.(?:cn|com|org|net|edu)\b|(?<!\d)1[3-9]\d{9}(?!\d)",
    "office_author": r"<(?:dc:creator|cp:lastmodifiedby|company|manager)\b[^>]*>\s*[^<\s]",
    "metadata": r"Exif\x00\x00|http://ns\.adobe\.com/xap|iTXt|zTXt|tEXt\x00|<x:xmpmeta|GPSLatitude|GPSLongitude",
}
PATTERNS = {k: re.compile(v, re.I | re.ASCII) for k,v in SIGNALS.items()}
ESC = re.compile(r"\\u([0-9a-fA-F]{4})")

def rules(text, terms):
    if "%" in text:
        text = unquote(text)
    if "&#" in text:
        text = html.unescape(text)
    if "\\u" in text:
        text = ESC.sub(lambda m: chr(int(m[1],16)),text)
    text = unicodedata.normalize("NFKC",text)
    # Keep the same expressions but skip unnecessary scans over large binary resources.
    lower=text.lower()
    guards={
        'school':('大学','china',base64.b64decode('dXBj').decode()),'campus':(base64.b64decode('5ZSQ').decode(),'tang',base64.b64decode('6Z2S5bKb').decode(),'长江'),
        'institution':('大学','学院','中学','.edu.cn'),'profile_path':('users','home'),
        'personal_field':('学号','姓名','教师','参赛','队长','班级'),
        'possible_student_id':('22','202'),'coordinates':('120.','35.','lat','lng','lon'),
        'key_material':('sk-','-----begin','eyj'),'credential_assignment':('api','pass','secret','access_token'),
        'contact':('@','1'),'office_author':('creator','lastmodifiedby','company','manager'),
        'metadata':('exif','adobe.com','itxt','ztxt','text','xmpmeta','gps')
    }
    found = {k for k,p in PATTERNS.items() if any(t in lower for t in guards[k]) and p.search(text)}
    if terms and any(t in text.casefold() for t in terms):
        found.add("private_term")
    return found

def group(name):
    ext = name.rsplit(".",1)[-1].lower()
    if ext in MEDIA: return "media"
    if ext in ARCHIVES: return "archive"
    if ext in {"class","dex","so","wasm","dll","exe"}: return "compiled"
    if ext in {"json","geojson","xml","tsv","csv","sql","yml","yaml","properties","env","conf"}: return "config_data"
    if ext in TEXT: return "source"
    return "other"

class Audit:
    def __init__(self, terms=(), skip_vendor=False):
        self.skip_vendor=skip_vendor
        self.terms=terms
        self.flags=collections.defaultdict(set)
        self.groups={}
        self.files=self.size=0
        self.counts=collections.Counter()
    def mark(self, tag, what):
        self.flags[tag].add(what)
    def node(self, path, name, depth):
        self.files+=1
        tag=hashlib.sha256(path.encode("utf8","replace")).hexdigest()[:20]
        kind=group(name)
        self.counts[kind]+=1
        self.groups[tag]=kind
        for hit in rules(name,self.terms): self.mark(tag,"path."+hit)
        leaf=name.lower().replace("\\","/").split("/")[-1]
        if leaf in {".env","accounts.json","private-accounts.json",".git",".private",".flow","local.properties"} or leaf.endswith((".keystore",".jks",".p12",".pem",".sqlite3",".mv.db")):
            self.mark(tag,"private_artifact")
        if depth>MAX_DEPTH or self.files>MAX_FILES:
            self.mark(tag,"review.limit")
            return None
        return tag
    def load(self, tag, name, stream, depth, expected=None):
        budget=min(MAX_ENTRY,MAX_TOTAL-self.size)
        if budget<0 or (expected is not None and expected>budget):
            self.mark(tag,"review.limit")
            return
        b=stream.read(budget+1)
        self.size+=len(b)
        if len(b)>budget:
            self.mark(tag,"review.limit")
            return
        ext=name.lower().split(".")[-1]
        if ext in ARCHIVES or b[:4]==b"PK\x03\x04":
            with zipfile.ZipFile(io.BytesIO(b)) as z:
                if z.comment:
                    for hit in rules(z.comment.decode("utf8","ignore"),self.terms):self.mark(tag,"archive."+hit)
                    self.mark(tag,"review.comment")
                seen=set()
                for i,member in enumerate(z.infolist()):
                    if self.files>=MAX_FILES:
                        self.mark(tag,"review.limit");break
                    n=member.filename
                    child=self.node(f"{tag}/{i}/{n}",n,depth+1)
                    if not child:continue
                    clean=n.replace("\\","/")
                    if clean.startswith("/") or ".." in clean.split("/") or re.match(r"^[a-zA-Z]:",clean) or n in seen or stat.S_ISLNK(member.external_attr>>16):
                        self.mark(child,"unsafe_entry")
                    seen.add(n)
                    if self.skip_vendor and n.startswith("WEB-INF/lib/") and n.endswith(".jar"):
                        self.mark(child,"review.excluded_vendor"); continue
                    if member.comment:self.mark(child,"review.comment")
                    if member.is_dir():continue
                    if member.flag_bits & 1:
                        self.mark(child,"review.encrypted");continue
                    try:
                        with z.open(member) as f:self.load(child,n,f,depth+1,member.file_size)
                    except Exception:self.mark(child,"review.unreadable")
            return
        if ext=="gz" or b[:2]==b"\x1f\x8b":
            child=self.node(tag+"/gz",name[:-3],depth+1)
            if child:
                with gzip.GzipFile(fileobj=io.BytesIO(b)) as g:self.load(child,name[:-3],g,depth+1)
            return
        if ext in MEDIA or b.startswith((b"\x89PNG",b"\xff\xd8\xff",b"RIFF",b"GIF8")):
            self.mark(tag,"review.media")
        if ext in {"pdf","doc","xls","ppt","rar","7z","tar","bz2","xz","br","db","bin","wasm","dll","exe","so"}:
            self.mark(tag,"review.opaque")
        if ext in {"dex","class"}:
            # Never treat binary pattern matching as source-code review.
            if "compiled" not in self.flags:self.groups["compiled"]="compiled"
            self.mark("compiled","review.bytecode")
        if b.startswith((b"\xff\xfe",b"\xfe\xff")):text=b.decode("utf-16","replace")
        else:
            text=b.decode("utf-8","replace")
            if ext in TEXT and "\ufffd" in text:self.mark(tag,"review.encoding")
        if ext=="xml" and "<" in text:
            text+="\n"+re.sub(r"<[^>]{1,1000}>","",text)
        for hit in rules(text,self.terms): self.mark(tag,"body."+hit)
    def scan(self,path,key):
        tag=self.node(key,path.name,0)
        if not tag:return
        try:
            if path.is_symlink() or getattr(path,"is_junction",lambda:False)():
                self.mark(tag,"review.link");return
            if path.is_dir():
                for p in sorted(path.iterdir()):
                    if self.files>=MAX_FILES:self.mark(tag,"review.limit");break
                    self.scan(p,key+"/"+p.name)
            elif path.is_file():
                with path.open("rb") as f:self.load(tag,path.name,f,0,path.stat().st_size)
            else:self.mark(tag,"review.unreadable")
        except Exception:self.mark(tag,"review.unreadable")
    def report(self):
        counts=collections.Counter(h for hits in self.flags.values() for h in hits)
        result=1 if any(not h.startswith("review.") for h in counts) else (2 if counts else 0)
        return {"status":result,"items":self.files,"expanded_bytes":self.size,"types":dict(self.counts),
            "hits":dict(sorted(counts.items())),"private_terms_loaded":bool(self.terms),
            "flags":[{"ref":k,"type":self.groups[k],"rules":sorted(v)} for k,v in sorted(self.flags.items())]}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("targets",nargs="+",type=Path)
    parser.add_argument("--report",type=Path)
    parser.add_argument("--skip-vendor",action="store_true")
    parser.add_argument("--terms",type=Path)
    args=parser.parse_args()
    terms=()
    if args.terms:
        terms=tuple(unicodedata.normalize("NFKC",s.strip()).casefold() for s in args.terms.read_text("utf-8-sig").splitlines() if s.strip())
        if not terms:raise ValueError()
    a=Audit(terms,args.skip_vendor)
    for i,p in enumerate(args.targets):a.scan(p,str(i)+"/"+p.name)
    report=a.report()
    if args.report:
        if args.report.exists() and not args.report.is_file():raise ValueError()
        if args.report.resolve() in {p.resolve() for p in args.targets}:raise ValueError()
        args.report.write_text(json.dumps(report,ensure_ascii=True,indent=2),"ascii")
    print(json.dumps({k:v for k,v in report.items() if k!="flags"}))
    return report["status"]

if __name__=="__main__":
    try:sys.exit(main())
    except Exception:
        print("Audit inconclusive. Check inputs, limits and report location.",file=sys.stderr);sys.exit(2)
