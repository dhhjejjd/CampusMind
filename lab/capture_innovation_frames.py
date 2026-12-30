"""Boot an isolated blind-review stack, capture 6 real 1280x800 UI keyframes,
strip all non-essential PNG metadata chunks, quantize <=250 KB, and write manifest.json.
"""
from __future__ import annotations

import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import struct
import subprocess
import sys
import tempfile
import time

from PIL import Image

from run_spring_checks import ROOT, node, ports, ready, register_student

sys.path.insert(0, str(ROOT / "ai-service"))
from policy_snapshot import policy_index

sys.path.insert(0, str(ROOT / "competition"))
from export_submission import REVERSE_FORBIDDEN

OUT_DIR = ROOT / "docs/innovation-frames"
ALLOWED_PNG_CHUNKS = {b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND"}

FRAME_SPECS = [
    ("01-composite-partial-confirm.png", "composite-partial-confirm",
     "一句话复合批次草稿（勾选单子项部分确认 partially_submitted）"),
    ("02-undo-and-revision-guard.png", "undo-and-revision-guard",
     "乐观锁版本号推进与一键可逆撤回态（旧版本确认返回 409，已确认子项转为 withdrawn）"),
    ("03-anti-hijack-qa.png", "anti-hijack-qa",
     "规章流程咨询不被误劫持为事务草稿的纯净接地问答态"),
    ("04-offline-ocr-preview.png", "offline-ocr-preview",
     "离线去 EXIF OCR 纯文本提取回显与人工确认前置闸门"),
    ("05-3d-venue-route.png", "3d-venue-route",
     "空间工作流直连 833 KB 中性 3D 校园 VenuePick_LibraryEast 与避阶步行路线聚焦"),
    ("06-mobile-or-fallback.png", "planar-accessible-fallback",
     "无 WebGL 环境下的清晰矢量平面无障碍避阶步行路线降级视图"),
]


def parse_png_chunks(data: bytes) -> tuple[int, int, list[str]]:
    sig = b"\x89PNG\r\n\x1a\n"
    if not data.startswith(sig):
        raise ValueError("not a valid PNG header")
    pos = 8
    chunks: list[bytes] = []
    width = height = 0
    while pos < len(data):
        if pos + 8 > len(data):
            raise ValueError("truncated PNG chunk header")
        length, ctype = struct.unpack(">I4s", data[pos:pos + 8])
        end = pos + 12 + length
        if end > len(data):
            raise ValueError("truncated PNG chunk body")
        if ctype == b"IHDR":
            width, height = struct.unpack(">II", data[pos + 8:pos + 16])
        chunks.append(ctype)
        pos = end
        if ctype == b"IEND":
            break
    if pos != len(data) or not chunks or chunks[0] != b"IHDR" or chunks[-1] != b"IEND":
        raise ValueError("malformed PNG stream or trailing bytes")
    disallowed = set(chunks) - ALLOWED_PNG_CHUNKS
    if disallowed:
        raise ValueError(f"disallowed metadata PNG chunks present: {sorted(c.decode('latin1') for c in disallowed)}")
    return width, height, [c.decode("ascii") for c in chunks]


def strip_and_optimize_png(raw_png: Path, dest_png: Path) -> dict:
    with Image.open(raw_png) as img:
        img.load()
        if img.size != (1280, 800):
            raise ValueError(f"{raw_png.name}: expected 1280x800, got {img.size}")
        rgb = img.convert("RGB")
        quantized = rgb.quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
        quantized.info.clear()
        final_bytes = b""
        for optimize_flag in (True, False):
            for level in (9, 8, 7, 6, 5, 4):
                buf = BytesIO()
                quantized.save(buf, format="PNG", optimize=optimize_flag, compress_level=level)
                raw_bytes = buf.getvalue()
                sig = b"\x89PNG\r\n\x1a\n"
                clean = bytearray(sig)
                pos = 8
                while pos < len(raw_bytes):
                    length, ctype = struct.unpack(">I4s", raw_bytes[pos:pos + 8])
                    end = pos + 12 + length
                    if ctype in ALLOWED_PNG_CHUNKS:
                        clean.extend(raw_bytes[pos:end])
                    pos = end
                candidate = bytes(clean)
                if not REVERSE_FORBIDDEN.search(candidate):
                    final_bytes = candidate
                    break
            if final_bytes:
                break
        if not final_bytes:
            raise ValueError(f"{dest_png.name}: unable to find REVERSE_FORBIDDEN-clean PNG deflate stream")

    width, height, chunk_names = parse_png_chunks(final_bytes)
    if len(final_bytes) > 250 * 1024:
        raise ValueError(f"{dest_png.name} exceeds 250 KiB limit ({len(final_bytes)} B)")
    dest_png.write_bytes(final_bytes)
    return {
        "width": width,
        "height": height,
        "bytes": len(final_bytes),
        "sha256": hashlib.sha256(final_bytes).hexdigest(),
        "chunks": sorted(set(chunk_names)),
    }


def main() -> int:
    started = time.monotonic()
    runtime = ROOT / ".runtime"
    tomcat = Path(os.getenv("CM_TOMCAT", runtime / "apache-tomcat-10.1.34"))
    h2 = Path(os.getenv("CM_H2", runtime / "h2.jar"))
    if not (tomcat / "bin/bootstrap.jar").is_file() or not h2.is_file():
        raise SystemExit("Missing Tomcat 10.1.34 or H2 jar in .runtime/")
    if not (ROOT / "target/ROOT.war").is_file():
        raise SystemExit("Missing target/ROOT.war")
    portable = runtime / "library-env/Scripts/python.exe"
    interpreter = os.getenv("CAMPUS_LIBRARY_PYTHON") or (str(portable) if portable.exists() else sys.executable)

    env = dict(os.environ)
    for key in tuple(env):
        if key.startswith(("CAMPUS_", "AI_", "DEEPSEEK_", "OPENAI_", "DASHSCOPE_", "IDENTITY_")) and key != "CAMPUS_BROWSER":
            del env[key]
    env.pop("INTERNAL_API_TOKEN", None)
    env.update(
        CAMPUS_LIBRARY_PYTHON=interpreter,
        CAMPUS_LIBRARY_HOST="127.0.0.1",
        NO_PROXY="127.0.0.1,localhost",
        PYTHONDONTWRITEBYTECODE="1",
    )
    os.environ.clear()
    os.environ.update(env)

    question = "病假和缓考分别需要什么材料？"
    evidence = policy_index().search_adaptive_v2(question, limit=10)["evidence"][:2]
    port, registry, eligibility = ports(3)
    base = f"http://127.0.0.1:{port}"

    with tempfile.TemporaryDirectory(prefix="campus-frames-") as folder:
        scratch = Path(folder)
        raw_dir = scratch / "raw-shots"
        demo_dir = scratch / "demo"
        demo_dir.mkdir(parents=True, exist_ok=True)
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        import local_run
        from types import SimpleNamespace
        jdbc_file = f"jdbc:h2:file:{(demo_dir / 'campus').as_posix()};MODE=MySQL;DATABASE_TO_LOWER=TRUE"
        local_run.run_portable_migrations(SimpleNamespace(java="java"), ROOT, h2.resolve(), jdbc_file, demo_dir)
        neutral_sql = scratch / "neutral-venues.sql"
        neutral_sql.write_text(
            "UPDATE campus_venues SET name='教学楼B', directions='以现场指引为准' WHERE name='文理楼';\n"
            "UPDATE campus_venues SET name='实验楼A', directions='以现场指引为准' WHERE name='逸夫实验楼';\n"
            "UPDATE events SET place='示范教学楼' WHERE place='南教楼';\n"
            "UPDATE events SET place='示范讲堂' WHERE place='讲堂群';\n",
            encoding="utf-8",
        )
        subprocess.run(
            ["java", "-cp", str(h2.resolve()), "org.h2.tools.RunScript", "-url", jdbc_file, "-user", "sa", "-script", str(neutral_sql)],
            check=True,
            timeout=20,
        )
        args = ["--tomcat", tomcat.resolve(), "--h2", h2.resolve(), "--bind-host", "127.0.0.1",
                "--port", port, "--rmi-port", registry, "--rmi-service-port", eligibility,
                "--data", demo_dir]
        with node(scratch, "web", args) as log:
            ready(base, log)
            uid = "student_demo"
            auth_secret = "T-" + secrets.token_urlsafe(24)
            register_student(base, uid, auth_secret)
            payload = {
                "base": base,
                "user": uid,
                "authSecret": auth_secret,
                "evidence": evidence,
                "question": question,
                "outDir": str(raw_dir),
            }
            proc = subprocess.run(
                ["node", "lab/capture_innovation_frames.cjs"],
                cwd=ROOT,
                input=json.dumps(payload).encode("utf-8"),
                timeout=180,
            )
            if proc.returncode != 0:
                return proc.returncode

        OUT_DIR.mkdir(parents=True, exist_ok=True)
        frames = []
        for filename, scene_id, caption in FRAME_SPECS:
            meta = strip_and_optimize_png(raw_dir / filename, OUT_DIR / filename)
            frames.append({
                "file": filename,
                "sceneId": scene_id,
                "width": meta["width"],
                "height": meta["height"],
                "bytes": meta["bytes"],
                "sha256": meta["sha256"],
                "pngChunks": meta["chunks"],
                "caption": caption,
            })

    manifest = {
        "schemaVersion": 1,
        "profile": "blind-review",
        "viewport": {"width": 1280, "height": 800},
        "totalFrames": len(frames),
        "totalBytes": sum(f["bytes"] for f in frames),
        "frames": frames,
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    elapsed = round(time.monotonic() - started, 2)
    print(f"PASS captured {len(frames)} frames ({manifest['totalBytes']} B total) in {elapsed}s")
    for f in frames:
        print(f"  {f['file']}: {f['width']}x{f['height']} {f['bytes']} B sha256={f['sha256'][:16]}...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
