"""Two synthetic HTTPS hostnames, confined to one JVM and a temporary directory."""
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import xml.etree.ElementTree as ET

def main():
    android = Path(__file__).resolve().parents[1] / "android"
    app = ET.parse(android / "AndroidManifest.xml").find("application")
    ns = "{http://schemas.android.com/apk/res/android}"
    if app is None or app.get(ns + "networkSecurityConfig") != "@xml/network":
        raise ValueError("Unexpected Android network policy binding")
    policy = ET.parse(android / "res/xml/network.xml")
    if policy.find("base-config").get("cleartextTrafficPermitted") != "false":
        raise ValueError("Cleartext must default to off")
    allowed = set()
    for config in policy.findall(".//domain-config"):
        if config.get("cleartextTrafficPermitted") == "true":
            for domain in config.findall("domain"):
                if domain.get("includeSubdomains", "false") != "false":
                    raise ValueError("Do not allow subdomains")
                allowed.add(domain.text)
    if allowed != {"127.0.0.1", "10.0.2.2"}:
        raise ValueError("Unexpected debug host list")
    print("PASS manifest binding and explicit cleartext hosts")
    jar = Path(os.getenv("CAMPUS_ANDROID_TOOLS", ".runtime/android-tools")).resolve() / "json.jar"
    with tempfile.TemporaryDirectory(prefix="campus-tls-") as tmp:
        hosts = Path(tmp) / "hosts"
        hosts.write_text("127.0.0.1 a.campus.test\n127.0.0.1 b.campus.test\n", encoding="ascii")
        cp = os.pathsep.join((tmp, str(jar)))
        subprocess.run(["javac", "--release", "17", "-proc:none", "-encoding", "UTF-8",
                        "-cp", cp, "-d", tmp, "src/Api.java", "src/SitePair.java",
                        "tests/PortableOriginTest.java"], cwd=android, check=True, timeout=60)
        subprocess.run(["java", "-Djdk.net.hosts.file="+str(hosts), "-cp", cp,
                        "app.campusmind.mobile.PortableOriginTest"], cwd=tmp, check=True,
                       env=dict(os.environ, FIXTURE_PASS=secrets.token_hex(16)), timeout=90)

if __name__ == "__main__":
    main()
