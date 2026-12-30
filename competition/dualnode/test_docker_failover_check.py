"""In-memory contract fixtures only. Nothing here publishes a measured receipt."""
import json
import io
from contextlib import redirect_stderr
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from . import run_docker_failover_check as runner
from . import verify_docker_failover_check as verify


def state(down=False):
    return {"gateway": {"state": "running", "health": ""},
            "web1": {"state": "running", "health": "healthy"},
            "web2": {"state": "exited", "health": ""} if down else {"state": "running", "health": "healthy"}}


def projection(**fields):
    body = dict(events=[], entries=[], venues=[], trend=[], recent=[], mode="分布式", updated=1)
    body.update(fields)
    return json.dumps(body).encode()


def public_event(**fields):
    row = dict(id=1, title="Talk", place="Hall", venue_id=None, floor_no=None, room_name=None,
               starts=600, ends=900, deadline=500, capacity=10, revision=1, phase="live",
               register_at=0, booked=2, arrived=1, waiting=0, offered=0, registration_state="closed")
    row.update(fields)
    return row


def fixture():
    rows = []
    for i in range(16):
        node = "web1" if 5 <= i < 9 or i % 2 == 0 else "web2"
        rows.append({"seq": i, "route": verify.SCHEDULE[i % 4], "startUs": i * 1_000_000,
                     "latencyUs": 42_000 if i == 4 else 8000, "status": 503 if i == 4 else 200,
                     "node": None if i == 4 else node, "bodyValid": i != 4})
    ev = {"before": state(), "stopped": state(True), "restored": state(), "samples": rows,
          "clock": {"stopUs": 3_800_000, "stoppedUs": 4_800_000, "startUs": 8_500_000,
                    "healthyUs": 11_100_000, "endUs": 15_500_000}}
    return {"status": "measured", "schema": "campus-docker-failover-v1", "evidence": ev,
            "sha256": verify.digest(ev), "metrics": verify.replay(ev)}


