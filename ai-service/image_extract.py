"""Decode a single screenshot and run a short-lived, offline OCR process."""

from io import BytesIO
import os
from pathlib import Path
import re
import shutil
import subprocess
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
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "TESSDATA_PREFIX") if k in os.environ}
    env["OMP_THREAD_LIMIT"] = "1"
    for command, engine, args in (
        ("tesseract", "tesseract", ["stdin", "stdout", "-l", "chi_sim", "--psm", "6"]),
        ("node", "tesseract.js", [str(NODE_SCRIPT)]),
    ):
        executable = shutil.which(command)
        if not executable:
            continue
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            result = subprocess.run(
                [executable, *args], input=png, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                check=True, timeout=remaining, env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return result.stdout.decode("utf-8"), engine
        except subprocess.TimeoutExpired:
            break
        except (OSError, subprocess.CalledProcessError, UnicodeDecodeError):
            # e.g. a native install without Chinese data. Try the bundled Node model.
            continue
    raise OCRUnavailable("no local OCR result")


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
