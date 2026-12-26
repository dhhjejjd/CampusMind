import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

import app


def request(marker="face-login-v1", host="127.0.0.1"):
    return SimpleNamespace(
        headers={"X-Campus-Internal-Call": marker} if marker is not None else {},
        client=SimpleNamespace(host=host),
    )


class FaceInternalBoundaryTest(unittest.TestCase):
    def test_marker_and_private_peer_are_required_without_deploy_token(self):
        with patch.dict(os.environ, {"INTERNAL_API_TOKEN": "", "METRICS_TOKEN": ""}, clear=False):
            self.assertTrue(app.require_face_internal(request()))
            with self.assertRaises(HTTPException):
                app.require_face_internal(request(marker=None))
            with self.assertRaises(HTTPException):
                app.require_face_internal(request(host="8.8.8.8"))

    def test_configured_token_takes_precedence(self):
        with patch.dict(os.environ, {"INTERNAL_API_TOKEN": "test-secret", "METRICS_TOKEN": ""}, clear=False):
            with self.assertRaises(HTTPException) as denied:
                app.require_face_internal(request())
            self.assertEqual(denied.exception.status_code, 401)
            supplied = request()
            supplied.headers["X-Internal-Token"] = "test-secret"
            self.assertTrue(app.require_face_internal(supplied))


if __name__ == "__main__":
    unittest.main()
