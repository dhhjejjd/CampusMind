"""Check real HTTP dispatch on an isolated copy of the packaged WAR and external Tomcat."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.request
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from run_spring_checks import ports, ready

ROOT = Path(__file__).resolve().parents[1]
PROBE = """
package probe;
import jakarta.servlet.*;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
public class ThreadCheck implements Filter {
    public void doFilter(ServletRequest req, ServletResponse resp, FilterChain next)
            throws IOException, ServletException {
        var http = (HttpServletResponse) resp;
        http.setHeader("X-Test-Dispatch", Runtime.version().feature() + "/" + Thread.currentThread().isVirtual());
        next.doFilter(req, resp);
    }
}
"""
WEB_XML = """<web-app xmlns="https://jakarta.ee/xml/ns/jakartaee" version="6.0">
<filter><filter-name>probe</filter-name><filter-class>probe.ThreadCheck</filter-class></filter>
<filter-mapping><filter-name>probe</filter-name><url-pattern>/actuator/health</url-pattern></filter-mapping>
</web-app>"""


def exercise(home, base, enabled):
    port, = ports(1)
    for sub in ("temp", "work", "logs", "webapps"):
        (base / sub).mkdir(parents=True)
    shutil.copytree(home / "conf", base / "conf")
    xml = base / "conf/server.xml"
    if enabled:
        subprocess.run(["java", ROOT / "ops/ConfigureTomcat.java", xml], check=True)
    server = ET.parse(xml)
    server.getroot().set("port", "-1")
    connector, = server.findall("./Service/Connector[@port='8080']")
    connector.set("port", str(port))
    connector.set("address", "127.0.0.1")
    if not enabled:
        connector.set("useVirtualThreads", "false")
    server.write(xml, encoding="utf-8")
    app = base / "webapps/ROOT"
    with ZipFile(ROOT / "target/ROOT.war") as war:
        war.extractall(app)
    source = base / "ThreadCheck.java"
    source.write_text(PROBE, encoding="utf-8")
    # Only the disposable WAR has this filter. No probe URL or header ships.
    with (app / "WEB-INF/web.xml").open("x", encoding="utf-8") as out:
        out.write(WEB_XML)
    subprocess.run(["javac", "-proc:none", "-cp", home / "lib/servlet-api.jar", "-d",
                    app / "WEB-INF/classes", source], check=True)
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "JAVA_HOME", "PATH", "WINDIR", "SYSTEMROOT", "TMP", "TEMP", "LANG"}}
    log = base / "probe.log"
    url = f"http://127.0.0.1:{port}"
    command = ["java", "-XX:TieredStopAtLevel=1", "-Dcampus.local=true", "-Dspring.main.lazy-initialization=true",
               "-Dcampus.jdbc=jdbc:h2:mem:dispatch;MODE=MySQL;DATABASE_TO_LOWER=TRUE",
               f"-Dcatalina.home={home}", f"-Dcatalina.base={base}", f"-Djava.io.tmpdir={base / 'temp'}",
               "-cp", os.pathsep.join(str(home / "bin" / name) for name in ("bootstrap.jar", "tomcat-juli.jar")),
               "org.apache.catalina.startup.Bootstrap", "start"]
    with log.open("wb") as stream, subprocess.Popen(command, cwd=base, env=env, stdout=stream, stderr=subprocess.STDOUT) as proc:
        try:
            ready(url, log)
            with urllib.request.urlopen(url + "/actuator/health", timeout=5) as response:
                observed = response.getheader("X-Test-Dispatch")
                if json.load(response).get("status") != "UP" or observed != f"21/{str(enabled).lower()}":
                    raise RuntimeError(f"Unexpected HTTP dispatch {observed}, virtual expected={enabled}")
                print(f"TOMCAT_HTTP status={response.status} jdk/isVirtual={observed}", flush=True)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)


if __name__ == "__main__":
    tomcat = Path(os.environ.get("CM_TOMCAT", ROOT / ".runtime/apache-tomcat-10.1.34")).resolve()
    with tempfile.TemporaryDirectory(prefix="dispatch-") as tmp:
        for flag in (False, True):
            exercise(tomcat, Path(tmp) / str(flag), flag)
