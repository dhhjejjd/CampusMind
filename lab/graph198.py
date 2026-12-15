"""Optional empty Neo4j graph test. Run only in a build checkout, after packaging."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import subprocess
import sys
import xml.etree.ElementTree as tree

root = Path(__file__).resolve().parents[1]
lib = Path(os.environ["CM_NEO_LIB"]).resolve(strict=True)
maven = Path(os.environ["CM_MVN"]).resolve(strict=True)
if not list(lib.glob("neo4j-*.jar")) or not (root/"target/ROOT.war").exists():
    raise SystemExit("Missing standalone Neo4j libraries or packaged WAR")
env = {k:v for k,v in os.environ.items() if not k.upper().startswith(("CM_", "NEO4J", "CAMPUS_", "AI_", "DEEPSEEK", "OPENAI"))}
with TemporaryDirectory(prefix="empty198-") as tmp:
    subprocess.run(["javac", "-proc:none", "-cp", str(lib/"*"), "-d", tmp, "lab/EmptyGraph198.java"],
                   cwd=root, env=env, check=True)
    with subprocess.Popen(["java", "-Xmx640m", "-Djava.io.tmpdir="+tmp,
                           "-cp", os.pathsep.join([tmp, str(lib/"*")]), "EmptyGraph198"],
                          cwd=tmp, env=env, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as db:
        try:
            line = next((line for line in db.stdout if line.startswith("FIXTURE=")), "")
            if not line:
                raise RuntimeError("Empty graph unavailable")
            port = int(line.split("=")[1])
            if port <= 1024 or port > 65535 or db.poll() is not None:
                raise RuntimeError("Expected private ephemeral port")
            print("Temporary graph ready", flush=True)
            subprocess.run([str(maven), "-o", "-B", "test"], cwd=root, timeout=210, check=True,
                           env=dict(env, CAMPUS_EMPTY_GRAPH_TEST_PORT=str(port)))
            report = root/"target/surefire-reports/TEST-campus.VenueGraphTest.xml"
            suite = tree.parse(report).getroot()
            if not suite.findall("testcase") or suite.findall(".//skipped"):
                raise RuntimeError("VenueGraphTest must actually execute")
        finally:
            db.communicate(input="\n", timeout=60)
            if db.returncode:
                sys.exit("Fixture failed")
print("PASS temporary graph shut down and removed")
