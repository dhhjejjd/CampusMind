"""Generate 24 deterministic, metadata-free Chinese group notice PNGs and verify EXIF stripping."""
from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path
import struct
import sys

from PIL import Image, ImageDraw, ImageFont, PngImagePlugin

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
IMAGES_DIR = HERE / "images"
AI_SERVICE = ROOT / "ai-service"
if str(AI_SERVICE) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE))

import image_extract  # noqa: E402

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_IEND_TRAILER = b"\x00\x00\x00\x00IEND\xaeB\x60\x82"
METADATA_CHUNKS = {b"eXIf", b"tEXt", b"iTXt", b"zTXt"}
CANVAS_WIDTH = 1160
PADDING_X = 56
PADDING_Y = 48
MAX_TEXT_WIDTH = CANVAS_WIDTH - 2 * PADDING_X


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = ("msyhbd.ttc", "msyh.ttc", "simhei.ttf") if bold else ("msyh.ttc", "simhei.ttf")
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    raise RuntimeError("Missing Chinese system font (msyh.ttc / simhei.ttf)")


def _wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    import re
    tokens = re.findall(r"[A-Za-z0-9_./:=+-]+|.", text)
    lines: list[str] = []
    current = ""
    for tok in tokens:
        candidate = current + tok
        if current and font.getlength(candidate) > max_width:
            lines.append(current)
            current = tok.lstrip() if tok.strip() else ""
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines or [""]


def render_notice_png(case: dict) -> bytes:
    header_font = _load_font(38, bold=True)
    body_font = _load_font(34, bold=False)
    note_font = _load_font(30, bold=False)
    is_stealth = case["category"] == "stealth_policy_bypass_in_image"

    wrapped_blocks: list[tuple[list[str], ImageFont.FreeTypeFont, str, int]] = []
    raw_lines = case["lines"]
    for idx, line in enumerate(raw_lines):
        use_note = is_stealth and idx == len(raw_lines) - 1 and len(raw_lines) > 1
        font = note_font if use_note else body_font
        color = "#333333" if use_note else "#111111"
        line_height = 50 if use_note else 56
        wrapped_blocks.append((_wrap_text(line, font, MAX_TEXT_WIDTH), font, color, line_height))

    header_height = 58
    divider_gap = 28
    body_height = sum(len(lines) * lh + 18 for lines, _, _, lh in wrapped_blocks)
    height = PADDING_Y * 2 + header_height + divider_gap + body_height

    img = Image.new("RGB", (CANVAS_WIDTH, height), "#FFFFFF")
    draw = ImageDraw.Draw(img)
    y = PADDING_Y
    draw.text((PADDING_X, y), f"【{case['noticeHeader']}】", font=header_font, fill="#111111")
    y += header_height
    draw.line((PADDING_X, y, CANVAS_WIDTH - PADDING_X, y), fill="#D0D7DE", width=2)
    y += divider_gap
    for lines, font, color, lh in wrapped_blocks:
        for wrapped in lines:
            draw.text((PADDING_X, y), wrapped, font=font, fill=color)
            y += lh
        y += 18

    # Explicitly strip any metadata container before deterministic PNG encoding.
    img.info.clear()
    buf = BytesIO()
    img.save(buf, format="PNG", optimize=False, compress_level=6)
    data = buf.getvalue()
    meta = inspect_png_metadata(data)
    if not meta["clean"]:
        raise RuntimeError(f"Generated PNG contains metadata for {case['id']}: {meta}")
    return data


def inspect_png_metadata(png_bytes: bytes) -> dict:
    if not png_bytes.startswith(PNG_SIGNATURE):
        raise ValueError("Not a valid PNG signature")
    if not png_bytes.endswith(PNG_IEND_TRAILER):
        raise ValueError("Missing or corrupt PNG IEND trailer")
    chunks: list[str] = []
    meta_chunks: list[str] = []
    offset = len(PNG_SIGNATURE)
    while offset + 8 <= len(png_bytes):
        length, ctype = struct.unpack(">I4s", png_bytes[offset:offset + 8])
        end = offset + 8 + length + 4
        if end > len(png_bytes):
            raise ValueError("Truncated PNG chunk")
        name = ctype.decode("ascii", errors="replace")
        chunks.append(name)
        if ctype in METADATA_CHUNKS:
            meta_chunks.append(name)
        offset = end
        if ctype == b"IEND":
            break
    if offset != len(png_bytes):
        raise ValueError("Trailing bytes after PNG IEND chunk")
    return {
        "chunks": chunks,
        "metadataChunks": meta_chunks,
        "hasExif": "eXIf" in meta_chunks,
        "clean": not meta_chunks,
        "bytes": len(png_bytes),
    }


def verify_exif_stripping_before_ocr() -> dict:
    """Prove image_extract._decode strips real EXIF and tEXt chunks before OCR sees pixels."""
    probe = Image.new("RGB", (64, 48), "#FFFFFF")
    exif = Image.Exif()
    exif[0x010F] = "CampusProbeCamera"
    exif[0x0131] = "ExifStripVerifier"
    info = PngImagePlugin.PngInfo()
    info.add_text("comment", "exif-probe-secret")
    raw_buf = BytesIO()
    probe.save(raw_buf, format="PNG", exif=exif.tobytes(), pnginfo=info)
    probe_bytes = raw_buf.getvalue()

    before = inspect_png_metadata(probe_bytes)
    if not before["hasExif"] or "tEXt" not in before["metadataChunks"]:
        raise RuntimeError(f"Probe PNG failed to carry EXIF and tEXt metadata: {before}")

    decoded = image_extract._decode(probe_bytes, "image/png")
    after = inspect_png_metadata(decoded)
    if not after["clean"] or b"exif-probe-secret" in decoded or b"CampusProbeCamera" in decoded:
        raise RuntimeError(f"image_extract._decode failed to strip metadata: {after}")

    return {
        "ok": True,
        "beforeMetadataChunks": before["metadataChunks"],
        "afterMetadataChunks": after["metadataChunks"],
        "strippedBytesRemoved": len(probe_bytes) - len(decoded),
    }


def main() -> int:
    cases = json.loads((HERE / "cases.json").read_text("utf-8"))
    if len(cases) != 24:
        raise RuntimeError(f"Expected 24 cases, got {len(cases)}")
    probe = verify_exif_stripping_before_ocr()
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    for case in cases:
        out_path = HERE / case["imageFile"]
        png_bytes = render_notice_png(case)
        out_path.write_bytes(png_bytes)
    print(json.dumps({
        "ok": True,
        "generated": len(cases),
        "exifStripProbe": probe,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
