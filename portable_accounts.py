"""Initialize missing teaching accounts with independently generated credentials in a portable H2 database."""
import hashlib
import json
import pathlib
import secrets
import subprocess
import tempfile
from lab.seed_campus import ROOT, credential, demo_accounts, enc


def _encode_password(pw: str) -> str:
    salt = secrets.token_bytes(16)
    return enc(salt) + "." + enc(hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 600000))


def initialize(java, h2, jdbc, data):
    dest = data / "private-accounts.json"
    existing = {}
    if dest.exists():
        try:
            loaded = json.loads(dest.read_text("utf8"))
            if isinstance(loaded, dict):
                existing = {str(k): str(v) for k, v in loaded.items() if isinstance(v, str) and len(v) >= 12}
        except Exception:
            existing = {}

    demo = demo_accounts()
    base = {uid: spec[0] for uid, spec in demo.items()}
    base.update(operations="system", reviewer="auditor")
    statements = []
    vault = {}
    changed = not dest.exists()
    for u, role in base.items():
        if u in existing:
            pw = existing[u]
            h = _encode_password(pw)
        else:
            _, pw, h = credential(u)
            changed = True
        vault[u] = pw
        label = demo.get(u, (None, u))[1].replace("'", "''")
        statements.append(
            f"INSERT INTO identities(uid,pw,recovery,base_role,display_name,status,eligible) "
            f"SELECT '{u}','{h}','_','{role}','{label}','active',{int(u != 's999')} "
            f"WHERE NOT EXISTS(SELECT 1 FROM identities WHERE uid='{u}');"
        )
    for club, gate in [("club", "gate"), ("club2", "gate2")]:
        statements.append(
            f"INSERT INTO club_gates SELECT '{club}','{gate}' "
            f"WHERE NOT EXISTS(SELECT 1 FROM club_gates WHERE club_id='{club}');"
        )
    cfg_path = ROOT / "src/main/webapp/assets/campus-config.json"
    venues = json.loads(cfg_path.read_text("utf-8-sig"))["venues"]
    for v in venues:
        statements.append(
            f"INSERT INTO campus_venues SELECT '{v['id']}','{v['name']}',180,'投影','open','以现场指引为准',1 "
            f"WHERE NOT EXISTS(SELECT 1 FROM campus_venues WHERE id='{v['id']}' OR name='{v['name']}');"
        )
    with tempfile.TemporaryDirectory(dir=data) as tmp:
        f = pathlib.Path(tmp) / "accounts.sql"
        f.write_text("\n".join(statements), "utf8")
        subprocess.run(
            [java, "-cp", str(h2), "org.h2.tools.RunScript", "-url", jdbc, "-user", "sa", "-script", str(f)],
            check=True,
        )
    if changed:
        dest.write_text(json.dumps(vault, indent=2), "utf8")
