"""Offline regression for the Android home projection and in-memory text hand-off."""
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as ET


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def main():
    base = Path(__file__).resolve().parents[1] / "android"
    jar = Path(os.getenv("CAMPUS_ANDROID_TOOLS", ".runtime/android-tools")).resolve() / "json.jar"
    require(sha256(jar.read_bytes()).hexdigest() ==
            "3cf6cd6892e32e2b4c1c39e0f52f5248a2f5b37646fdfbb79a66b46b618414ed", "verified org.json required")
    manifest = ET.parse(base / "AndroidManifest.xml")
    ns = "{http://schemas.android.com/apk/res/android}"
    activity = manifest.find(f"application/activity[@{ns}name='.Main']")
    require(activity is not None and activity.get(ns + "launchMode") == "singleTask"
            and activity.get(ns + "windowSoftInputMode") == "adjustResize", "entry activity")
    filters = [item for item in activity.findall("intent-filter")
               if any(a.get(ns+"name") == "android.intent.action.SEND" for a in item.findall("action"))]
    require(len(filters) == 1 and [d.get(ns+"mimeType") for d in filters[0].findall("data")] ==
            ["text/plain"], "one text-only inbound filter")
    names = ["Api", "SitePair", "ReviewLogin", "PeerApi", "TicketAction", "ResumeTasks", "PlanApi", "Today", "HomeCard", "ShareDraft"]
    with tempfile.TemporaryDirectory() as out:
        subprocess.run(["javac", "--release", "17", "-proc:none", "-encoding", "UTF-8",
                        "-cp", str(jar), "-d", out, *[f"src/{n}.java" for n in names],
                        "tools/Probe.java", "tests/PortableOriginTest.java", "tests/Resume245Test.java", "tests/Home257Test.java"],
                       cwd=base, check=True, timeout=60)
        for probe in ["Resume245Test", "Home257Test"]:
            subprocess.run(["java", "-cp", os.pathsep.join([out, str(jar)]),
                            "app.campusmind.mobile." + probe], check=True, timeout=60)
    print("PASS manifest contract. No Android device, keyboard, or screen tested by this command.")


if __name__ == "__main__":
    main()
