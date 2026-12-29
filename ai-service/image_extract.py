"""Decode one screenshot and run bounded, offline OCR with a warm local fallback."""

from io import BytesIO
import base64
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import threading
import time

from PIL import Image, ImageOps


class OCRUnavailable(RuntimeError):
    pass


MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 16_000_000
MAX_SIDE = 8192
IMAGE_FORMATS = {"image/png": "PNG", "image/jpeg": "JPEG", "image/webp": "WEBP"}
OCR_TIMEOUT = 15  # Leave headroom within Java's 20 s limit, including the fallback.
NODE_SCRIPT = Path(__file__).resolve().with_name("ocr.cjs")


def _ocr_environment() -> dict[str, str]:
    # Do not inherit gateway credentials, proxy variables or arbitrary user
    # environment into an OCR child process. The models are local only.
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "TESSDATA_PREFIX") if k in os.environ}
    env["OMP_THREAD_LIMIT"] = "1"
    return env


class _NodeWorker:
    """One local tesseract.js worker kept warm between OCR requests.

    The process speaks a newline-delimited JSON protocol over stdin/stdout. A
    failed or timed-out exchange kills the process, so the next request builds a
    clean worker instead of reusing a possibly corrupted WASM heap.
    """

    def __init__(self, executable: str):
        self.executable = executable
        self.process: subprocess.Popen[str] | None = None
        self.lock = threading.RLock()

    def _start(self) -> subprocess.Popen[str]:
        self.process = subprocess.Popen(
            [self.executable, str(NODE_SCRIPT), "--persistent"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", bufsize=1, env=_ocr_environment(),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return self.process

    def close(self) -> None:
        with self.lock:
            process = self.process
            self.process = None
            if process is None:
                return
            try:
                if process.stdin is not None:
                    process.stdin.close()
            except OSError:
                pass
            try:
                process.terminate()
                process.wait(timeout=0.5)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    process.kill()
                    process.wait(timeout=0.5)
                except (OSError, subprocess.TimeoutExpired):
                    pass

    def request(self, png: bytes, deadline: float) -> str:
        with self.lock:
            process = self.process
            if process is None or process.poll() is not None:
                self.close()
                process = self._start()
            if process.stdin is None or process.stdout is None:
                raise OCRUnavailable("node OCR pipes unavailable")
            message = json.dumps({"png": base64.b64encode(png).decode("ascii")}, separators=(",", ":"))
            result: queue.Queue[tuple[str, object]] = queue.Queue(1)

            def exchange() -> None:
                try:
                    process.stdin.write(message + "\n")
                    process.stdin.flush()
                    result.put(("line", process.stdout.readline()))
                except BaseException as error:  # the caller converts this to a private 503
                    result.put(("error", error))

            threading.Thread(target=exchange, name="campus-ocr-node-io", daemon=True).start()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self.close()
                raise subprocess.TimeoutExpired(self.executable, 0)
            try:
                kind, value = result.get(timeout=remaining)
            except queue.Empty:
                self.close()
                raise subprocess.TimeoutExpired(self.executable, remaining) from None
            if kind == "error":
                self.close()
                if isinstance(value, BaseException):
                    raise value
                raise OCRUnavailable("node OCR exchange failed")
            line = str(value or "").strip()
            try:
                response = json.loads(line)
            except (TypeError, ValueError):
                self.close()
                raise OCRUnavailable("node OCR returned invalid JSON") from None
            if not isinstance(response, dict) or response.get("ok") is not True:
                self.close()
                raise OCRUnavailable("node OCR failed")
            text = response.get("text")
            if not isinstance(text, str):
                self.close()
                raise OCRUnavailable("node OCR returned invalid text")
            return text


_NODE_WORKER: _NodeWorker | None = None
_NODE_WORKER_STATE = threading.Lock()


def _node_recognize(png: bytes, deadline: float) -> tuple[str, str]:
    global _NODE_WORKER
    executable = shutil.which("node")
    if not executable:
        raise OCRUnavailable("node OCR unavailable")
    with _NODE_WORKER_STATE:
        if _NODE_WORKER is None or _NODE_WORKER.executable != executable:
            if _NODE_WORKER is not None:
                _NODE_WORKER.close()
            _NODE_WORKER = _NodeWorker(executable)
        worker = _NODE_WORKER
    try:
        return worker.request(png, deadline), "tesseract.js"
    except (OSError, subprocess.TimeoutExpired, OCRUnavailable, ValueError, TypeError):
        with _NODE_WORKER_STATE:
            if _NODE_WORKER is worker:
                _NODE_WORKER = None
        worker.close()
        raise


def _decode(data: bytes, media_type: str) -> bytes:
    expected = IMAGE_FORMATS.get(media_type)
    if not expected or not data or len(data) > MAX_BYTES:
        raise ValueError("invalid image request")
    # Pillow stops checking at the IEND tag, before the final chunk's CRC.
    if expected == "PNG" and not data.endswith(b"\x00\x00\x00\x00IEND\xaeB\x60\x82"):
        raise ValueError("missing PNG end marker")
    try:
        with Image.open(BytesIO(data), formats=(expected,)) as image:
            if (image.format != expected or getattr(image, "n_frames", 1) != 1
                    or max(image.size) > MAX_SIDE or image.width * image.height > MAX_PIXELS):
                raise ValueError("unsupported image")
            image.verify()
        # verify() alone does not decode the pixels, especially for a truncated JPEG.
        with Image.open(BytesIO(data), formats=(expected,)) as image:
            image.load()
            ImageOps.exif_transpose(image, in_place=True)
            image.thumbnail((2400, 2400))
            if "A" in image.getbands() or "transparency" in image.info:
                rgba = image.convert("RGBA")
                pixels = Image.new("L", image.size, 255)
                pixels.paste(rgba.convert("L"), mask=rgba.getchannel("A"))
            else:
                pixels = image.convert("L")
            pixels.info.clear()
            output = BytesIO()
            pixels.save(output, format="PNG", compress_level=1)
            return output.getvalue()
    except (Image.DecompressionBombError, OSError, SyntaxError, EOFError, OverflowError, ValueError):
        raise ValueError("invalid image") from None


def _recognize(png: bytes, deadline: float) -> tuple[str, str]:
    # Pipe pixels and text, never filenames or original metadata. The subprocess
    # needs no credentials from the parent service and must never fetch models.
    executable = shutil.which("tesseract")
    if executable:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise OCRUnavailable("OCR deadline exceeded")
        try:
            result = subprocess.run(
                [executable, "stdin", "stdout", "-l", "chi_sim", "--psm", "6"],
                input=png, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                check=True, timeout=remaining, env=_ocr_environment(),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return result.stdout.decode("utf-8"), "tesseract"
        except subprocess.TimeoutExpired:
            raise OCRUnavailable("native OCR deadline exceeded") from None
        except (OSError, subprocess.CalledProcessError, UnicodeDecodeError):
            # A native install without Chinese data falls back to the warm local
            # tesseract.js worker. No network-backed engine is attempted.
            pass
    return _node_recognize(png, deadline)


def extract_text(data: bytes, media_type: str, deadline: float | None = None) -> tuple[str, str]:
    if deadline is None:
        deadline = time.monotonic() + OCR_TIMEOUT
    text, engine = _recognize(_decode(data, media_type), deadline)
    lines = (" ".join(line.split()) for line in text.replace("\x00", " ").splitlines())
    clean = "\n".join(line for line in lines if line)
    # Tesseract commonly inserts spaces between Chinese characters. Keep distinct
    # lines and numeric fields apart so a correction cannot join two dates or IDs.
    clean = re.sub(r"(?<=[\u3400-\u9fff]) (?=[\u3400-\u9fff])", "", clean)
    # Java String.length counts UTF-16 code units, including both halves of a pair.
    if not 2 <= len(clean.encode("utf-16-le")) // 2 <= 300:
        raise ValueError("unreadable or oversized text")
    return clean, engine
