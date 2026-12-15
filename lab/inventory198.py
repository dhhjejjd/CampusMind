"""Build a dependency review inventory from lockfiles and the tested binary, without user data."""
import argparse
import csv
import hashlib
import os
import io
import json
from pathlib import Path
import xml.etree.ElementTree as tree
from zipfile import ZipFile


def local_jars(cache):
    jars = {}
    for base, _, files in os.walk(cache):
        for name in files:
            if name.endswith(".jar"):
                jars.setdefault(name, []).append(Path(base)/name)
    return jars


def inherited(cache, pom):
    # Inherit only an exact, literal parent coordinate. Never download or execute a POM.
    seen = set()
    while pom.is_file() and pom not in seen and pom.resolve().is_relative_to(cache.resolve()):
        seen.add(pom)
        doc = tree.parse(pom).getroot()
        names = {" ".join(t.text.split()) for t in doc.findall("./{*}licenses/{*}license/{*}name") if t.text}
        if names:
            return names, str(pom.relative_to(cache).as_posix())
        parent = doc.find("./{*}parent")
        if parent is None:
            break
        g,a,v = (parent.findtext("{*}"+key, "") for key in ("groupId","artifactId","version"))
        if any(not token or "$" in token or "/" in token for token in (g,a,v)):
            break
        pom = cache/g.replace(".", "/")/a/v/(a+"-"+v+".pom")
    return set(), ""


def inventory(root, war):
    cache = Path.home()/".m2"/"repository"
    jars = local_jars(cache)
    lock = json.loads((root/"package-lock.json").read_text(encoding="utf8"))["packages"]
    for key, item in sorted(lock.items()):
        if key and not item.get("dev"):
            yield "web-lock", key.split("node_modules/")[-1], item.get("version", ""), item.get("license", "待查"), "package-lock.json"
    with ZipFile(war) as source:
        for entry in sorted(source.namelist()):
            if not entry.startswith("WEB-INF/lib/") or not entry.endswith(".jar"):
                continue
            with ZipFile(io.BytesIO(source.read(entry))) as jar:
                poms = [name for name in jar.namelist() if name.startswith("META-INF/maven/") and name.endswith("/pom.xml")]
                notices = [name for name in jar.namelist() if name.upper().startswith(("META-INF/LICENSE", "META-INF/NOTICE"))]
                terms = set()
                for pom in poms:
                    if len(poms)>1 and "/"+pom.split("/")[-2]+"-" not in entry:
                        continue
                    doc = tree.fromstring(jar.read(pom))
                    for text in doc.findall("./{*}licenses/{*}license/{*}name"):
                        if text.text:
                            terms.add(" ".join(text.text.split()))
                if not terms:
                    for candidate in jars.get(Path(entry).name, []):
                        if hashlib.sha256(candidate.read_bytes()).digest() != hashlib.sha256(source.read(entry)).digest():
                            continue
                        terms, origin = inherited(cache,candidate.with_suffix(".pom"))
                        if terms:
                            notices.append("Maven "+origin)
                            break
                yield "WAR", Path(entry).name, "见文件名", " / ".join(sorted(terms)) or "待查", ", ".join(notices) or "检查上游 POM"
    yield "Android", "ZXing core", "3.5.3", "Apache-2.0", "android/ZXing-LICENSE.txt"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("war", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = list(inventory(Path(__file__).resolve().parents[1], args.war))
    with args.output.open("x", encoding="utf-8-sig", newline="") as fd:
        out = csv.writer(fd, lineterminator="\n")
        out.writerow(["范围", "依赖", "版本", "包内许可声明线索（未经法律审核）", "来源或声明文件"])
        for row in data:
            out.writerow([("'" if x.startswith(("=", "+", "-", "@")) else "")+x for x in row])
    print(len(data), "entries;", sum(row[3]=="待查" for row in data), "without license name in inspected metadata")
