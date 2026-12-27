"""Offline regression tests with public synthetic responses only."""
import json
import unittest
from unittest.mock import patch

import route_fresh as routing


class RoutingEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads(routing.RECEIPT.read_text("utf8"), object_pairs_hook=routing.strict_object)

    def test_full_java_comparison(self):
        metrics = routing.verify(self.payload)
        for arm, expected in [("rules", (12, 0, 108)), ("first", (87, 6, 27)),
                              ("model", (79, 6, 35)), ("hybrid", (79, 0, 41))]:
            self.assertEqual(tuple(metrics[arm][k] for k in ("correct", "wrong", "manual")), expected)
        self.assertEqual(metrics["model"]["calls"], 120)
        self.assertEqual(metrics["hybrid"]["calls"], 101)
        self.assertEqual(len(metrics["nonContiguous"]), 5)

    def test_bad_provenance_cannot_pass(self):
        for key in ("source", "corpus", "kind", "modelRequested"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                routing.verify({**self.payload, key: "incorrect"})
        rows = self.payload["rows"]
        for change in (dict(status=503), dict(model="unknown"), dict(responseHash="0"*64),
                       dict(alternative=None), dict(first="other"), dict(inputTokens=-1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                routing.measure([{**rows[0], **change}, *rows[1:]])
        for bad in (rows[:-1], rows[::-1], [rows[0]] * 120):
            with self.assertRaises(ValueError):
                routing.measure(bad)
        with patch.object(routing, "measure", return_value={}), self.assertRaises(ValueError):
            routing.verify(self.payload)

    def test_invalid_quote_and_duplicate_fields(self):
        case = routing.replay.cases()[0]
        row = self.payload["rows"][0]
        for span in ([-1, 2], [True, 1], [2, 0], [0, 1], [0, len(case["text"]) + 1]):
            with self.subTest(span=span), self.assertRaises(ValueError):
                routing.reconstruct(case, {**row, "alternative": span})
        with self.assertRaises(ValueError):
            json.loads('{"first":"or","first":"and"}', object_pairs_hook=routing.strict_object)


if __name__ == "__main__":
    unittest.main()
