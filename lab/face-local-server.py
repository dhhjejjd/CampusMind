"""Windows-only front-end smoke server for the face-login entry.

This is deliberately a UI fixture. It serves the built webapp and returns the
realistic "not enrolled" response from /api/face/prepare. It never accepts a
photo, creates a session, or claims that face recognition succeeded.
"""
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
import argparse, json

ROOT = Path(__file__).resolve().parents[1] / "src" / "main" / "webapp"

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def _json(self, status, payload):
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        if self.path == "/api/face/prepare":
            self._json(200, {
                "state": "setup",
                "serverTime": 0,
                "message": "本地前端验收模式：尚未登记人脸"
            })
            return
        if self.path == "/api/face/login":
            self._json(503, {"error": "本地前端验收模式不执行真实人脸核验"})
            return
        self._json(404, {"error": "本地前端验收模式未提供此接口"})

    def do_GET(self):
        if self.path == "/api/face/manage":
            self._json(200, {"enrolled": False, "mode": "ui-fixture"})
            return
        super().do_GET()

    def log_message(self, fmt, *args):
        print(fmt % args, flush=True)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=18089)
    args = parser.parse_args()
    if not ROOT.exists():
        raise SystemExit(f"webapp not found: {ROOT}")
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"知行校园前端验收模式：http://127.0.0.1:{args.port}", flush=True)
    print("仅验证登录入口和状态提示，不执行真实人脸识别。按 Ctrl+C 停止。", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

if __name__ == "__main__":
    main()
