"""Adversarial samples for the architecture gate. Run via python -B -m unittest lab.test_architecture_check."""

import contextlib
import io
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import architecture_check as gate
else:
    import architecture_check as gate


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
