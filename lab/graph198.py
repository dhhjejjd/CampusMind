"""Run Maven against a disposable loopback Neo4j and check fresh JUnit reports."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import time
from uuid import uuid4
import xml.etree.ElementTree as tree
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
GOALS = {
    "local": ["-o", "-B", "test"],
    "package": ["-U", "-B", "package"],
    "mirror": ["-U", "-B", "-C", "-s", "lab/central205.xml", "package"],
    "stack": ["-B", "-Pstack-it", "verify"],
}
GRAPH = "campus.VenueGraphTest"
STACK = "campus.CampusStackIT"
REQUIRED = {
    GRAPH: {"graphUsesOnlyRegisteredVenues"},
    STACK: {"capacityOneSurvivesConcurrentRepeatedBooking", "committedWritesAppearOnSeparateReadOnlyReplica",
            "documentAndFaceAreBoundToSessionOwner"},
}
RUN_ID = "campus.testRunId"


def test_methods(sources, plugin):
    """Check the project's JUnit methods, including parameterized method families."""
    patterns = (("IT*.java", "*IT.java", "*ITCase.java") if plugin == "failsafe"
                else ("Test*.java", "*Test.java", "*Tests.java", "*TestCase.java"))
    expected = {}
    for path in sources.rglob("*.java"):
        if not any(path.match(pat) for pat in patterns):
            continue
        name = ".".join(path.relative_to(sources).with_suffix("").parts)
        content = path.read_text(encoding="utf-8")
        expected[name] = set(re.findall(
            r"(?m)^\s*@(Test|ParameterizedTest)\b[^;]*?\bvoid\s+(\w+)\s*\(", content))
    return expected


def verify_reports(root, run_id, plugin, *, ci=True):
    """Each Maven attempt gets a new system property, even on a network retry."""
    sources = test_methods(root / "src/test/java", plugin)
    expected = set(sources) | {STACK if plugin == "failsafe" else GRAPH}
    seen = set()
    total = 0
    for report in (root / "target" / f"{plugin}-reports").glob("TEST-*.xml"):
        suite = tree.parse(report).getroot()
        marker = suite.find(f"./properties/property[@name='{RUN_ID}']")
        if marker is None or marker.get("value") != run_id:
            continue  # Historical files must never count toward this invocation.
        version = suite.find("./properties/property[@name='java.specification.version']")
        if ci and (version is None or version.get("value") != "21"):
            raise ValueError(f"Expected JDK 21 test JVM in {report.name}")
        name = suite.get("name")
        cases = suite.findall("testcase")
        if (suite.tag != "testsuite" or not name or name in seen or report.name != f"TEST-{name}.xml"
                or not cases or suite.get("tests") != str(len(cases))
                or any(suite.get(key) != "0" for key in ("skipped", "failures", "errors"))
                or any(suite.find(".//" + key) is not None for key in ("skipped", "failure", "error"))
                or any(c.get("classname") != name or not c.get("name") for c in cases)):
            raise ValueError(f"Invalid, skipped or failed tests in {report.name}")
        methods = [c.get("name") for c in cases]
        if len(methods) != len(set(methods)) or not REQUIRED.get(name, set()).issubset(methods):
            raise ValueError(f"Missing or duplicate required test in {name}")
        base_names = [re.split(r"[\[(]", method, maxsplit=1)[0] for method in methods]
        for kind, method in sources.get(name, ()):
            if method not in base_names or (kind == "Test" and base_names.count(method) != 1):
                raise ValueError(f"Missing or duplicate {name}.{method}")
        seen.add(name)
        total += len(cases)
    if missing := expected - seen:
        raise ValueError(f"Missing current {plugin} reports: {sorted(missing)}")
    return total


def fixture_env():
    # Neither the compiler nor the graph process should inherit stack credentials.
    return {k: v for k, v in os.environ.items() if k.upper() in {
        "JAVA_HOME", "PATH", "WINDIR", "SYSTEMROOT", "TEMP", "TMP", "LANG", "HOME"}}


def maven_env(mode, port):
    env = os.environ.copy()
    if mode != "stack":
        env = {k: v for k, v in env.items() if not k.upper().startswith(
            ("CM_", "NEO4J", "CAMPUS_", "AI_", "DEEPSEEK", "OPENAI"))}
    env["CAMPUS_EMPTY_GRAPH_TEST_PORT"] = str(port)
    return env


def ready(db, log):
    deadline = time.monotonic() + 90
    while db.poll() is None and time.monotonic() < deadline:
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True):
            if line.startswith("FIXTURE=") and line.endswith("\n"):
                port = int(line.split("=")[1])
                if not 1024 < port <= 65535:
                    raise RuntimeError("Expected private ephemeral port")
                return port
        time.sleep(0.15)
    raise RuntimeError("Temporary Neo4j failed to start")


