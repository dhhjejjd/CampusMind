"""Focused tests for gateway207 retry classification."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from gateway207 import (
    ci_network,
    compose_project_name,
    diagnostic,
    retryable_docker_failure,
    run_with_retry,
)

class GatewayRetryTests(unittest.TestCase):
    def test_transient_runtime_and_pull_failures_retry(self):
        self.assertTrue(retryable_docker_failure(125, "Cannot connect to the Docker daemon"))
        self.assertTrue(retryable_docker_failure(125, "error pulling image: TLS handshake timeout"))
        self.assertTrue(retryable_docker_failure(125, "toomanyrequests: rate limit"))

    def test_config_failures_do_not_retry(self):
        self.assertFalse(retryable_docker_failure(1, "host not found in upstream"))
        self.assertFalse(retryable_docker_failure(1, "duplicate directive"))
        self.assertFalse(retryable_docker_failure(125, "unknown directive \"foo\""))
        self.assertFalse(retryable_docker_failure(125, "manifest unknown: image not found"))
        self.assertFalse(retryable_docker_failure(125, "pull access denied for nginx"))

    def test_retry_is_three_total_attempts_with_bounded_backoff(self):
        calls = []
        sleeps = []
        results = [SimpleNamespace(returncode=125, stdout="connection reset by peer"),
                   SimpleNamespace(returncode=125, stdout="i/o timeout"),
                   SimpleNamespace(returncode=1, stdout="upstream down")]
        with patch('gateway207.capture', side_effect=lambda *args: calls.append(args) or results.pop(0)):
            result, attempts = run_with_retry(['docker'], '.', sleeps.append)
        self.assertEqual(attempts, 3)
        self.assertEqual(len(calls), 3)
        self.assertEqual(sleeps, [1, 3])
        self.assertEqual(result.returncode, 1)

    def test_fatal_docker_message_stops_without_wait(self):
        calls, sleeps = [], []
        result = SimpleNamespace(returncode=125, stdout="manifest unknown")
        with patch('gateway207.capture', side_effect=lambda *args: calls.append(args) or result):
            result, attempts = run_with_retry(['docker'], '.', sleeps.append)
        self.assertEqual(attempts, 1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(sleeps, [])

    def test_diagnostic_preserves_safe_categories(self):
        self.assertEqual(diagnostic("host not found in upstream"), "upstream-dns")
        self.assertEqual(diagnostic("TLS handshake timeout"), "docker-runtime")

    def test_compose_project_name_is_scoped_and_validated(self):
        with patch.dict('os.environ', {'COMPOSE_PROJECT_NAME': 'campus_123'}, clear=False):
            self.assertEqual(compose_project_name(), 'campus_123')
        with patch.dict('os.environ', {'COMPOSE_PROJECT_NAME': 'bad/project'}, clear=False):
            with self.assertRaises(SystemExit):
                compose_project_name()

    def test_ci_network_is_run_scoped_and_trusts_only_its_subnet(self):
        first = ci_network("1")
        second = ci_network("2")
        self.assertEqual(first["CAMPUS_SUBNET"], "192.168.2.0/24")
        self.assertEqual(first["CAMPUS_TRUSTED_PROXY_IPS"],
                         "127.0.0.1,::1,192.168.2.0/24")
        self.assertNotEqual(first["CAMPUS_SUBNET"], second["CAMPUS_SUBNET"])
        self.assertEqual(ci_network("250")["CAMPUS_SUBNET"], "192.168.1.0/24")
        with self.assertRaises(SystemExit):
            ci_network("0")

if __name__ == '__main__':
    unittest.main()
