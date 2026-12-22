import base64
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import face_ticket


class FaceTicketTest(unittest.TestCase):
    def setUp(self):
        face_ticket.reset_for_tests()
        self.env = patch.dict(os.environ, {
            "CAMPUS_FACE_TICKET_KEY": base64.b64encode(bytes(range(32))).decode("ascii"),
        })
        self.env.start()
        self.now = 1_800_000_000
        self.expires = str(self.now + 30)
        self.nonce = "A" * 43
        self.uid = "s001"
        self.token = self.nonce + "." + self.expires + "." + face_ticket.signature(self.uid, self.nonce, self.expires)

    def tearDown(self):
        self.env.stop()
        face_ticket.reset_for_tests()

    def test_valid_ticket_is_bound_to_user_and_single_use(self):
        self.assertTrue(face_ticket.consume_local(self.uid, self.token, self.now))
        self.assertFalse(face_ticket.consume_local(self.uid, self.token, self.now))
        face_ticket.reset_for_tests()
        self.assertFalse(face_ticket.consume_local("s002", self.token, self.now))

    def test_tampered_expired_and_overlong_tickets_are_rejected(self):
        self.assertFalse(face_ticket.consume_local(self.uid, self.token[:-1] + "B", self.now))
        self.assertFalse(face_ticket.consume_local(self.uid, self.token, self.now + 31))
        far = str(self.now + 61)
        token = self.nonce + "." + far + "." + face_ticket.signature(self.uid, self.nonce, far)
        self.assertFalse(face_ticket.consume_local(self.uid, token, self.now))
        self.assertFalse(face_ticket.consume_local("", self.token, self.now))


if __name__ == "__main__":
    unittest.main()