@contextmanager
def graph(lib):
    if not list(lib.glob("neo4j-kernel-*.jar")):
        raise RuntimeError("Missing Neo4j runtime libraries")
    with TemporaryDirectory(prefix="empty198-") as tmp:
        subprocess.run(["javac", "-proc:none", "-cp", str(lib / "*"), "-d", tmp, "lab/EmptyGraph198.java"],
                       cwd=ROOT, env=fixture_env(), check=True, timeout=60)
        command = ["java", "-Xmx640m", "-Djava.io.tmpdir=" + tmp, "-cp",
                   os.pathsep.join([tmp, str(lib / "*")]), "EmptyGraph198"]
        log = Path(tmp) / "graph.log"
        with log.open("wb") as out, subprocess.Popen(
                command, cwd=tmp, env=fixture_env(), stdin=subprocess.PIPE, stdout=out) as db:
            try:
                port = ready(db, log)
                print("Temporary graph ready", flush=True)
                yield port
                if db.poll() is not None:
                    raise RuntimeError("Temporary graph exited early")
            finally:
                try:
                    db.communicate(input=b"\n", timeout=60)
                except subprocess.TimeoutExpired:
                    db.kill()
                    db.wait()
                    raise
                if db.returncode:
                    raise RuntimeError("Temporary graph failed")
    print("PASS temporary graph shut down and removed", flush=True)


def verify_compilation(root):
    """Catch obsolete inner classes whose original source file still exists."""
    suite = tree.parse(root / "target/surefire-reports" / f"TEST-{GRAPH}.xml")
    cp = suite.find("./properties/property[@name='java.class.path']")
    if cp is None:
        raise ValueError("Missing Surefire compile classpath")
    # Only dependency jars. Neither test classes nor the output under audit can fill a gap.
    jars = [Path(p).as_posix() for p in cp.get("value", "").split(os.pathsep) if p.endswith(".jar")]
    sources = sorted(p.relative_to(root).as_posix() for p in (root / "src/main/java").rglob("*.java"))
    release = tree.parse(root / "pom.xml").findtext("./{*}properties/{*}maven.compiler.release")
    if not jars or not sources or not release or not release.isdecimal():
        raise ValueError("Incomplete Java compilation inputs")

    def inventory(folder):
        return {p.relative_to(folder).as_posix() for p in folder.rglob("*.class")}

    with TemporaryDirectory(prefix="verify-classes-") as tmp:
        args = Path(tmp) / "sources.args"
        paths = [os.pathsep.join(jars), *sources]
        if any('"' in path or "\n" in path or "\r" in path for path in paths):
            raise ValueError("Invalid javac argument file path")
        args.write_text("-classpath " + "\n".join(f'"{p}"' for p in paths), encoding="utf-8")
        subprocess.run(["javac", "-J-Dfile.encoding=UTF-8", "--release", release, "-proc:none", "-g", "-parameters",
                        "-encoding", "UTF-8", "-d", tmp, "@" + str(args)],
                       cwd=root, env=fixture_env(), check=True, timeout=180)
        compiled = inventory(Path(tmp))
        actual = root / "target/classes"
        delta = compiled ^ inventory(actual)
        if delta:
            raise ValueError(f"Clean compilation inventory differs: {sorted(delta)[:10]}")
        for name in sorted(compiled):
            if (Path(tmp) / name).read_bytes() != (actual / name).read_bytes():
                raise ValueError(f"Clean compilation bytecode differs: {name}")
        print(f"PASS independent javac matches {len(compiled)} compiled classes", flush=True)


def verify_war(classes, war):
    """The WAR plugin may retain files in the exploded application between builds."""
    prefix = "WEB-INF/classes/"
    expected = {prefix + p.relative_to(classes).as_posix(): p for p in classes.rglob("*.class")}
    with ZipFile(war) as archive:
        entries = [e for e in archive.infolist() if e.filename.startswith(prefix) and e.filename.endswith(".class")]
        names = {e.filename for e in entries}
        if not expected or names != expected.keys() or len(names) != len(entries):
            delta = sorted(names ^ expected.keys())
            raise ValueError(f"WAR class inventory empty, duplicated or inconsistent: {delta[:10]}")
        for entry in entries:
            path = expected[entry.filename]
            if entry.file_size != path.stat().st_size or archive.read(entry) != path.read_bytes():
                raise ValueError(f"WAR bytecode differs from compiler output: {entry.filename}")
    return len(entries)


def run(mode):
    lib = Path(os.environ["CM_NEO_LIB"]).resolve(strict=True)
    maven = os.environ.get("CM_MVN", "mvn")
    run_id = uuid4().hex
    with graph(lib) as port:
        result = subprocess.run([maven, f"-D{RUN_ID}={run_id}", *GOALS[mode]],
                                cwd=ROOT, env=maven_env(mode, port), timeout=210 if mode == "local" else 1200)
        if result.returncode:
            return result.returncode
        plugins = ("surefire", "failsafe") if mode == "stack" else ("surefire",)
        for plugin in plugins:
            total = verify_reports(ROOT, run_id, plugin, ci=mode != "local")
            jdk = " jdk=21" if mode != "local" else ""
            print(f"PASS {plugin}{jdk} tests={total} failures=0 errors=0 skipped=0", flush=True)
        verify_compilation(ROOT)
        if mode != "local":
            count = verify_war(ROOT / "target/classes", ROOT / "target/ROOT.war")
            print(f"PASS WAR matches {count} compiled classes", flush=True)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=GOALS, nargs="?", default="local")
    raise SystemExit(run(parser.parse_args().mode))
