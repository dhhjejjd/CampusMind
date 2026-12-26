"""Offline schedule and result checks for dualnode_reads.py. No services needed."""
from collections import Counter
import gzip
import hashlib
from pathlib import Path
import json
import unittest

if __package__:
    from . import dualnode_reads as bench
else:
    import dualnode_reads as bench


class BenchmarkTests(unittest.TestCase):
    def test_receipts_match_schedule_and_elapsed_time(self):
        directory = Path(__file__).resolve().parents[1] / "competition/dualnode"
        old = json.loads((directory / "bench347-dualnode-authenticated.json").read_bytes())
        raw = (json.dumps(old["original"], indent=2) + "\n").replace("\n", "\r\n").encode()
        self.assertEqual(old["receipt_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(old["original"]["suites"][1]["rps_http200"], 705.7)
        for filename, schedule in (("balanced.json", "balanced"), ("historical-replay.json", "historical")):
            report = json.loads((directory / filename).read_bytes())
            self.assertEqual(report["schedule"], schedule)
            for suite, total in zip(report["suites"], (2400, 1200), strict=True):
                self.assertEqual(suite["status_counts"], {"200": total})
                self.assertEqual(suite["attempts"], total)
                self.assertEqual(suite["validated"], total)
                self.assertEqual(suite["validated_rps"], round(total * 1e9 / suite["elapsed_ns"], 2))
                self.assertEqual(sum(r["valid"] for rows in suite["paths"].values() for r in rows), total)
                if schedule == "balanced":
                    for path, rows in suite["paths"].items():
                        self.assertEqual([row["node"] for row in rows], [1, 2])
                        for row in rows:
                            self.assertEqual(row["valid"], total // (2 * len(suite["paths"])))
                            self.assertEqual(row["accounts"], 3 if path == bench.PLAN else 10)

    def test_old_schedule_couples_endpoint_node_and_account(self):
        rows = list(bench.schedule(bench.MIXED, 1200, range(10), range(7, 10), True))
        for index, path in enumerate(bench.MIXED):
            matches = [(n, u) for n, p, u in rows if p == path]
            self.assertEqual({index % 2}, {n for n, _ in matches})
            self.assertEqual(3 if path == bench.PLAN else 5, len(set(matches)))
            self.assertEqual(300, len(matches))
        self.assertEqual(10, len({u for _, _, u in rows}))

    def test_balanced_schedule_checks_every_node_and_eligible_account(self):
        for paths, count in ((bench.MIXED, 1200), ((bench.BOARD,), 2400)):
            jobs = Counter(bench.schedule(paths, count, range(10), range(7, 10)))
            for node in range(2):
                for path in paths:
                    eligible = range(7, 10) if path == bench.PLAN else range(10)
                    for user in eligible:
                        self.assertEqual(count // len(paths) // 2 // len(eligible),
                                         jobs[node, path, user])
            self.assertEqual(count, sum(jobs.values()))

    def test_successful_transport_does_not_prove_correct_content(self):
        plan = {"owner": "A", "revision": 0, "saved": []}
        packed = gzip.compress(json.dumps(plan).encode())
        self.assertTrue(bench.valid(bench.PLAN, bench.body("gzip", packed), "A"))
        self.assertFalse(bench.valid(bench.PLAN, plan, "B"))
        self.assertFalse(bench.valid(bench.ME, {"user": "B"}, "A"))
        self.assertFalse(bench.valid(bench.STATE, {"events": [], "entries": []}, "A"))
        self.assertFalse(bench.valid(bench.HISTORY, {"error": "denied"}, "A"))
        with self.assertRaises(gzip.BadGzipFile):
            bench.body("gzip", b"not a compressed response")


if __name__ == "__main__":
    unittest.main()
