"""JVM-only checks for read-only title matching and conflict disclosure."""
import hashlib
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

base = Path(__file__).resolve().parents[1]
jar = Path(os.environ.get("CAMPUS_ANDROID_TOOLS", str(Path.home() / ".campusmind-android-tools"))).resolve() / "json.jar"
if hashlib.sha256(jar.read_bytes()).hexdigest() != "3cf6cd6892e32e2b4c1c39e0f52f5248a2f5b37646fdfbb79a66b46b618414ed":
    raise SystemExit("Verified org.json dependency required")
classes = ["Api", "PlanApi", "TicketAction", "ScheduleCheck", "PosterMatch"]
with TemporaryDirectory() as tmp:
    subprocess.run(["javac", "--release", "17", "-proc:none", "-encoding", "UTF-8",
                    "-cp", str(jar), "-d", tmp, *[f"src/{name}.java" for name in classes],
                    "tests/PosterScheduleTest.java"], cwd=base, check=True, timeout=60)
    subprocess.run(["java", "-cp", os.pathsep.join((tmp, str(jar))),
                    "app.campusmind.mobile.PosterScheduleTest"], check=True, timeout=60)
