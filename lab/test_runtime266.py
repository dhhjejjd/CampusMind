import json
from pathlib import Path
import tempfile
import unittest

try:
    from lab.runtime266 import SCHEMA, main, render_markdown, validate
except ModuleNotFoundError:
    from runtime266 import SCHEMA, main, render_markdown, validate


COMMIT = "a" * 40


def manifest(*metrics):
    return {"schema": SCHEMA, "commit": COMMIT, "environment": "isolated H2 + Tomcat", "metrics": list(metrics)}


def measured(name, value=1.2, evidence_class="local_measurement", **extra):
    item = {
        "name": name,
        "state": "measured",
        "value": value,
        "unit": "ms",
        "evidence_class": evidence_class,
        "source": "work/evidence.json",
    }
    if evidence_class != "production_observation":
        item["command"] = "python -B lab/test_runtime266.py"
    item.update(extra)
    return item


class RuntimeTests(unittest.TestCase):
    def test_pending_and_skipped_are_explicit_and_never_carry_values(self):
        report = validate(
            manifest(
                {
                    "name": "production_p95",
                    "state": "pending",
                    "evidence_class": "production_observation",
                    "source": "not collected",
                    "command": "deploy-check --pending",
                },
                {"name": "real_device", "state": "skipped", "source": "no device"},
            )
        )
        self.assertEqual(report["status"], "pending_evidence")
        self.assertEqual(report["counts"], {"pending": 1, "skipped": 1})
        self.assertEqual(report["evidence_counts"], {})
        self.assertEqual(report["declared_evidence_counts"], {"production_observation": 1})
        first = report["metrics"][0]
        self.assertEqual(first["command"], "deploy-check --pending")
        with self.assertRaises(ValueError):
            validate(
                manifest(
                    {
                        "name": "production_p95",
                        "state": "pending",
                        "source": "not collected",
                        "value": 1,
                    }
                )
            )

    def test_measured_values_need_commit_unit_source_class_and_finite_number(self):
        base = measured("local_p95")
        self.assertEqual(validate(manifest(base))["status"], "ready_for_review")
        for field in ("unit", "source", "evidence_class"):
            with self.subTest(field=field):
                bad = dict(base)
                bad.pop(field)
                with self.assertRaises(ValueError):
                    validate(manifest(bad))
        for value in (float("nan"), float("inf"), -1, True):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    validate(manifest({**base, "value": value}))
        with self.assertRaises(ValueError):
            validate({**manifest(base), "commit": "abc123"})
        with self.assertRaises(ValueError):
            validate(manifest(base, {**base}))

    def test_claims_are_partitioned_by_evidence_class(self):
        report = validate(
            manifest(
                measured("prod", evidence_class="production_observation"),
                measured("local"),
                measured("synthetic", evidence_class="synthetic_evaluation"),
                measured("contract", evidence_class="mock_contract"),
                {
                    "name": "forecast",
                    "state": "estimated",
                    "value": 1800,
                    "unit": "ms",
                    "evidence_class": "model_estimate",
                    "source": "latency model",
                },
            )
        )
        scopes = report["claim_scopes"]
        self.assertEqual(scopes["production_observation"], ["prod"])
        self.assertEqual(scopes["local_execution"], ["local"])
        self.assertEqual(scopes["synthetic_evaluation"], ["synthetic"])
        self.assertEqual(scopes["contract_verification"], ["contract"])
        self.assertEqual(scopes["derived_estimate"], ["forecast"])
        self.assertNotIn("synthetic", scopes["local_execution"])
        self.assertEqual(set(scopes["production_observation"]), {"prod"})
        for name in ("local", "synthetic", "contract", "forecast"):
            self.assertNotIn(name, scopes["production_observation"])
        self.assertEqual(report["evidence_counts"]["model_estimate"], 1)

    def test_provenance_cannot_be_promoted_by_state(self):
        with self.assertRaises(ValueError):
            validate(
                manifest(
                    {
                        "name": "forecast",
                        "state": "measured",
                        "value": 1,
                        "unit": "ms",
                        "evidence_class": "model_estimate",
                        "source": "formula",
                    }
                )
            )
        with self.assertRaises(ValueError):
            validate(
                manifest(
                    {
                        "name": "fake_estimate",
                        "state": "estimated",
                        "value": 1,
                        "unit": "ms",
                        "evidence_class": "synthetic_evaluation",
                        "source": "results.json",
                        "command": "python run.py",
                    }
                )
            )
        report = validate(
            manifest(measured("synthetic", evidence_class="synthetic_evaluation"))
        )
        self.assertEqual(report["claim_scopes"]["synthetic_evaluation"], ["synthetic"])
        self.assertEqual(report["claim_scopes"]["production_observation"], [])

    def test_reproducible_classes_require_a_command(self):
        for evidence_class in ("local_measurement", "synthetic_evaluation", "mock_contract"):
            with self.subTest(evidence_class=evidence_class):
                item = measured("metric", evidence_class=evidence_class)
                item.pop("command")
                with self.assertRaises(ValueError):
                    validate(manifest(item))

    def test_markdown_is_stable_and_separates_all_classes(self):
        report = validate(
            manifest(
                measured(r"local\|p95"),
                measured("accuracy", 0.68, "synthetic_evaluation", unit="ratio"),
                measured("contract", evidence_class="mock_contract"),
                {
                    "name": "remote_p95",
                    "state": "pending",
                    "evidence_class": "production_observation",
                    "source": "deferred",
                    "command": "remote-check --pending",
                },
            )
        )
        first = render_markdown(report)
        self.assertEqual(first, render_markdown(report))
        self.assertIn("## 本地执行测量", first)
        self.assertIn("## 合成评测", first)
        self.assertIn("## 模拟契约检查", first)
        self.assertIn(r"local\\\|p95", first)
        self.assertIn("python -B lab/test_runtime266.py", first)
        self.assertIn(
            "|remote_p95|pending|production_observation|deferred|remote-check --pending|",
            first,
        )
        local_section = first.split("## 本地执行测量", 1)[1].split("## 合成评测", 1)[0]
        self.assertNotIn("accuracy", local_section)

    def test_text_rejects_line_separators_and_hidden_format_controls(self):
        for value in ("bad\u2028line", "bad\u2029line", "bad\u202eorder", "bad\x7f"):
            with self.subTest(value=repr(value)):
                item = measured("metric")
                item["source"] = value
                with self.assertRaises(ValueError):
                    validate(manifest(item))

    def test_cli_rejects_invalid_manifest_without_a_report(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.json"
            path.write_text(json.dumps({"schema": "wrong"}), encoding="utf-8")
            self.assertEqual(main([str(path)]), 2)


if __name__ == "__main__":
    unittest.main()
