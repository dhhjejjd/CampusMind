"""Extract the internal review candidate and verify its frontend typecheck and production build."""
import io
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from competition import candidate206 as candidate


def main():
    parts = candidate.collect(ROOT)
    blob = candidate.pack(parts)
    # Keep the temporary tree under the repository so it is removed on exit. Install the
    # locked dependencies inside the candidate exactly as GUIDE describes; --prefer-offline
    # reuses the cache warmed by the normal npm ci step in CI when available.
    with tempfile.TemporaryDirectory(prefix=".candidate-build-", dir=ROOT) as tmp:
        target = Path(tmp)
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            archive.extractall(target)
        subprocess.run(
            "npm ci --ignore-scripts --no-audit --no-fund --prefer-offline",
            cwd=target,
            check=True,
            shell=True,
        )
        subprocess.run("npm run build", cwd=target, check=True, shell=True)
    print("PASS internal review candidate typechecks and builds without original media")


if __name__ == "__main__":
    main()
