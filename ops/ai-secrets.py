"""Generate supplemental AI/monitoring keys for an existing deployment; never overwrite."""
import base64
import os
from pathlib import Path
import secrets
import sys

p=Path(sys.argv[1])
p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
with os.fdopen(os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),"w") as out:
    for name in ("QDRANT_KEY","GRAFANA_PASSWORD","CAMPUS_JWT_KEY"):
        out.write(name+"="+secrets.token_hex(32)+"\n")
    out.write("FACE_AES_KEY="+base64.b64encode(secrets.token_bytes(32)).decode()+"\n")
