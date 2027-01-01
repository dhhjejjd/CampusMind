from __future__ import annotations

import json
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import patch

from . import run_docker_cluster_bench as bench
from . import verify_docker_cluster_bench as verify


class DockerClusterBenchTests(unittest.TestCase):
    def test_read_and_write_totals_include_status_distribution(self):
        with patch.object(bench, "request_json", return_value={"status": 200, "latencyMs": 1.0}):
            reads, samples = bench.measure_reads("http://127.0.0.1", {"student": "test"}, 2, 2)
        writes = bench.summarize_writes([
            {"route": "preview", "status": 200, "latencyMs": 1.0},
            {"route": "confirm", "status": 409, "latencyMs": 2.0},
        ])
        self.assertEqual(reads["statusDistribution"], bench.status_distribution(samples))
        self.assertEqual(writes["statusDistribution"]["409"], 1)
        for summary in (reads, writes):
            self.assertEqual(sum(summary["statusDistribution"].values()), summary["totalRequests"])

    def test_percentiles_use_nearest_rank(self):
        self.assertEqual(bench.nearest_percentile([1, 2, 3, 4], 50), 2.0)
        self.assertEqual(bench.nearest_percentile([1, 2, 3, 4], 95), 4.0)
        self.assertIsNone(bench.nearest_percentile([], 95))
        samples = [{"status": 200}, {"status": 409}, {"status": 429}, {"status": 503}, {"status": 404}]
        self.assertEqual(bench.status_distribution(samples), {"200": 1, "409": 1, "429": 1, "5xx": 1, "other": 1})

    def test_accounts_normalize_without_logging_passwords(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "accounts.json"
            path.write_text(json.dumps({"accounts": {"student-a": "pw-a", "student-b": "pw-b"}}), encoding="utf-8")
            rows = bench.load_accounts(path)
        self.assertEqual([row["user"] for row in rows], ["student-a", "student-b"])
        # The runner needs the password in memory for the login request.  The
        # privacy guarantee is enforced on the receipt, which never serializes
        # this normalized list.
        self.assertEqual([row["password"] for row in rows], ["pw-a", "pw-b"])

    def test_login_payload_uses_form_encoding(self):
        payload = urllib.parse.urlencode({"user": "student-a", "password": "p&w=1"})
        self.assertEqual(urllib.parse.parse_qs(payload), {"user": ["student-a"], "password": ["p&w=1"]})

    def test_pending_receipt_is_accepted_and_measured_requires_replication(self):
        pending = {
            "schemaVersion": 1,
            "kind": "docker-cluster-live-benchmark",
            "status": "pending_external",
            "statusReason": "docker_unavailable",
            "topology": {"observedServices": []},
            "database": {"engine": "mysql", "replicationConfirmed": False},
            "metrics": None,
            "dockerStats": None,
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "receipt.json"
            path.write_text(json.dumps(pending), encoding="utf-8")
            self.assertEqual(verify.verify_receipt(path)["status"], "pending_external")
        measured = dict(pending, status="measured", statusReason="real Docker request run completed")
        with self.assertRaises(AssertionError):
            verify.verify_measured(measured)

    def test_receipt_verifier_rejects_credentials_and_local_paths(self):
        pending = {
            "schemaVersion": 1,
            "kind": "docker-cluster-live-benchmark",
            "status": "pending_external",
            "statusReason": "not measured",
            "topology": {"observedServices": [], "debugPassword": "should-never-be-here"},
            "database": {"engine": "mysql", "replicationConfirmed": False},
            "metrics": None,
            "dockerStats": None,
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "receipt.json"
            path.write_text(json.dumps(pending), encoding="utf-8")
            with self.assertRaises(AssertionError):
                verify.verify_receipt(path)


if __name__ == "__main__":
    unittest.main()
