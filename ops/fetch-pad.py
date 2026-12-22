"""Verify the upstream Open Model Zoo SHA-384 before installing the original ONNX model."""
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import time
import urllib.error
import urllib.request

directory=Path(sys.argv[1])
directory.mkdir(parents=True,exist_ok=True)
url="https://storage.openvinotoolkit.org/repositories/open_model_zoo/public/2022.1/anti-spoof-mn3/anti-spoof-mn3.onnx"
expected="6de4534964b723397b3e8c995cadcf43bc007cc2f9930b95ae25f76adccece5d1d4d058d0b15117b9e4a9f758424f92a"
data=None
last=None
for attempt in range(1,4):
    try:
        with urllib.request.urlopen(url,timeout=60) as response:
            data=response.read(12270180)
        break
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        last=exc
        if attempt < 3: time.sleep(attempt * 2)
if data is None: raise SystemExit(f"model download failed after 3 attempts: {last}")
if len(data)!=12270179 or hashlib.sha384(data).hexdigest()!=expected:raise SystemExit("upstream digest mismatch")
target=directory/"anti-spoof-mn3.onnx"
if target.exists() and hashlib.sha384(target.read_bytes()).hexdigest()!=expected:
    raise SystemExit("Existing model differs. Select an empty model directory.")
with tempfile.NamedTemporaryFile(dir=directory,delete=False) as f:
    f.write(data)
os.replace(f.name,target)
print("PAD_SHA256="+hashlib.sha256(data).hexdigest())
