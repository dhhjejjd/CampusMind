"""Initialize missing teaching accounts with independently generated credentials in a portable H2 database."""
import hashlib
import json
import pathlib
import secrets
import subprocess
import tempfile
from lab.seed_campus import ROOT, credential, demo_accounts, enc

FIXTURE = ROOT / "portable_demo_fixture.json"


def _encode_password(pw: str) -> str:
    salt = secrets.token_bytes(16)
    return enc(salt) + "." + enc(hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 600000))




def _fixture():
    payload = json.loads(FIXTURE.read_text("utf-8"))
    if (payload.get("algorithm") != "PBKDF2WithHmacSHA256"
            or payload.get("iterations") != 600000
            or payload.get("saltBytes") != 16):
        raise ValueError("portable credential fixture does not match production hash contract")
    accounts = payload.get("accounts")
    if not isinstance(accounts, dict) or not accounts:
        raise ValueError("portable credential fixture is empty")
    return accounts


def template_compatible(data):
    """A cached database is safe only when no custom credential vault must be preserved."""
    dest = pathlib.Path(data) / "private-accounts.json"
    if not dest.exists():
        return True
    try:
        existing = json.loads(dest.read_text("utf8"))
    except Exception:
        return False
    accounts = _fixture()
    return isinstance(existing, dict) and all(
        existing.get(uid) == sealed["login"]
        for uid, sealed in accounts.items()
    )


def materialize_fixture_vault(data):
    """Expose the synthetic portable logins after copying a preinitialized template."""
    accounts = _fixture()
    vault = {uid: sealed["login"] for uid, sealed in accounts.items()}
    (pathlib.Path(data) / "private-accounts.json").write_text(
        json.dumps(vault, indent=2), "utf8"
    )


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
    fixture = _fixture()
    statements = []
    vault = dict(existing)
    changed = not dest.exists() or not all(u in vault for u in base)
    for u, role in base.items():
        sealed = fixture.get(u)
        if not isinstance(sealed, dict) or not isinstance(sealed.get("login"), str) \
                or not isinstance(sealed.get("verifier"), str):
            raise ValueError("portable credential fixture is incomplete: " + u)
        if u in existing and existing[u] != sealed["login"]:
            pw = existing[u]
            h = _encode_password(pw)
        else:
            pw = existing.get(u, sealed["login"])
            h = sealed["verifier"]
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
