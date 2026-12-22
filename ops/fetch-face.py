"""Install the official InsightFace buffalo_l release without trusting a mutable URL.

GitHub does not publish a digest for this legacy release asset, so the size and
SHA-256 below were recorded from the complete archive downloaded from the
official deepinsight/insightface release. Every model extracted from it is also
checked against the digest recorded at the same time.
"""
import argparse
import base64
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile


URL = "https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip"
ARCHIVE_SIZE = 288_621_354
ARCHIVE_SHA256 = "80ffe37d8a5940d59a7384c201a2a38d4741f2f3c51eef46ebb28218a7b0ca2f"
CHUNK_SIZE = 4 * 1024 * 1024
MODELS = {
    "1k3d68.onnx": (143_607_619, "df5c06b8a0c12e422b2ed8947b8869faa4105387f199c477af038aa01f9a45cc"),
    "2d106det.onnx": (5_030_888, "f001b856447c413801ef5c42091ed0cd516fcd21f2d6b79635b1e733a7109dbf"),
    "det_10g.onnx": (16_923_827, "5838f7fe053675b1c7a08b633df49e7af5495cee0493c7dcf6697200b85b5b91"),
    "genderage.onnx": (1_322_532, "4fde69b1c810857b88c64a335084f1c3fe8f01246c9a191b48c7bb756d6652fb"),
    "w600k_r50.onnx": (174_383_860, "4c06341c33c2ca1f86781dab0e829f88ad5b64be9fba56e56bc9ebdefc619e43"),
}


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def _curl_range(start: int, end: int, target: Path) -> None:
    curl = shutil.which("curl")
    if not curl:
        raise FileNotFoundError("curl")
    result = subprocess.run(
        [
            curl, "--fail", "--location", "--silent", "--show-error",
            "--connect-timeout", "20", "--max-time", "180",
            "--range", f"{start}-{end}", "--output", str(target), URL,
        ],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", "replace")[-300:])


def _python_range(start: int, end: int, target: Path) -> None:
    expected = end - start + 1
    request = urllib.request.Request(
        URL, headers={"Range": f"bytes={start}-{end}", "User-Agent": "CampusMind-model-bootstrap"}
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        if response.status != 206:
            raise RuntimeError(f"official asset ignored byte range: HTTP {response.status}")
        with target.open("wb") as output:
            remaining = expected
            while remaining:
                block = response.read(min(1024 * 1024, remaining))
                if not block:
                    raise RuntimeError("official asset ended before the requested range")
                output.write(block)
                remaining -= len(block)
            if response.read(1):
                raise RuntimeError("official asset returned more bytes than requested")


def download_part(start: int, end: int, target: Path, attempts: int = 4) -> None:
    expected = end - start + 1
    if target.is_file() and target.stat().st_size == expected:
        return
    last: Exception | None = None
    for attempt in range(1, attempts + 1):
        if target.exists():
            target.unlink()
        try:
            try:
                _curl_range(start, end, target)
            except FileNotFoundError:
                _python_range(start, end, target)
            if not target.is_file() or target.stat().st_size != expected:
                raise RuntimeError("official asset range has an unexpected length")
            return
        except (OSError, RuntimeError, urllib.error.URLError) as exc:
            last = exc
            if target.exists():
                target.unlink()
            if attempt < attempts:
                time.sleep(attempt * 2)
    raise RuntimeError(f"official asset range {start}-{end} failed after {attempts} attempts: {last}")


def verified_archive(root: Path) -> Path:
    models = root / "models"
    models.mkdir(parents=True, exist_ok=True)
    archive = models / "buffalo_l.complete.zip"
    if archive.is_file():
        if archive.stat().st_size == ARCHIVE_SIZE and digest(archive) == ARCHIVE_SHA256:
            return archive
        raise RuntimeError(f"cached buffalo_l archive failed verification: {archive}")
    parts = models / ".buffalo_l.parts"
    parts.mkdir(exist_ok=True)
    total_parts = (ARCHIVE_SIZE + CHUNK_SIZE - 1) // CHUNK_SIZE
    for index in range(total_parts):
        start = index * CHUNK_SIZE
        end = min(ARCHIVE_SIZE, start + CHUNK_SIZE) - 1
        download_part(start, end, parts / f"{index:03d}.part")
    temporary = models / "buffalo_l.complete.zip.download"
    with temporary.open("wb") as output:
        for index in range(total_parts):
            part = parts / f"{index:03d}.part"
            with part.open("rb") as source:
                shutil.copyfileobj(source, output, 1024 * 1024)
    if temporary.stat().st_size != ARCHIVE_SIZE or digest(temporary) != ARCHIVE_SHA256:
        temporary.unlink()
        raise RuntimeError("complete official buffalo_l archive failed SHA-256 verification")
    os.replace(temporary, archive)
    shutil.rmtree(parts)
    return archive


def installed(directory: Path) -> bool:
    return all(
        (directory / name).is_file()
        and (directory / name).stat().st_size == size
        and digest(directory / name) == expected
        for name, (size, expected) in MODELS.items()
    )


def extract_verified(archive: Path, directory: Path) -> None:
    if installed(directory):
        return
    directory.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as bundle:
        if set(bundle.namelist()) != set(MODELS) or bundle.testzip() is not None:
            raise RuntimeError("official buffalo_l archive structure or CRC is invalid")
        for name, (size, expected) in MODELS.items():
            if bundle.getinfo(name).file_size != size:
                raise RuntimeError(f"official buffalo_l member has an unexpected size: {name}")
            handle, temporary_name = tempfile.mkstemp(prefix=name + ".", suffix=".download", dir=directory)
            try:
                with os.fdopen(handle, "wb") as output, bundle.open(name) as source:
                    shutil.copyfileobj(source, output, 1024 * 1024)
                temporary = Path(temporary_name)
                if temporary.stat().st_size != size or digest(temporary) != expected:
                    raise RuntimeError(f"official buffalo_l member failed verification: {name}")
                os.replace(temporary, directory / name)
            finally:
                if os.path.exists(temporary_name):
                    os.unlink(temporary_name)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", nargs="?", type=Path, default=Path(__file__).resolve().parents[1] / ".runtime")
    args = parser.parse_args()
    root = args.runtime.resolve()
    archive = verified_archive(root)
    directory = root / "models" / "buffalo_l"
    extract_verified(archive, directory)
    if not installed(directory):
        raise RuntimeError("buffalo_l installation did not pass final verification")
    print(f"BUFFALO_L_READY={len(MODELS)}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"buffalo_l setup failed: {error}", file=sys.stderr)
        raise SystemExit(1)
