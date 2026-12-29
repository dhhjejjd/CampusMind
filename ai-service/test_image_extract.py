"""Internal-only, raw-image OCR contract. All inputs are synthetic."""

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont, PngImagePlugin

import app
import image_extract as ocr
import store


def encode(image=None, fmt="PNG", **options):
    if image is None:
        image = Image.new("RGB", (50, 40), "white")
    buf = BytesIO()
    image.save(buf, format=fmt, **options)
    return buf.getvalue()


class ImageWorkflowRouteTest(unittest.TestCase):
    path = "/internal/extract-text"
    token = "gateway-fixture"

    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(store, "ROOT", Path(root)))
        self.enterContext(patch.object(app, "PORTABLE", False))
        self.enterContext(patch.dict(os.environ, {
            "INTERNAL_API_TOKEN": self.token, "INTERNAL_API_ALLOW_LOOPBACK": "1",
            "METRICS_TOKEN": "monitoring-fixture",
        }))
        self.client = self.enterContext(TestClient(app.app))

    def post(self, data, media="image/png"):
        return self.client.post(self.path, content=data, headers={
            "Content-Type": media, "X-Internal-Token": self.token,
        })

    @patch("app.body")
    def test_requires_one_gateway_token_before_reading_even_on_loopback(self, read):
        def check(*tokens):
            headers = [("Content-Type", "image/png"), ("Authorization", "Bearer " + self.token)]
            headers.extend(("X-Internal-Token", token) for token in tokens)
            return self.client.post(self.path, content=encode(), headers=headers).status_code

        self.assertEqual(check(), 401)
        self.assertEqual(check("monitoring-fixture"), 403)
        self.assertEqual(check(self.token, self.token), 403)
        os.environ["INTERNAL_API_TOKEN"] = ""
        self.assertEqual(check("monitoring-fixture"), 503)
        read.assert_not_awaited()

    @patch("image_extract._recognize", return_value=("明 天 下 午\n请\x00病 假", "fixture"))
    def test_real_decode_strips_metadata_flattens_alpha_and_never_audits_text(self, recognize):
        info = PngImagePlugin.PngInfo()
        info.add_text("comment", "private-metadata")
        raw = Image.new("RGBA", (10, 8), (0, 0, 0, 0))
        raw.putpixel((1, 1), (0, 0, 0, 255))
        response = self.post(encode(raw, pnginfo=info), "IMAGE/PNG; charset=binary")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"text": "明天下午\n请病假", "engine": "fixture"})
        self.assertIn("no-store", response.headers["Cache-Control"])
        canonical = recognize.call_args.args[0]
        self.assertNotIn(b"private-metadata", canonical)
        with Image.open(BytesIO(canonical)) as pixels:
            self.assertEqual((pixels.format, pixels.mode), ("PNG", "L"))
            self.assertEqual((pixels.getpixel((0, 0)), pixels.getpixel((1, 1))), (255, 0))
        with store.db() as db:
            audit = [tuple(r) for r in db.execute("SELECT * FROM audit")]
            self.assertEqual(len(audit), 1)
            self.assertIn("extract_text", audit[0])
            for secret in ("明天下午", "private-metadata", self.token):
                self.assertNotIn(secret, str(audit))
            self.assertEqual(db.execute("SELECT count(*) FROM doc").fetchone()[0], 0)

    @patch("image_extract._recognize", return_value=("测试", "fixture"))
    def test_three_formats_and_exact_five_mib_limit(self, recognize):
        for media, fmt in ocr.IMAGE_FORMATS.items():
            self.assertEqual(self.post(encode(fmt=fmt), media).status_code, 200)
        # A genuine PNG with one uncompressed ancillary chunk and a valid CRC.
        info = PngImagePlugin.PngInfo()
        info.add(b"vpAg", b"x" * (ocr.MAX_BYTES - len(encode()) - 12))
        data = encode(pnginfo=info)
        self.assertEqual(len(data), ocr.MAX_BYTES)
        self.assertEqual(self.post(data).status_code, 200)
        self.assertEqual(self.post(iter([data, b"x"])).status_code, 400)
        self.assertEqual(recognize.call_count, 4)

    @patch("image_extract._recognize")
    def test_rejects_wrong_mime_corruption_large_dimensions_and_animation(self, recognize):
        second = Image.new("RGB", (50, 40), "black")
        invalid = [
            (b"", "image/png"), (encode(), "text/plain"), (encode(), "image/jpeg"),
            (encode(fmt="JPEG"), "image/webp"), (encode(fmt="BMP"), "image/png"),
            (b"\x89PNG\r\n\x1a\ninvalid", "image/png"), (encode()[:-16], "image/png"),
            (encode()[:-1], "image/png"), (encode()[:-4], "image/png"),
            (encode(fmt="JPEG")[:-10], "image/jpeg"), (encode(fmt="WEBP")[:-6], "image/webp"),
            (encode(Image.new("1", (ocr.MAX_SIDE + 1, 1))), "image/png"),
            (encode(Image.new("1", (4001, 4000))), "image/png"),
            (encode(save_all=True, append_images=[second]), "image/png"),
            (encode(fmt="WEBP", save_all=True, append_images=[second]), "image/webp"),
        ]
        for index, (data, media) in enumerate(invalid):
            with self.subTest(index=index, media=media):
                self.assertEqual(self.post(data, media).status_code, 400)
        ambiguous = self.client.post(self.path, content=encode(), headers=[
            ("X-Internal-Token", self.token), ("Content-Type", "image/png"), ("Content-Type", "image/jpeg"),
        ])
        self.assertEqual(ambiguous.status_code, 400)
        recognize.assert_not_called()

    @patch("image_extract._recognize")
    def test_no_truncation_or_fabricated_result_and_java_utf16_length(self, recognize):
        for text in ("", " \n\x00", "一", "甲" * 301, "甲" * 299 + "😀"):
            recognize.return_value = (text, "fixture")
            response = self.post(encode())
            self.assertEqual(response.status_code, 400)
            self.assertNotIn("text", response.json())
            self.assertNotIn("甲", response.text)
        exact = "甲" * 298 + "😀"
        recognize.return_value = (exact, "fixture")
        self.assertEqual(self.post(encode()).json()["text"], exact)

    @patch("image_extract.shutil.which", side_effect=lambda name: name)
    @patch("image_extract.subprocess.run")
    @patch("image_extract._node_recognize", return_value=("报修宿舍空调", "tesseract.js"))
    def test_native_and_fallback_share_deadline_and_do_not_inherit_secrets(self, node, run, which):
        native = subprocess.CompletedProcess([], 0, "报修宿舍空调".encode())
        run.return_value = native
        response = self.post(encode())
        self.assertEqual(response.json(), {"text": "报修宿舍空调", "engine": "tesseract"})
        call = run.call_args
        self.assertEqual(call.args[0][:5], ["tesseract", "stdin", "stdout", "-l", "chi_sim"])
        self.assertTrue(call.kwargs["input"].startswith(b"\x89PNG"))
        self.assertNotIn("INTERNAL_API_TOKEN", call.kwargs["env"])
        self.assertEqual(call.kwargs["stderr"], subprocess.DEVNULL)
        run.reset_mock()
        run.side_effect = subprocess.CalledProcessError(1, "private-path")
        self.assertEqual(self.post(encode()).json()["engine"], "tesseract.js")
        first = run.call_args
        node_remaining = node.call_args.args[1] - time.monotonic()
        self.assertTrue(0 < node_remaining <= first.kwargs["timeout"] <= ocr.OCR_TIMEOUT)
        self.assertTrue(node.call_args.args[0].startswith(b"\x89PNG"))

    @patch("image_extract.shutil.which")
    @patch("image_extract.subprocess.run")
    @patch("image_extract._node_recognize", side_effect=ocr.OCRUnavailable("fixture"))
    def test_no_engine_failed_engine_or_timeout_is_private_503_and_releases_slot(self, node, run, which):
        which.return_value = None
        self.assertEqual(self.post(encode()).status_code, 503)
        run.assert_not_called()
        which.return_value = "fixture"
        for error, attempts in ((subprocess.TimeoutExpired("private-path", 1), 1),
                                (OSError("private-path"), 1)):
            run.reset_mock()
            run.side_effect = error
            response = self.post(encode())
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json(), {"detail": "OCR unavailable"})
            self.assertEqual(run.call_count, attempts)

    def test_node_worker_is_reused_and_timeout_rebuilds_it(self):
        class FakeWorker:
            instances = []

            def __init__(self, executable):
                self.executable = executable
                self.calls = 0
                FakeWorker.instances.append(self)

            def request(self, _png, _deadline):
                self.calls += 1
                if self.calls == 1 and len(FakeWorker.instances) == 1:
                    return "首次"
                if self.calls == 2 and len(FakeWorker.instances) == 1:
                    raise subprocess.TimeoutExpired("node", 1)
                return "重建后"

            def close(self):
                pass

        with patch.object(ocr, "_NODE_WORKER", None), \
                patch.object(ocr, "_NodeWorker", FakeWorker), \
                patch.object(ocr.shutil, "which", return_value="node"):
            self.assertEqual(ocr._node_recognize(b"png", time.monotonic() + 1)[0], "首次")
            with self.assertRaises(subprocess.TimeoutExpired):
                ocr._node_recognize(b"png", time.monotonic() + 1)
            self.assertEqual(ocr._node_recognize(b"png", time.monotonic() + 1)[0], "重建后")
            self.assertEqual(len(FakeWorker.instances), 2)

    def test_busy_is_rejected_before_decode_then_recovers(self):
        started, release = threading.Event(), threading.Event()

        def recognize(png, deadline):
            started.set()
            self.assertTrue(release.wait(5))
            return "提醒我交材料", "fixture"

        with patch.object(app, "ocr_slots", threading.BoundedSemaphore(1)), \
                patch.object(ocr, "_recognize", side_effect=recognize), ThreadPoolExecutor(1) as pool:
            first = pool.submit(self.post, encode())
            try:
                self.assertTrue(started.wait(3))
                busy = self.post(b"not an image")
                self.assertEqual(busy.status_code, 503)
                self.assertIn("Retry-After", busy.headers)
            finally:
                release.set()
            self.assertEqual(first.result(timeout=3).status_code, 200)
            self.assertEqual(self.post(encode()).status_code, 200)

    def test_bundled_offline_ocr_with_synthetic_chinese_when_installed(self):
        node = shutil.which("node")
        modules = ocr.NODE_SCRIPT.parent.parent / "node_modules"
        if not node or not (modules / "@tesseract.js-data" / "chi_sim").is_dir():
            self.skipTest("requires local Node and the project npm installation")
        # Noto CJK stores Simplified Chinese at index 2 in the Linux font collection.
        fonts = (("msyh.ttc", 0), ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 2),
                 ("NotoSansSC-VF.ttf", 0))
        for filename, index in fonts:
            try:
                font = ImageFont.truetype(filename, 56, index=index)
                break
            except OSError:
                continue
        else:
            self.skipTest("requires fonts-noto-cjk or a supported Chinese system font")
        text = "提醒我提交材料并报修宿舍空调"
        screenshot = Image.new("RGB", (round(font.getlength(text)) + 80, 132), "white")
        ImageDraw.Draw(screenshot).text((40, 25), text, font=font, fill="black")
        with patch("image_extract.shutil.which", side_effect={"node": node}.get):
            response = self.post(encode(screenshot))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"text": text, "engine": "tesseract.js"})


if __name__ == "__main__":
    unittest.main()
