"""External dependency outage and recovery contract for authenticated writes."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

import app
import store


class DependencyRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = patch.object(store, "ROOT", Path(self.tmp.name))
        root.start()
        self.addCleanup(root.stop)
        store.init()

    def test_identity_and_redis_outages_return_503_then_recover_without_restart(self):
        class RecoveringIdentity:
            def __init__(self, **kwargs):
                self.calls = 0

            async def get(self, url, headers):
                self.calls += 1
                if self.calls <= 3:
                    raise httpx.ConnectError("identity offline")
                return httpx.Response(
                    200, json={"user": "alice"}, request=httpx.Request("GET", url)
                )

            async def aclose(self):
                pass

        class RecoveringRedis:
            def __init__(self):
                self.calls = 0

            async def eval(self, script, count, key):
                self.calls += 1
                if self.calls == 1:
                    raise ConnectionError("redis offline")
                return 1

        redis = RecoveringRedis()
        headers = {"Authorization": "Bearer valid-token"}
        path = f"/users/alice/scopes/course/documents/{uuid4()}?format=md"
        with patch.object(app, "PORTABLE", False), \
                patch.object(app.httpx, "AsyncClient", RecoveringIdentity), \
                patch.object(app, "get_redis", AsyncMock(return_value=redis)), \
                patch.object(store, "enqueue", return_value={"id": "fixture"}):
            with TestClient(app.app) as client:
                identity_down = client.put(path, headers=headers, content=b"# draft")
                redis_down = client.put(path, headers=headers, content=b"# draft")
                recovered = client.put(path, headers=headers, content=b"# draft")

        self.assertEqual(identity_down.status_code, 503)
        self.assertEqual(redis_down.status_code, 503)
        self.assertEqual(recovered.status_code, 202)
        self.assertEqual(redis.calls, 2)


if __name__ == "__main__":
    unittest.main()
