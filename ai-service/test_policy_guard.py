"""Internal guard contract and provenance checks against the public policy snapshot."""
import asyncio
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import app
from graph_index import PolicyGraphIndex
import policy_snapshot
from policy_snapshot import policy_index
import store


class PolicyIndexWarmupTests(unittest.TestCase):
    def test_lifespan_warms_verified_index_before_accepting_requests(self):
        # The production default is /data inside the container.  Keep this
        # lifecycle test hermetic so it also passes on runners where that
        # mount is intentionally absent or read-only.
        with tempfile.TemporaryDirectory() as root, \
                patch.object(store, "ROOT", Path(root)), \
                patch("policy_snapshot.policy_index", return_value=object()) as warm:
            with TestClient(app.app):
                pass
        warm.assert_called_once_with()


class PolicyGuardRouteTests(unittest.TestCase):
    path = "/internal/policy-guard"
    token = "gateway-fixture"
    leave = {"reason": "illness", "exam": False, "leaveDays": 3}

    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(store, "ROOT", Path(root)))
        self.enterContext(patch.object(app, "PORTABLE", False))
        self.enterContext(patch.dict(os.environ, {
            "INTERNAL_API_TOKEN": self.token, "INTERNAL_API_ALLOW_LOOPBACK": "1",
            "METRICS_TOKEN": "metrics-fixture",
        }))
        self.client = self.enterContext(TestClient(app.app))

    def post(self, kind, slots, **extra):
        return self.client.post(self.path, json={"kind": kind, "slots": slots, **extra},
                                headers={"X-Internal-Token": self.token})

    @patch("app.body")
    def test_gateway_token_required_before_reading_even_on_loopback(self, read):
        def check(*tokens):
            headers = [("Authorization", "Bearer " + self.token)]
            headers.extend(("X-Internal-Token", token) for token in tokens)
            return self.client.post(self.path, content=b"{", headers=headers).status_code

        self.assertEqual(check(), 401)
        self.assertEqual(check("metrics-fixture"), 403)
        self.assertEqual(check(self.token, self.token), 403)
        os.environ["INTERNAL_API_TOKEN"] = ""
        self.assertEqual(check(self.token), 503)
        read.assert_not_awaited()

    @patch("app._check_policy")
    def test_rejects_free_text_identity_raw_grades_duplicate_keys_and_slot_coercion(self, lookup):
        for change in ({"uid": "reader"}, {"scope": "course"}, {"question": "private"}):
            self.assertEqual(self.post("leave", self.leave, **change).status_code, 422)
        for slots in ({}, {"exam": True}, dict(self.leave, reason="unknown"), dict(self.leave, exam=1),
                      dict(self.leave, exam="true"), dict(self.leave, course="private"),
                      *(dict(self.leave, leaveDays=d) for d in (0, 8, True, 2.0, "2"))):
            self.assertEqual(self.post("leave", slots).status_code, 422)
        for slots in ({"rankBand": "top30"}, {"rankBand": "top20", "exceptionalEvidence": True},
                      {"rankBand": "top10", "rankPercent": 4, "exceptionalEvidence": False}):
            self.assertEqual(self.post("eligibility", slots).status_code, 422)
        self.assertEqual(self.post("repair", {"location": "private"}).status_code, 422)
        self.assertEqual(self.post("admin", {}).status_code, 422)
        response = self.client.post(self.path + "?scope=public", json={"kind": "todo", "slots": {}},
                                    headers={"X-Internal-Token": self.token})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.post("todo", {}, text="x" * 1024).status_code, 413)
        duplicate = b'{"kind":"leave","slots":{"exam":false,"exam":true,"reason":"other","leaveDays":2}}'
        self.assertEqual(self.client.post(self.path, content=duplicate,
                                          headers={"X-Internal-Token": self.token}).status_code, 422)
        lookup.assert_not_called()

    def matched(self, kind, slots, expected):
        response = self.post(kind, slots)
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        data = response.json()
        self.assertEqual(data["status"], "matched")
        self.assertEqual([row["clauseId"] for row in data["clauses"]], expected)
        for row in data["clauses"]:
            original = policy_index().clauses[row["clauseId"]]
            self.assertEqual(set(row), {"clauseId", "title", "article", "snippet"})
            self.assertEqual(row["title"], original["heading"])
            self.assertEqual(row["article"], original["article"])
            self.assertTrue(row["snippet"])
            self.assertIn(row["snippet"], original["text"])
        self.assertEqual(data["needsProof"], bool(data["proofReason"]))
        return data

    @patch("store.ready", side_effect=AssertionError("must never read private documents"))
    def test_public_index_illness_boundary_deferred_exam_and_no_private_or_document_writes(self, ready):
        index = policy_index()
        self.assertEqual(len(index.clauses), 1252)
        self.assertEqual(len({row["docId"] for row in index.clauses.values()}), 50)
        with patch.object(index, "search_adaptive_v2", wraps=index.search_adaptive_v2) as search:
            illness = self.matched("leave", self.leave, ["B247-002"])
            self.assertIn("二级甲等以上医院诊断", illness["proofReason"])
            self.assertNotIn("校医院", illness["proofReason"])
            self.assertIn("辅导员", illness["proofReason"])
            self.assertNotIn("主管领导", illness["proofReason"])
            deferred = self.matched("leave", dict(self.leave, exam=True, leaveDays=4),
                                    ["B247-002", "B053-023"])
            self.assertIn("主管领导", deferred["proofReason"])
            self.assertIn("考试前", deferred["proofReason"])
            personal = self.matched("leave", dict(self.leave, reason="other"), ["B247-003"])
            self.assertIn("书面申请", personal["proofReason"])
            self.assertIn("请假理由", personal["proofReason"])
            self.assertTrue(search.called)
        ready.assert_not_called()
        with store.db() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM doc").fetchone()[0], 0)
            for row in conn.execute("SELECT * FROM audit"):
                self.assertNotIn("illness", str(tuple(row)))
                self.assertNotIn(self.token, str(tuple(row)))

    def test_scholarship_exception_only_needs_proof_for_top_thirty_branch(self):
        for band, has_proof in (("top10", False), ("top30", False), ("top30", True), ("other", True)):
            with self.subTest(band=band, has_proof=has_proof):
                data = self.matched("eligibility", {"rankBand": band, "exceptionalEvidence": has_proof},
                                    ["scholar-7"])
                self.assertEqual(data["needsProof"], band == "top30")
                if band == "top30":
                    self.assertIn("审核盖章", data["proofReason"])
                    self.assertEqual("已声明" in data["proofReason"], has_proof)

    def test_missing_unrelated_expired_and_spoofed_hits_cannot_establish_requirements(self):
        empty = {"status": "no_match", "clauses": [], "needsProof": False, "proofReason": ""}
        for kind in ("space", "todo", "repair"):
            self.assertEqual(self.post(kind, {}).json(), empty)
        row = policy_index().clauses["B247-002"]
        for clauses in ([], [dict(row, until="2018")], [dict(row, until="2017-09-01")],
                        [dict(row, effectiveYear=2999)], [dict(row, text="学生请假无需证明材料。")]):
            index = PolicyGraphIndex([], clauses)
            with patch("policy_snapshot.policy_index", return_value=index):
                self.assertEqual(self.post("leave", self.leave).json(), empty)
        with patch.object(policy_index(), "search_adaptive_v2",
                          return_value={"evidence": [dict(row, clauseId="fabricated"), dict(row, text="fake")]}):
            self.assertEqual(self.post("leave", self.leave).json(), empty)

    def test_dependency_failure_is_explicit_without_leaking_payload(self):
        unavailable = {"status": "unavailable", "clauses": [], "needsProof": False, "proofReason": ""}
        with patch("policy_snapshot.policy_index", side_effect=ValueError("private")), \
                self.assertLogs("campus.ai") as logs:
            self.assertEqual(self.post("leave", self.leave).json(), unavailable)
        self.assertNotIn("private", str(logs.output))

    def test_unverified_snapshot_cannot_become_a_cached_authority(self):
        with tempfile.TemporaryDirectory() as folder:
            bad = Path(folder) / "policy.json"
            bad.write_text('{"facts":[],"clauses":[],"aliases":{}}', encoding="utf8")
            with patch.object(policy_snapshot, "_index", None), patch.object(policy_snapshot, "_FILE", bad), \
                    self.assertLogs("campus.ai"):
                response = self.post("leave", self.leave)
                self.assertEqual(response.json(), {
                    "status": "unavailable", "clauses": [], "needsProof": False, "proofReason": "",
                })
                self.assertIsNone(policy_snapshot._index)

    def test_timeout_returns_unavailable(self):
        unavailable = {"status": "unavailable", "clauses": [], "needsProof": False, "proofReason": ""}
        real = app.run_in_threadpool

        async def stalled(function, *args):
            if function is app._check_policy:
                await asyncio.sleep(5)
            return await real(function, *args)
        with patch.object(app, "_POLICY_GUARD_TIMEOUT", 0.015), \
                patch.object(app, "run_in_threadpool", new=stalled), \
                self.assertLogs("campus.ai"):
            self.assertEqual(self.post("leave", self.leave).json(), unavailable)


if __name__ == "__main__":
    unittest.main()
