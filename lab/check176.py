"""Deterministic checks for a built WAR. No shared preview, model request or real accounts."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import zipfile

root = Path(__file__).resolve().parents[1]
os.chdir(root)
war = root / "target/ROOT.war"
with zipfile.ZipFile(war) as z:
    bad = z.testzip()
    if bad:
        raise ValueError("Invalid archive entry")
    info = dict(x.split("=",1) for x in z.read("WEB-INF/release.properties").decode().splitlines() if "=" in x)
    if "build="+info["build"] != Path("ui/release.properties").read_text("utf8").strip():
        raise ValueError("Build a new WAR for this revision")
    js = "ui-dist/assets/"+info["ui"]
    if js not in z.read("index.html").decode() or not z.read(js):
        raise ValueError("Bundle manifest mismatch")
    if z.read("assets/campus-geo.json") != Path("src/main/webapp/assets/campus-geo.json").read_bytes():
        raise ValueError("Map data is out of date")
print(info["build"], info["ui"], hashlib.sha256(war.read_bytes()).hexdigest(), flush=True)
for script in ("lab/journey175.cjs","lab/plan_review176.cjs","lab/map176.cjs","competition/planner/verify.cjs"):
    subprocess.run(["node",script], check=True)
for script in ("lab/plan_sync176.py","lab/plan_ui176.py","android/tools/lab176.py"):
    subprocess.run([sys.executable,"-B",script], check=True)
print("PASS route, replan, two-session, browser and Android API checks")
