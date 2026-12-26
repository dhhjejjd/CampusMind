"""Exercise Android receipt verification on the JVM. No real device required."""
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

root = Path(__file__).resolve().parents[1] / "android"
tools = Path(os.getenv("CAMPUS_ANDROID_TOOLS", ".runtime/android-tools"))
with tempfile.TemporaryDirectory() as temp:
    jar = tools / "json.jar"
    subprocess.run(["javac", "--release", "17", "-encoding", "UTF-8", "-proc:none", "-cp", jar,
                    "-d", temp, "src/Api.java", "src/TicketAction.java", "tests/Move234Test.java"], cwd=root, check=True)
    subprocess.run(["java", "-cp", os.pathsep.join((temp, str(jar))),
                    "app.campusmind.mobile.Move234Test"], check=True)
    if (tools / "android.jar").exists():
        with zipfile.ZipFile(tools / "tesseract4android-4.9.0.aar") as native:
            tess = native.extract("classes.jar", temp)
        cp = os.pathsep.join(map(str,[tools / "android.jar", tools / "zxing.jar", tess]))
        subprocess.run(["javac", "--release", "17", "-encoding", "UTF-8", "-proc:none", "-cp", cp,
                        "-d", temp, *(root / "src").glob("*.java")], check=True)
        print("PASS Android sources compile")