class DockerFailoverCheckTests(unittest.TestCase):
    def read(self, value):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.json"
            path.write_text(value if type(value) is str else json.dumps(value), encoding="utf-8")
            return verify.verify_receipt(path)

    def test_no_daemon_or_missing_container_only_returns_pending(self):
        log = io.StringIO()
        with redirect_stderr(log), patch.object(runner.shutil, "which", return_value=None), \
                patch.object(runner, "command") as shell:
            self.assertEqual(self.read(runner.run(None)), {"status": "pending_external", "metrics": None})
            shell.assert_not_called()
        with redirect_stderr(log), patch.object(runner, "Stack") as stack:
            stack.return_value.wait.side_effect = RuntimeError()
            self.assertEqual(runner.run(None), verify.PENDING)
            stack.return_value.action.assert_not_called()
        self.assertEqual(log.getvalue().count("Docker preflight unavailable"), 2)

    def test_malformed_compose_output_does_not_pass_as_pending(self):
        with patch.object(runner, "Stack") as stack:
            stack.return_value.wait.side_effect = ValueError("unexpected output")
            with self.assertRaises(ValueError):
                runner.run(None)
            stack.return_value.action.assert_not_called()

    def test_remote_daemon_rejected_before_inspection(self):
        with patch.dict(runner.os.environ, {"DOCKER_HOST": "tcp://example.invalid", "DOCKER_CONTEXT": ""}), \
                patch.object(runner.shutil, "which", return_value="docker"), patch.object(runner, "command") as shell:
            with self.assertRaises(RuntimeError):
                runner.local_daemon()
            shell.assert_not_called()

    def test_no_ambiguous_or_unknown_states_accepted_as_stopped_or_ready(self):
        stack = runner.Stack.__new__(runner.Stack)
        stack.compose, stack.ids = ["docker", "compose"], {}
        row = {"ID": "a" * 12, "Project": runner.PROJECT, "Service": "web1", "State": "running"}
        for rows in ([], [row], [row, row], [dict(row, Project="other")]):
            with patch.object(runner, "command", return_value=json.dumps(rows)) as cmd:
                with self.assertRaises(RuntimeError):
                    stack.snapshot()
                self.assertIn("--all", cmd.call_args.args[0])
        with patch.object(runner, "command", side_effect=RuntimeError("unavailable")):
            with self.assertRaises(RuntimeError):
                stack.wait(stopped=True)
        for health in ("starting", "", "unhealthy"):
            current = state()
            current["web2"]["health"] = health
            self.assertFalse(verify.healthy(current))
            self.assertFalse(verify.healthy(current, stopped=True))
        current = state(True)
        current["web2"]["health"] = "healthy"
        self.assertTrue(verify.healthy(current, stopped=True))
        self.assertFalse(verify.healthy(current))

    def test_stop_error_and_interrupted_sampling_both_restart_and_recheck(self):
        for at_stop in (True, False):
            stack = Mock()
            if at_stop:
                stack.action.side_effect = [KeyboardInterrupt, None]
            with self.assertRaises(KeyboardInterrupt):
                with runner.outage(stack, {}, lambda: 1, {}):
                    raise KeyboardInterrupt
            self.assertEqual([call.args[0] for call in stack.action.call_args_list], ["stop", "start"])
            stack.wait.assert_called_with()

    def test_failed_recovery_cannot_be_silently_labelled_pending(self):
        stack = Mock()
        stack.action.side_effect = [None, RuntimeError()]
        with self.assertRaisesRegex(RuntimeError, "restart unconfirmed"):
            with runner.outage(stack, {}, lambda: 1, {}):
                pass

    def test_gateway_must_return_valid_distributed_projection_and_node(self):
        with patch.object(runner.http.client, "HTTPConnection") as http:
            response = http.return_value.getresponse.return_value
            response.status = 200
            response.getheader.side_effect = {"X-Node": "web1"}.get
            for mode in ("本机集成", "分布式"):
                response.read.return_value = projection(mode=mode)
                result = runner.request(18880, "/api/state")
                self.assertEqual(verify.success(result), mode == "分布式")
            response.getheader.side_effect = {"X-Node": "unknown"}.get
            self.assertFalse(verify.success(runner.request(18880, "/api/board")))
            response.read.return_value = b"<html></html>"
            self.assertFalse(runner.request(18880, "/api/state")["bodyValid"])
            http.return_value.request.side_effect = TimeoutError()
            self.assertEqual(runner.request(18880, "/api/board")["status"], 0)

    def test_bad_numeric_values_or_deep_json_do_not_interrupt_later_observations(self):
        with patch.object(runner.http.client, "HTTPConnection") as http:
            response = http.return_value.getresponse.return_value
            response.status = 200
            response.getheader.side_effect = {"X-Node": "web2"}.get
            data = projection(entries=[{"venue_id": "one", "venue_name": "Hall", "n": 123}])
            invalid = [data.replace(b"123", t) for t in (b"NaN", b"Infinity", b"-Infinity", b"1e999")]
            invalid.append(b"[" * 2000 + b"]" * 2000)
            response.read.side_effect = [*invalid, data]
            for n in range(len(invalid)):
                with self.subTest(n=n):
                    self.assertEqual(runner.request(18880, "/api/board"),
                                     {"status": 200, "node": "web2", "bodyValid": False})
            self.assertTrue(verify.success(runner.request(18880, "/api/state")))

    def test_rejects_incomplete_oversized_or_private_board_responses(self):
        res = Mock()
        res.getheader.return_value = None
        data = projection(venues=[{"id": "one", "name": "Hall"}])
        res.read.return_value = data.ljust(runner.BODY_LIMIT)
        self.assertTrue(runner.valid_projection(res))
        for body in (data.ljust(runner.BODY_LIMIT + 1), projection(student="private"),
                     projection(entries=[{"venue_id": "one", "venue_name": "Hall", "n": 0, "uid": "x"}])):
            res.read.return_value = body
            self.assertFalse(runner.valid_projection(res))
        res.read.return_value = data
        for advertised in (len(data) + 1, len(data) - 1, runner.BODY_LIMIT + 1):
            res.getheader.return_value = str(advertised)
            self.assertFalse(runner.valid_projection(res))

    def test_public_projection_allows_empty_lists_and_nullable_joins(self):
        response = Mock()
        response.getheader.return_value = None
        response.read.return_value = projection()
        self.assertTrue(runner.valid_projection(response))
        for status in ("closed", "scheduled", "open"):
            response.read.return_value = projection(
                events=[public_event(registration_state=status),
                        public_event(id=2, venue_id="hall", floor_no=1, room_name="")],
                venues=[{"id": "hall", "name": "Hall"}],
                entries=[{"venue_id": None, "venue_name": "Hall", "n": 1}],
                recent=[{"place": "Hall", "at_time": 620, "n": 1}],
                trend=[{"bucket": 600, "n": 1}])
            self.assertTrue(runner.valid_projection(response))

    def test_public_projection_rejects_wrong_types_and_impossible_counts(self):
        response = Mock()
        response.getheader.return_value = None
        bad = [
            ("events", dict.fromkeys(public_event())),
            ("venues", {"id": 1, "name": "Hall"}),
            ("venues", {"id": "a", "name": False}),
            ("venues", {"id": " ", "name": "Hall"}),
            ("entries", {"venue_id": False, "venue_name": "Hall", "n": 1}),
            ("recent", {"place": 42, "at_time": 620, "n": 1}),
            ("recent", {"place": "Hall", "at_time": None, "n": 1}),
            ("trend", {"bucket": 601, "n": 1}),
            ("trend", {"bucket": False, "n": 1}),
        ]
        for name, row in (("entries", {"venue_id": None, "venue_name": "Hall"}),
                          ("recent", {"place": "Hall", "at_time": 620}), ("trend", {"bucket": 600})):
            bad.extend((name, dict(row, n=n)) for n in (0, -1, True, 1.5, "1", None))
        for change in (dict(id=True), dict(title=None), dict(place=False), dict(venue_id=4), dict(floor_no=1),
                       dict(room_name="orphan"), dict(floor_no="1", room_name="Room"), dict(booked=1.5),
                       dict(arrived=3), dict(waiting=False), dict(offered=-1), dict(starts="600"),
                       dict(phase="draft"), dict(registration_state="approved")):
            bad.append(("events", public_event(**change)))
        for name, row in bad:
            with self.subTest(collection=name, row=row):
                response.read.return_value = projection(**{name: [row]})
                self.assertFalse(runner.valid_projection(response))

    def test_event_time_order_and_offers_follow_server_booking_rules(self):
        response = Mock()
        response.getheader.return_value = None
        for change in (dict(starts=900), dict(ends=500), dict(deadline=601),
                       dict(capacity=2, offered=1), dict(booked=11), dict(deadline=-(2**63)-1)):
            with self.subTest(change=change):
                response.read.return_value = projection(events=[public_event(**change)])
                self.assertFalse(runner.valid_projection(response))
        # Arrival is included in booked. Waiting does not occupy a seat. BIGINT can predate the epoch.
        for change in (dict(capacity=3, booked=2, arrived=2, offered=1, waiting=7, deadline=600),
                       dict(deadline=-2, starts=-1, ends=0)):
            with self.subTest(change=change):
                response.read.return_value = projection(events=[public_event(**change)])
                self.assertTrue(runner.valid_projection(response))

    def test_projection_respects_sql_integer_widths_and_group_keys(self):
        response = Mock()
        response.getheader.return_value = None
        response.read.return_value = projection(
            events=[public_event(id=2**31-1, ends=2**63-1)],
            entries=[{"venue_id": None, "venue_name": name, "n": 1} for name in ("A", "B")],
            recent=[{"place": "Hall", "at_time": t, "n": 1} for t in (620, 610)])
        self.assertTrue(runner.valid_projection(response))
        for change in (dict(id=2**31), dict(capacity=2**31), dict(revision=2**31),
                       dict(floor_no=2**31, room_name="Hall"), dict(ends=2**63)):
            with self.subTest(change=change):
                response.read.return_value = projection(events=[public_event(**change)])
                self.assertFalse(runner.valid_projection(response))
        for name, data in (
            ("events", [public_event(), public_event(title="Different title")]),
            ("venues", [{"id": "a", "name": name} for name in ("A", "B")]),
            ("entries", [{"venue_id": None, "venue_name": "Hall", "n": n} for n in (1, 2)]),
            ("recent", [{"place": "Hall", "at_time": 620, "n": n} for n in (1, 2)]),
            ("trend", [{"bucket": 600, "n": n} for n in (1, 2)]),
        ):
            with self.subTest(name=name):
                response.read.return_value = projection(**{name: data})
                self.assertFalse(runner.valid_projection(response))

    def test_invalid_200_cannot_complete_any_route_node_pair_or_pollute_receipt(self):
        with patch.object(runner.http.client, "HTTPConnection") as http:
            response = http.return_value.getresponse.return_value
            response.status = 200
            for index in range(12, 16):
                ev = fixture()["evidence"]
                row = ev["samples"][index]
                response.getheader.side_effect = {"X-Node": row["node"]}.get
                for payload in (projection(events=[public_event(title="discard-me", arrived=3)]),
                                projection(events=[public_event(id=2**31)]),
                                projection(trend=[{"bucket": 600, "n": n} for n in (1, 2)])):
                    response.read.return_value = payload
                    observed = runner.request(18880, row["route"])
                    self.assertEqual(observed, {"status": 200, "node": row["node"], "bodyValid": False})
                    row.update(observed)
                    restored = ev["samples"][12:]
                    self.assertFalse(verify.covered(restored))
                    self.assertEqual(verify.phase(restored)["invalidOrFailed"], 1)
                    with self.assertRaisesRegex(ValueError, "both routes"):
                        verify.replay(ev)
                response.read.return_value = projection(events=[public_event(title="discard-me")])
                row.update(runner.request(18880, row["route"]))
                self.assertEqual(verify.replay(ev)["afterRestore"]["invalidOrFailed"], 0)
                self.assertNotIn("discard-me", json.dumps(ev))

    def test_invalid_early_200_cannot_shorten_recovery(self):
        ev = fixture()["evidence"]
        first = ev["samples"][9]
        with patch.object(runner.http.client, "HTTPConnection") as http:
            response = http.return_value.getresponse.return_value
            response.status = 200
            response.getheader.side_effect = {"X-Node": "web2"}.get
            response.read.return_value = projection(entries=[{"venue_id": None, "venue_name": "Hall", "n": -1}])
            first.update(runner.request(18880, first["route"]))
        metrics = verify.replay(ev)
        self.assertEqual(metrics["all"]["statusCounts"], {"200": 15, "503": 1})
        self.assertEqual(metrics["all"]["invalidOrFailed"], 2)
        # Synthetic clock: the next valid web2 responses complete at rows 11 and 13.
        self.assertEqual(metrics["firstWeb2Ms"], 2508)
        self.assertEqual(metrics["recoveryMs"], 4508)

    def test_measured_replayed_by_window_route_node_and_end_time(self):
        result = self.read(fixture())["metrics"]
        self.assertEqual(result["all"]["totalRequests"], 16)
        self.assertEqual(result["duringStop"]["statusCounts"], {"200": 4, "503": 1})
        self.assertEqual(result["duringStop"]["invalidOrFailed"], 1)
        self.assertEqual(result["duringStop"]["maxLatencyMs"], 42)
        self.assertEqual(result["web2Down"]["valid200ByNode"], {"web1": 4})
        self.assertEqual(result["afterRestore"]["valid200ByNode"], {"web1": 2, "web2": 2})
        self.assertEqual(result["firstWeb2Ms"], 508)
        self.assertEqual(result["recoveryMs"], 3508)

    def test_partial_outage_is_measured_without_hiding_errors(self):
        ev = fixture()["evidence"]
        for i in (5, 7):
            ev["samples"][i].update(status=503, bodyValid=False)
        summary = verify.replay(ev)["web2Down"]
        self.assertEqual(summary["invalidOrFailed"], 2)
        self.assertEqual(summary["statusCounts"], {"503": 2, "200": 2})

    def test_compressing_all_timestamps_cannot_claim_fast_recovery(self):
        evidence = fixture()["evidence"]
        for name in verify.MARKS:
            evidence["clock"][name] //= 1000
        for row in evidence["samples"]:
            row["startUs"] //= 1000
            row["latencyUs"] //= 1000
        with self.assertRaisesRegex(ValueError, "shortened"):
            verify.replay(evidence)
        evidence = fixture()["evidence"]
        evidence["samples"][1]["startUs"] = 200_000
        with self.assertRaisesRegex(ValueError, "sampling interval"):
            verify.replay(evidence)

    def test_pending_rejects_missing_null_extra_fields_and_duplicate_keys(self):
        for doc in ({"status": "pending_external"}, dict(verify.PENDING, metrics={}),
                    dict(verify.PENDING, host="local"), '{"status":"pending_external","metrics":1,"metrics":null}'):
            with self.assertRaises(ValueError):
                self.read(doc)

    def test_drift_in_raw_evidence_or_redundant_totals_is_detected(self):
        for mutate in (
            lambda d: d["evidence"]["samples"][0].update(latencyUs=7999),
            lambda d: d["metrics"]["all"].update(totalRequests=0),
            lambda d: d["metrics"]["all"].update(maxLatencyMs=float("nan")),
            lambda d: d["metrics"]["afterRestore"].update(statusCounts={"503": 4}),
            lambda d: d["metrics"]["duringStop"]["routes"]["/api/board"].update(totalRequests=True),
            lambda d: d["metrics"].update(recoveryMs=0),
            lambda d: d.update(token="unexpected"),
        ):
            doc = fixture()
            mutate(doc)
            with self.assertRaises(ValueError):
                self.read(doc)

    def test_semantic_contradictions_rejected_even_with_recomputed_digest(self):
        for mutate in (
            lambda e: e.update(stopped=state()),
            lambda e: e["before"]["web2"].update(health="starting"),
            lambda e: e["clock"].update(startUs=100_000),
            lambda e: e["clock"].update(healthyUs=14_999_999),
            lambda e: e["samples"][5].update(node="web2"),
            lambda e: e["samples"][6].update(status=200.0),
            lambda e: e["samples"][7].update(latencyUs=-1),
            lambda e: e["samples"][8].update(route="/other"),
            lambda e: e["samples"][9].update(seq=False),
            lambda e: e["samples"][11].update(startUs=800_000),
            lambda e: [row.update(node="web1") for row in e["samples"][12:]],
            lambda e: [row.update(status=503, bodyValid=False) for row in e["samples"][12:]],
            lambda e: e["samples"][0].update(bodyValid=False),
        ):
            doc = fixture()
            mutate(doc["evidence"])
            doc["sha256"] = verify.digest(doc["evidence"])
            with self.assertRaises(ValueError):
                verify.replay(doc["evidence"])
            with self.assertRaises(ValueError):
                self.read(doc)


if __name__ == "__main__":
    unittest.main()
