"""Rebuild the integrity-pinned first-run database used only by portable demo mode."""
from pathlib import Path
from types import SimpleNamespace
import hashlib
import json
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import local_run


def main():
    h2 = ROOT / ".runtime/h2.jar"
    if not h2.is_file():
        raise SystemExit("missing .runtime/h2.jar")
    folder = ROOT / "portable-template"
    folder.mkdir(exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="template-build-", dir=ROOT / ".runtime"))
    try:
        jdbc = "jdbc:h2:file:" + str(scratch / "campus") + \
            ";MODE=MySQL;DATABASE_TO_LOWER=TRUE;AUTO_SERVER=TRUE"
        local_run.run_portable_migrations(
            SimpleNamespace(java="java"), ROOT, h2, jdbc, scratch, allow_template=False
        )
        database = scratch / "campus.mv.db"
        payload = database.read_bytes()
        shutil.copyfile(database, folder / "campus.mv.db")
        manifest = {
            "formatVersion": 1,
            "schemaSignature": local_run.portable_schema_signature(ROOT),
            "databaseBytes": len(payload),
            "databaseSha256": hashlib.sha256(payload).hexdigest(),
            "h2Sha256": hashlib.sha256(h2.read_bytes()).hexdigest(),
        }
        (folder / "manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps(manifest, indent=2))
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    main()
