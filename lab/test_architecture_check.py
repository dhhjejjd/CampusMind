"""Adversarial samples for the architecture gate. Run via python -B -m unittest lab.test_architecture_check."""

import contextlib
import io
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as xml

if __package__:
    from . import architecture_check as gate, coverage_report
else:
    import architecture_check as gate
    import coverage_report


class ArchitectureCheckTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "src"
        self.classes = Path(temp.name) / "classes"
        self.root.mkdir()

    def source(self, name, code):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(code, encoding="utf-8")
        return path

    def run_check(self, expected, *extra):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            status = gate.main(["--root", str(self.root), *extra])
        self.assertEqual(expected, status, output.getvalue())
        if expected:
            self.assertNotIn("PASS", output.getvalue())
        return output.getvalue()

    def test_comments_text_blocks_and_external_names_do_not_create_edges(self):
        self.source("campus/Api.java", "package campus; import campus.infra.Store; class Api {}")
        self.source("campus/infra/Store.java", r'''
            /* import campus.Api; */
            package campus.infra;
            import com.campus.lib.Service; import campusOther.Thing;
            class Store {
                // import static campus.Api.*;
                String code = "escaped \" // import campus.Api;"; char letter = '\'';
                String block = """
                    import static campus.Api.*;
                    \"\"\" campus.Api.doIt(); /* comment */
                    """;
                org.example . campus . external.Type external;
                String url = "https://campus.Api/example";
            }
        ''')
        out = self.run_check(0, "--report")
        self.assertIn("campus -> campus.infra", out)
        self.assertNotIn("campus.infra -> campus", out)

    def test_multiline_inline_and_static_imports_with_locations(self):
        self.source("Api.java", "package campus; class Api {}")
        self.source("infra/Relay.java", """// license
            package campus /* name */ .infra; import campus.Api; import static
                campus. /* owner */ Api
                . now; import campus.Api.Nested; class Relay {}
        """)
        report = self.run_check(1, "--report")
        self.assertIn("infra/Relay.java:2: import campus.Api ", report)
        self.assertIn("infra/Relay.java:2: import static campus.Api.now", report)
        self.assertIn("infra/Relay.java:4: import campus.Api.Nested", report)
        self.assertIn("3 infra upward references", report)
        self.run_check(1)

    def test_both_wildcards_fail_even_on_permitted_edge(self):
        self.source("Store.java", "package campus.infra; class Store {}")
        self.source("App.java", """package campus;
            import campus . infra . * ; import static campus.infra.Store. /* wildcard */ *;
            class App {}
        """)
        report = self.run_check(1)
        self.assertIn("2 wildcard imports", report)
        self.assertIn("import static campus.infra.Store.*", report)

    def test_nonreciprocal_three_package_cycle_and_qualified_references(self):
        self.source("Api.java", "package campus; import campus.event.Events; class Api {}")
        self.source("Events.java", """package campus.event;
            class Events { campus /* fqn */ . study
                   .Read.Node read; }
        """)
        self.source("Read.java", r"package campus.study; class Read { void f() { \u0063ampus.Api.call(); } }")
        report = self.run_check(1, "--report")
        self.assertIn("[campus, campus.event, campus.study] CYCLE", report)
        self.assertIn("Events.java:2: reference campus.study.Read.Node", report)
        self.assertIn("Read.java:1: reference campus.Api.call", report)
        self.assertIn("3 package edges", report)

    def test_only_named_clients_can_import_infra(self):
        self.source("Store.java", "package campus.infra; class Store {}")
        self.source("Caller.java", "package campus.access; import campus.infra.Store; class Caller {}")
        self.run_check(0)
        self.source("Other.java", "package campus.access.fake; class Other { campus.infra.Store db; }")
        self.assertIn("infra inbound: Other.java:1", self.run_check(1))

    def test_unknown_upstream_is_not_allowed_even_without_cycle(self):
        self.source("External.java", "package campus.experimental; class External {}")
        self.source("Relay.java", r"""package campus.infra;
            // Unicode translates to a newline before comments are recognized \u000a import campus.experimental.External;
            class Relay {}
        """)
        report = self.run_check(1)
        self.assertIn("infra outbound: Relay.java:2:", report)
        self.assertIn("0 cyclic SCCs", report)

    def test_invalid_or_empty_tree_is_an_error(self):
        self.run_check(2)
        for bad in ("", "/* package campus; */ class App {}", "package campus; import campus .;",
                    "package campus; package campus; class App {}", "package campus; /*"):
            with self.subTest(bad=bad):
                self.source("App.java", bad)
                self.run_check(2)

    def test_empty_and_incomplete_bytecode_scans_fail_closed(self):
        self.source("App.java", "package campus; class App {}")
        options = ("--classes", str(self.classes))
        self.assertIn("missing compiled classes", self.run_check(2, *options))
        fake = self.classes / "campus/App.class"
        fake.parent.mkdir(parents=True)
        fake.touch()
        with patch.object(gate.shutil, "which", return_value="jdeps"), patch.object(gate.subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, "unrecognized output", "")
            self.assertIn("incomplete jdeps", self.run_check(2, *options))
            run.return_value = subprocess.CompletedProcess([], 1, "", "invalid class")
            self.assertIn("jdeps failed", self.run_check(2, *options))

    def test_same_package_leftover_and_missing_source_attribute(self):
        app = self.source("campus/App.java", """package campus;
            public class App {
                static class Inner {}
                Object listener = new Object() {};
            }
            class Companion {}
        """)
        empty = self.source("campus/helper/Old.java", "package campus.helper; public interface Old {}")
        info = self.source("campus/package-info.java", "@Deprecated package campus;")
        options = ("--classes", str(self.classes))

        def compile_files(*files):
            subprocess.run([gate.jdk_tool("javac"), "-proc:none", "-d", self.classes, *files], check=True, timeout=30)

        compile_files(app, empty, info)
        self.run_check(0, *options)
        with tempfile.TemporaryDirectory() as other:
            extra = Path(other) / "Old.java"
            extra.write_text("package campus; public class Old {}", encoding="utf-8")
            compile_files(extra)
        self.assertIn("campus/Old.java", self.run_check(2, *options))
        (self.classes / "campus/Old.class").unlink()
        compile_files("-g:none", empty)
        self.assertIn("SourceFile", self.run_check(2, *options))

    def test_coverage_rejects_unrelated_incomplete_or_duplicate_sources_before_printing(self):
        self.source("campus/App.java", "package campus; class App {}")
        self.source("campus/helper/Old.java", "package campus.helper; interface Old {}")
        self.source("campus/package-info.java", "package campus;")
        report = xml.fromstring("""
            <report>
              <package name="campus">
                <class name="campus/App" sourcefilename="App.java"/>
                <class name="campus/App$1" sourcefilename="App.java"/>
                <sourcefile name="App.java"/>
              </package>
              <package name="campus/helper">
                <class name="campus/helper/Old" sourcefilename="Old.java"/>
                <sourcefile name="Old.java"/>
              </package>
            </report>""")
        coverage_report.verify_sources(report, self.root)
        for case in ("added", "missing", "duplicate", "wrong-owner", "wrong-source", "unknown", "package", "class"):
            with self.subTest(case=case):
                tree = xml.fromstring(xml.tostring(report))
                package = tree.find("package")
                if case == "added":
                    xml.SubElement(package, "sourcefile", name="Old.java")
                elif case == "missing":
                    tree.remove(tree.findall("package")[1])
                elif case == "duplicate":
                    xml.SubElement(package, "sourcefile", name="App.java")
                elif case == "wrong-owner":
                    package.find("class").set("name", "campus/helper/App")
                elif case == "wrong-source":
                    package.find("class").set("sourcefilename", "Old.java")
                elif case == "package":
                    xml.SubElement(tree, "package", name="campus")
                elif case == "class":
                    package.append(package.find("class"))
                else:
                    package.find("class").attrib.pop("sourcefilename")
                with self.assertRaisesRegex(SystemExit, "JaCoCo"):
                    coverage_report.verify_sources(tree, self.root)

    def test_jacoco_summary_reconciles_line_counters_before_output(self):
        root = xml.fromstring("""
            <report><package name="campus"><sourcefile name="App.java">
            <line nr="2" mi="0" ci="3" mb="1" cb="1"/>
            <line nr="3" mi="2" ci="0" mb="0" cb="0"/>
            </sourcefile></package></report>""")
        for scope in (root, root.find("package"), root.find("package/sourcefile")):
            for kind in ("LINE", "BRANCH"):
                xml.SubElement(scope, "counter", type=kind, covered="1", missed="1")
            xml.SubElement(scope, "counter", type="INSTRUCTION", covered="3", missed="2")
        self.assertEqual(coverage_report.verify_totals(root)["LINE", "covered"], 1)
        for path in ("counter", "package/counter", "package/sourcefile/counter",
                     "package/sourcefile/line"):
            for mutation in ("negative", "duplicate", "inflated", "missing"):
                with self.subTest(path=path, mutation=mutation):
                    report = xml.fromstring(xml.tostring(root))
                    elem = report.find(path)
                    parent = report.find(path + "/..")
                    if mutation == "duplicate":
                        parent.append(elem)
                    elif mutation == "missing":
                        parent.remove(elem)
                    else:
                        elem.set("mb" if elem.tag == "line" else "covered",
                                 "-1" if mutation == "negative" else "2")
                    with self.assertRaisesRegex(SystemExit, "JaCoCo"):
                        coverage_report.verify_totals(report)

    def test_dropping_a_missed_line_and_adjusting_summaries_does_not_match_class(self):
        self.source("campus/App.java", "package campus; class App {}")
        report = xml.fromstring("""
            <report><package name="campus">
            <class name="campus/App" sourcefilename="App.java">
              <counter type="INSTRUCTION" covered="0" missed="3"/>
            </class>
            <sourcefile name="App.java"/>
            </package></report>""")
        coverage_report.verify_totals(report)  # Empty file, package and report totals agree.
        with self.assertRaisesRegex(SystemExit, "INSTRUCTION totals"):
            coverage_report.verify_sources(report, self.root)

    @unittest.skipUnless(shutil.which("javac"), "requires the JDK for a real jdeps cross-check")
    def test_real_bytecode_catches_cycle_missing_from_sources(self):
        app = self.source("campus/App.java", "package campus; public class App { campus.infra.Store db; }")
        store = self.source("campus/infra/Store.java", "package campus.infra; public class Store {}")
        options = ("--classes", str(self.classes))
        compile_both = ["javac", "-d", str(self.classes), str(app), str(store)]
        subprocess.run(compile_both, check=True, timeout=30)
        self.run_check(0, *options)
        clean = store.read_text(encoding="utf-8")
        store.write_text("package campus.infra; public class Store { campus.App app; }", encoding="utf-8")
        subprocess.run(compile_both, check=True, timeout=30)
        store.write_text(clean, encoding="utf-8")
        self.run_check(0)
        report = self.run_check(1, *options)
        self.assertIn("campus/infra/Store.class: jdeps campus.App", report)
        self.assertIn("cyclic SCC: [campus, campus.infra]", report)


if __name__ == "__main__":
    unittest.main()
