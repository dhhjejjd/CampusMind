"""Regression tests for isolated Java CI, including network retry branches."""
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as xml
from zipfile import ZipFile

import yaml

from lab import graph198 as gate, maven_retry


class ReportTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def report(self, name=gate.GRAPH, run="current", plugin="surefire"):
        directory = self.root / "target" / f"{plugin}-reports"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"TEST-{name}.xml"
        methods = gate.REQUIRED.get(name, {"other"})
        suite = xml.Element("testsuite", name=name, tests=str(len(methods)), skipped="0", failures="0", errors="0")
        properties = xml.SubElement(suite, "properties")
        xml.SubElement(properties, "property", name=gate.RUN_ID, value=run)
        xml.SubElement(properties, "property", name="java.specification.version", value="21")
        for method in methods:
            xml.SubElement(suite, "testcase", name=method, classname=name)
        xml.ElementTree(suite).write(path)
        return path, suite

    def check(self):
        return gate.verify_reports(self.root, "current", "surefire")

    def test_recompile_detects_removed_nested_type_with_unchanged_parent_filename(self):
        self.root.joinpath("pom.xml").write_text(
            "<project><properties><maven.compiler.release>17</maven.compiler.release></properties></project>")
        classes = self.root / "target/classes"
        source = self.root / "src/main/java/campus/App.java"
        source.parent.mkdir(parents=True)
        source.write_text("package campus; public class App { class Old {} int get() { return 1; } }")
        jar = self.root / "dependency with spaces.jar"
        with ZipFile(jar, "w"):
            pass
        path, suite = self.report()
        xml.SubElement(suite.find("properties"), "property", name="java.class.path",
                       value=os.pathsep.join([str(classes), str(jar)]))
        xml.ElementTree(suite).write(path)
        command = ["javac", "--release", "17", "-parameters", "-g", "-proc:none", "-d", str(classes), str(source)]
        subprocess.run(command, check=True, timeout=30)
        gate.verify_compilation(self.root)
        source.write_text(source.read_text().replace("return 1", "return 2"))
        with self.assertRaisesRegex(ValueError, r"bytecode differs: campus/App\.class"):
            gate.verify_compilation(self.root)
        source.write_text("package campus; public class App {}")
        subprocess.run(command, check=True, timeout=30)
        self.assertTrue((classes / "campus/App$Old.class").is_file())
        with self.assertRaisesRegex(ValueError, r"App\$Old\.class"):
            gate.verify_compilation(self.root)

    def test_war_must_match_the_compiler_output_in_both_directions(self):
        classes = self.root / "classes"
        app = classes / "campus/App.class"
        app.parent.mkdir(parents=True)
        app.write_bytes(b"current")
        war = self.root / "ROOT.war"
        for case in ("current", "extra", "missing", "different", "duplicate"):
            with self.subTest(case=case):
                with ZipFile(war, "w") as archive:
                    archive.writestr("WEB-INF/lib/library.jar", b"unrelated")
                    if case != "missing":
                        archive.writestr("WEB-INF/classes/campus/App.class",
                                         b"changed" if case == "different" else app.read_bytes())
                    if case == "extra":
                        archive.writestr("WEB-INF/classes/campus/App$Old.class", b"obsolete")
                    if case == "duplicate":
                        with self.assertWarns(UserWarning):
                            archive.writestr("WEB-INF/classes/campus/App.class", app.read_bytes())
                if case == "current":
                    self.assertEqual(1, gate.verify_war(classes, war))
                else:
                    with self.assertRaisesRegex(ValueError, "WAR"):
                        gate.verify_war(classes, war)

    def test_ci_requires_actual_jdk21_forks_even_when_maven_itself_uses_21(self):
        path, suite = self.report()
        version = suite.find("./properties/property[@name='java.specification.version']")
        version.set("value", "17")
        xml.ElementTree(suite).write(path)
        with self.assertRaisesRegex(ValueError, "JDK 21"):
            self.check()
        suite.find("properties").remove(version)
        xml.ElementTree(suite).write(path)
        with self.assertRaisesRegex(ValueError, "JDK 21"):
            self.check()

    def test_stale_target_and_unrelated_reports_cannot_substitute_for_current_run(self):
        self.report("campus.OtherTest")
        with self.assertRaises(ValueError):
            self.check()
        self.report(run="old")
        with self.assertRaises(ValueError):
            self.check()
        self.report("campus.OtherTest", run="old")
        self.report()
        self.assertEqual(self.check(), 1)

    def test_required_source_report_is_missing_or_empty(self):
        self.report()
        source = self.root / "src/test/java/campus/AnotherTest.java"
        source.parent.mkdir(parents=True)
        source.touch()
        with self.assertRaises(ValueError):
            self.check()
        path, suite = self.report("campus.AnotherTest")
        self.assertEqual(self.check(), 2)
        suite.remove(suite.find("testcase"))
        suite.set("tests", "0")
        xml.ElementTree(suite).write(path)
        with self.assertRaises(ValueError):
            self.check()
        path.write_bytes(b"")
        with self.assertRaises(xml.ParseError):
            self.check()

    def test_rejects_disagreement_between_suite_counts_and_testcases(self):
        self.report()
        for flag in ("skipped", "failures", "errors", "tests"):
            with self.subTest(flag=flag), self.assertRaises(ValueError):
                path, suite = self.report("campus.OtherTest")
                suite.set(flag, "2")
                xml.ElementTree(suite).write(path)
                self.check()
        for node in ("skipped", "failure", "error"):
            with self.subTest(node=node), self.assertRaises(ValueError):
                path, suite = self.report("campus.OtherTest")
                xml.SubElement(suite.find("testcase"), node)
                xml.ElementTree(suite).write(path)
                self.check()

    def test_rejects_wrong_class_or_missing_or_duplicated_graph_method(self):
        for bad in ("classname", "name", "duplicate"):
            with self.subTest(change=bad), self.assertRaises(ValueError):
                path, suite = self.report()
                case = suite.find("testcase")
                if bad == "duplicate":
                    suite.append(case)
                    suite.set("tests", "2")
                else:
                    case.set(bad, "unrelated")
                xml.ElementTree(suite).write(path)
                self.check()

    def test_ordinary_and_parameterized_methods_cannot_silently_disappear(self):
        self.report()
        source = self.root / "src/test/java/campus/OtherTests.java"
        source.parent.mkdir(parents=True)
        source.write_text("""class OtherTests {
            @Test void other() {}
            @ParameterizedTest @ValueSource(ints={1,2}) void boundary(int n) {}
        }""", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.check()
        path, suite = self.report("campus.OtherTests")
        with self.assertRaises(ValueError):
            self.check()
        for index in (1, 2):
            xml.SubElement(suite, "testcase", classname="campus.OtherTests", name=f"boundary(int)[{index}]")
        suite.set("tests", "3")
        xml.ElementTree(suite).write(path)
        self.assertEqual(self.check(), 4)
        suite.append(suite.find("testcase"))
        suite.set("tests", "4")
        xml.ElementTree(suite).write(path)
        with self.assertRaises(ValueError):
            self.check()

    def test_integration_needs_fresh_independent_failsafe_results(self):
        self.report()
        self.assertEqual(self.check(), 1)
        with self.assertRaises(ValueError):
            gate.verify_reports(self.root, "current", "failsafe")
        path, suite = self.report(gate.STACK, plugin="failsafe")
        self.assertEqual(gate.verify_reports(self.root, "current", "failsafe"), 3)
        suite.remove(suite.find("testcase"))
        suite.set("tests", "2")
        xml.ElementTree(suite).write(path)
        with self.assertRaises(ValueError):
            gate.verify_reports(self.root, "current", "failsafe")


class RunnerTests(unittest.TestCase):
    def test_only_stack_maven_keeps_business_environment_and_never_inherits_graph_port(self):
        port = "CAMPUS_EMPTY_GRAPH_TEST_PORT"
        with patch.dict(os.environ, {port: "1", "CAMPUS_TEST_NETWORK": "isolated", "JAVA_TOOL_OPTIONS": "unused"}):
            for mode in gate.GOALS:
                env = gate.maven_env(mode, 43000)
                self.assertEqual(env[port], "43000")
                self.assertEqual(env.get("CAMPUS_TEST_NETWORK"), "isolated" if mode == "stack" else None)
            self.assertTrue({port, "CAMPUS_TEST_NETWORK", "JAVA_TOOL_OPTIONS"}.isdisjoint(gate.fixture_env()))
            self.assertEqual(os.environ[port], "1")

    def test_maven_failure_propagates_and_retries_use_fresh_fixtures(self):
        lifecycle = []

        @contextmanager
        def disposable(_):
            lifecycle.append("start")
            try:
                yield 44000
            finally:
                lifecycle.append("stop")

        with patch.dict(os.environ, CM_NEO_LIB=str(gate.ROOT)), patch.object(gate, "graph", disposable), \
                patch("builtins.print"), patch.object(gate, "verify_war") as war, \
                patch.object(gate, "verify_compilation") as compile_check, \
                patch.object(gate.subprocess, "run") as mvn, patch.object(gate, "verify_reports") as check:
            mvn.return_value.returncode = 9
            self.assertEqual(gate.run("package"), 9)
            check.assert_not_called()
            war.assert_not_called()
            compile_check.assert_not_called()
            mvn.return_value.returncode = 0
            self.assertEqual(gate.run("stack"), 0)
            war.assert_called_once_with(gate.ROOT / "target/classes", gate.ROOT / "target/ROOT.war")
            compile_check.assert_called_once_with(gate.ROOT)
            self.assertNotEqual(mvn.call_args_list[0].args[0][1], mvn.call_args_list[1].args[0][1])
            self.assertEqual(mvn.call_args.args[0][-3:], ["-B", "-Pstack-it", "verify"])
            self.assertEqual([c.args[-1] for c in check.call_args_list], ["surefire", "failsafe"])
            check.side_effect = ValueError("no current report")
            with self.assertRaises(ValueError):
                gate.run("mirror")
            self.assertEqual(lifecycle, ["start", "stop"] * 3)

    def test_maven_diagnostics_do_not_mask_an_additional_error(self):
        lines = [
            "[ERROR] Failed to execute goal on project campus: Could not resolve dependencies for project edu:campus:war:1:",
            "[ERROR] dependency: org.example:demo:jar:1.0 (compile)",
            "[ERROR]    Could not transfer artifact org.example:demo:jar:1.0 from/to central (https://repo.maven.apache.org/maven2): status code: 429, reason phrase: Too Many Requests (429)",
            "[ERROR] -> [Help 1]",
        ]
        self.assertTrue(maven_retry.retryable(lines, "integration"))
        self.assertFalse(maven_retry.retryable(lines + ["[ERROR] another failure"], "integration"))
        self.assertFalse(maven_retry.retryable(lines + ["[INFO] Running campus.CampusStackIT"], "integration"))

        plugin_failure = [
            "[ERROR] BUILD FAILURE",
            "[ERROR] Plugin org.apache.maven.plugins:maven-war-plugin:3.4.0 or one of its dependencies could not be resolved:",
            "[ERROR]    The following artifacts could not be resolved: org.example:plugin:pom:1 (absent): "
            "Could not transfer artifact org.example:plugin:pom:1 from/to central "
            "(https://repo.maven.apache.org/maven2): HTTP Status: 429",
            "[ERROR] -> [Help 1]",
        ]
        self.assertTrue(maven_retry.retryable(plugin_failure, "checks"))
        self.assertTrue(maven_retry.retryable(plugin_failure, "integration"))
        self.assertFalse(maven_retry.retryable(plugin_failure + ["[ERROR] another failure"], "checks"))

    def test_real_workflow_shell_retries_only_transfer_errors(self):
        jobs = yaml.safe_load((gate.ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))["jobs"]
        bash = "bash" if os.name != "nt" else Path(shutil.which("git")).parents[1] / "bin/bash.exe"
        # Exercise the actual Bash loops in a blank directory. No Docker or Maven execution.
        stubs = """
        RUNNER_TEMP=$PWD
        docker() { echo stopped; }
        sleep() { :; }
        sh() { test "$*" = "lab/deploy.sh up-existing"; }
        python3() { python "$@"; }
        python() {
          if [[ "$2" = lab/maven_retry.py ]]; then "$TEST_PYTHON" -B "$RETRY_SCRIPT" "$3" "$4"; return; fi
          echo "$3" >> calls; printf '%s\\n' "$OUTCOME"; return 5
        }
        """
        transfer = "[ERROR] Could not transfer artifact dep from/to central: status code: 429"
        for job, goal in (("checks", "package"), ("integration", "stack")):
            script, = (s["run"] for s in jobs[job]["steps"] if f"lab/graph198.py {goal}" in s.get("run", ""))
            for message, retry in (("[ERROR] assertion took 0.429 seconds", False),
                                   ("[ERROR] campus.ExampleTest.verifyStatus:44 expected status code: 429, got 403", False),
                                   ("[ERROR] failure: too many requests", False),
                                   ("[ERROR] Non-resolvable import POM: invalid coordinates", False),
                                   (transfer.replace("central", "private"), False),
                                   (transfer.replace("429", "403"), False),
                                   (transfer.replace("429", "4290"), False),
                                   (transfer.replace("429", "503"), goal == "package"),
                                   (transfer + "\n" + transfer.replace("central", "private").replace("429", "403"), False),
                                   (transfer + "\n[ERROR] campus.ExampleTest:44 expected status code: 429, got 403", False),
                                   (transfer + "\n[ERROR] Non-resolvable import POM: invalid coordinates", False),
                                   (transfer + "\n[ERROR] COMPILATION ERROR", False),
                                   (transfer + "\n[ERROR] Tests run: 1, Failures: 1, Errors: 0, Skipped: 0", False),
                                   (transfer + "\nValueError: Missing current surefire reports", False),
                                   (transfer + "\nMissing current surefire reports", False),
                                   ("Missing current surefire reports\n" + transfer, False),
                                   ("Missing current failsafe reports\n" + transfer, False),
                                   ("Missing current surefire reports", False),
                                   (transfer, True)):
                with self.subTest(job=job, message=message), TemporaryDirectory() as tmp:
                    base = Path(tmp)
                    (base / ".private").mkdir()
                    (base / ".private/compose.env").touch()
                    proc = subprocess.run([bash, "-eo", "pipefail"], input=stubs + script,
                                          cwd=tmp, text=True, capture_output=True, timeout=15,
                                          env=dict(os.environ, OUTCOME=message, TEST_PYTHON=sys.executable,
                                                   RETRY_SCRIPT=str(gate.ROOT / "lab/maven_retry.py")))
                    self.assertNotEqual(proc.returncode, 0)
                    calls = (base / "calls").read_text().splitlines()
                    expected = [goal] * 3 if retry else [goal]
                    if retry and goal == "package":
                        expected.append("mirror")
                    self.assertEqual(calls, expected, proc.stderr)
