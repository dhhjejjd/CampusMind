import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

import app
import store


class FaceInternalBoundaryTest(unittest.TestCase):
    def test_authentication_precedes_single_use_proof(self):
        env = {"INTERNAL_API_TOKEN": "", "METRICS_TOKEN": "metrics-fixture",
               "INTERNAL_API_ALLOW_LOOPBACK": "1"}
        with tempfile.TemporaryDirectory() as tmp, patch.object(store, "ROOT", Path(tmp)), \
                patch.dict(os.environ, env), patch.object(app, "PORTABLE", False), \
                patch.object(app, "get_redis", new_callable=AsyncMock) as redis, \
                patch("face.verify", return_value={"matched": True}) as verify, \
                TestClient(app.app, client=("127.0.0.1", 12345)) as client:
            def check(*extra):
                headers = [("Authorization", "Bearer " + "A" * 43),
                           ("X-Campus-Internal-Call", "face-login-v1")]
                headers.extend(("X-Internal-Token", value) for value in extra)
                return client.post("/internal/face-check", headers=headers, content=b"fixture").status_code

            self.assertEqual(check("metrics-fixture"), 503)
            os.environ["INTERNAL_API_TOKEN"] = "gateway-fixture"
            self.assertEqual(check(), 401)
            self.assertEqual(check("metrics-fixture"), 403)
            self.assertEqual(check("gateway-fixture", "other"), 403)
            redis.assert_not_awaited()
            verify.assert_not_called()
            redis.return_value.getdel.side_effect = [b"alice", None]
            self.assertEqual(check("gateway-fixture"), 200)
            self.assertEqual(check("gateway-fixture"), 401)
            verify.assert_called_once_with("alice", b"fixture")

            with patch("face_ticket.consume_local", side_effect=[True, False]) as consume:
                headers = {"X-Campus-Face-User": "alice", "X-Campus-Face-Ticket": "fixture"}
                def local():
                    return client.post("/internal/face-check", headers=headers, content=b"fixture").status_code
                self.assertEqual(local(), 401)
                consume.assert_not_called()
                headers["X-Internal-Token"] = "gateway-fixture"
                self.assertEqual(local(), 200)
                self.assertEqual(local(), 401)
                self.assertEqual(verify.call_count, 2)
