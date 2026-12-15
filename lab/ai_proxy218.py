"""Probe the real Nginx rewrite against a disposable loopback receiver."""
import argparse
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time

from balancer import POLICIES, portable, render


class Receiver(BaseHTTPRequestHandler):
    def do_PUT(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        self.send_response(202 if self.path == "/users/sample/scopes/course/documents/test?format=txt"
                           and body == b"fixture" else 400)
        self.end_headers()

    def log_message(self, *args):
        pass


def probe(config, executable, receiver):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name in ("temp", "logs"):
            (folder / name).mkdir()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        backend = f"127.0.0.1:{receiver.server_port}"
        conf = portable(config).replace("listen 80;", f"listen 127.0.0.1:{port};")
        for label in ("ai-service:8000", "web1:8080", "web2:8080"):
            conf = conf.replace(label, backend)
        (folder / "probe.conf").write_bytes(conf.encode())
        args = [str(executable.resolve()), "-p", folder.as_posix()+"/", "-c", "probe.conf"]
        proc = subprocess.Popen(args + ["-g", "daemon off;"], cwd=tmp,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            for _ in range(80):
                if proc.poll() is not None:
                    raise RuntimeError("Nginx startup failed")
                try:
                    with socket.create_connection(("127.0.0.1",port), timeout=1):
                        break
                except OSError:
                    time.sleep(.05)
            client = HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                client.request("PUT", "/ai/users/sample/scopes/course/documents/test?format=txt", b"fixture")
                return client.getresponse().status
            finally:
                client.close()
        finally:
            if proc.poll() is None:
                subprocess.run(args+["-s","stop"], cwd=tmp, check=True,
                               creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                proc.wait(timeout=10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("nginx", type=Path)
    opts = parser.parse_args()
    template = (Path(__file__).resolve().parents[1]/"nginx.conf").read_text("utf8")
    with HTTPServer(("127.0.0.1",0), Receiver) as server:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            for policy in POLICIES:
                status = probe(render(template,policy), opts.nginx, server)
                if status != 202:
                    raise RuntimeError(f"{policy}: upload returned {status}")
                print("PASS AI upload path, query and body", policy, status)
        finally:
            server.shutdown()
