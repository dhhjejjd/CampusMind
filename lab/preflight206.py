"""Fail closed against the Git index before committing or pushing a batch."""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="campus-index-") as tmp:
    prefix = Path(tmp).resolve().as_posix() + "/"
    subprocess.run(["git","diff","--cached","--check"], cwd=root, check=True)
    subprocess.run(["git","checkout-index","--all","--prefix="+prefix],cwd=root,check=True)
    for command in (["lab/check_fixes.py"],["lab/test_docs326.py"],["lab/docs326.py"],
                    ["competition/test_blind_export.py"],
                    ["competition/test_blind_check.py"],
                    ["competition/blind-review/export.py"],
                    ["competition/blind-review/export.py","--verify"],
                    ["-m","unittest","competition.test_candidate206"],
                    ["competition/candidate206.py"],["competition/candidate206.py","--verify"]):
        subprocess.run([sys.executable,"-B",*command],cwd=tmp,check=True)
    subprocess.run(["node","lab/map327.mjs"],cwd=tmp,check=True)
    print("PASS indexed corrections and candidate reproducibility")
