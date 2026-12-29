"""Start an isolated Tomcat + H2 + separate RMI JVM. No Docker required."""
from contextlib import contextmanager
import argparse, hashlib, json, os, pathlib, secrets, shutil, socket, subprocess, tempfile, time, zipfile

def auxiliary_port(args):
    # Tomcat and RMI start later. Do not reassign their requested ports to H2 or the library.
    reserved = {args.port, args.rmi_port, args.rmi_service_port}
    for _ in range(32):
        with socket.socket() as candidate:
            candidate.bind((args.bind_host, 0))
            port = candidate.getsockname()[1]
            if port not in reserved:
                return port
    raise RuntimeError("No distinct local port available")

def probe_host(args):
    # Wildcard interfaces are valid bind targets but not valid client targets.
    return "127.0.0.1" if args.bind_host in ("0.0.0.0", "::") else args.bind_host

@contextmanager
def shared_database(args, h2, data, jdbc):
    if args.native:
        yield jdbc
        return
    if args.shared_h2_port:
        yield f"jdbc:h2:tcp://{probe_host(args)}:{args.shared_h2_port}/./campus;MODE=MySQL;DATABASE_TO_LOWER=TRUE"
        return
    port = auxiliary_port(args)
    cmd = [args.java, f"-Dh2.bindAddress={args.bind_host}", "-cp", str(h2),
           "org.h2.tools.Server", "-tcp", "-tcpPort", str(port), "-baseDir", str(data)]
    server = subprocess.Popen(cmd)
    try:
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if server.poll() is not None:
                raise RuntimeError("Portable H2 server exited before becoming ready")
            try:
                with socket.create_connection((probe_host(args), port), timeout=.4):
                    break
            except OSError:
                time.sleep(.1)
        else:
            raise TimeoutError("Portable H2 server did not open its loopback port")
        yield f"jdbc:h2:tcp://{probe_host(args)}:{port}/./campus;MODE=MySQL;DATABASE_TO_LOWER=TRUE"
    finally:
        server.terminate()
        server.wait()

def portable_migration_files(root):
    return [
        root / "lab/change-schema.sql",
        root / "lab/attendance.sql",
        root / "lab/student-chat.sql",
        root / "lab/spring-phase2.sql",
        root / "src/main/resources/rounds.sql",
        root / "lab/shifts.sql",
        root / "lab/preparation.sql",
        root / "lab/forum.sql",
        root / "lab/venue-migration.sql",
    ]


def portable_schema_signature(root):
    h = hashlib.sha256()
    h.update(b"portable-template-v1\0")
    inputs = [root / "local-schema.sql", *portable_migration_files(root),
              root / "portable_demo_fixture.json"]
    for path in inputs:
        data = path.read_bytes()
        h.update(path.relative_to(root).as_posix().encode("utf-8"))
        h.update(len(data).to_bytes(8, "big"))
        h.update(data)
    for path in sorted((root / "src/main/webapp/assets/event-posters").glob("*.jpg")):
        data = path.read_bytes()
        h.update(path.relative_to(root).as_posix().encode("utf-8"))
        h.update(len(data).to_bytes(8, "big"))
        h.update(data)
    return h.hexdigest()


def install_portable_template(args, root, h2, jdbc, data, signature):
    """Copy an integrity-checked preinitialized demo database into a fresh directory."""
    from portable_accounts import template_compatible
    folder = root / "portable-template"
    database = folder / "campus.mv.db"
    manifest_path = folder / "manifest.json"
    if not template_compatible(data) or not database.is_file() or not manifest_path.is_file():
        return False
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        expected_size = int(manifest["databaseBytes"])
        if (manifest["formatVersion"] != 1
                or manifest["schemaSignature"] != signature
                or expected_size <= 0 or expected_size > 8 * 1024 * 1024
                or database.stat().st_size != expected_size):
            return False
        digest = hashlib.sha256()
        with database.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != manifest["databaseSha256"]:
            return False
        if manifest["h2Sha256"] != hashlib.sha256(h2.read_bytes()).hexdigest():
            return False
        staged = data / ".campus.template.tmp"
        shutil.copyfile(database, staged)
        staged.replace(data / "campus.mv.db")
        (data / ".schema.stamp").write_text(signature, encoding="utf-8")
        return True
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return False


def run_portable_migrations(args, root, h2, jdbc, data, allow_template=True):
    migration_files = portable_migration_files(root)
    db_exists = (data / "campus.mv.db").exists()
    stamp_val = portable_schema_signature(root)
    stamp_file = data / ".schema.stamp"

    if (not db_exists and allow_template
            and install_portable_template(args, root, h2, jdbc, data, stamp_val)):
        from portable_accounts import materialize_fixture_vault
        materialize_fixture_vault(data)
        return

    if not db_exists or not stamp_file.exists() or stamp_file.read_text(encoding="utf-8").strip() != stamp_val:
        parts = []
        if not db_exists:
            parts.append((root / "local-schema.sql").read_text(encoding="utf-8-sig"))
        for p in migration_files:
            parts.append(p.read_text(encoding="utf-8-sig"))
        pictures = {"天文科普讲座": "sky-0", "校园影像工作坊": "workshop-0", "湿地声景分享会": "nature-0", "春季摄影展": "photo-0"}
        for title, filename in pictures.items():
            image = (root / "src/main/webapp/assets/event-posters" / (filename + ".jpg")).read_bytes()
            version = hashlib.sha256(image).hexdigest()[:32]
            parts.append(f"INSERT INTO event_art SELECT id,'{version}',X'{image.hex()}' FROM events e WHERE title='{title}' AND NOT EXISTS(SELECT 1 FROM event_art a WHERE a.event_id=e.id);")
        with tempfile.TemporaryDirectory() as scratch:
            combined = pathlib.Path(scratch) / "all-migrations.sql"
            combined.write_text("\n;\n".join(parts), encoding="utf-8")
            subprocess.run([args.java, "-cp", str(h2), "org.h2.tools.RunScript", "-url", jdbc, "-user", "sa", "-script", str(combined)], check=True)
        stamp_file.write_text(stamp_val, encoding="utf-8")

    from portable_accounts import initialize
    initialize(args.java, h2, jdbc, data)

def prepare_webapp_dir(root, data, war, h2, native):
    # Maven already materializes target/ROOT while packaging. Portable mode can
    # mount that verified build tree directly and avoid extracting the same WAR
    # into every fresh demo directory. The per-directory extraction remains a
    # fallback for a WAR-only checkout and for native mode.
    materialized = root / "target/ROOT"
    if not native and (materialized / "WEB-INF/classes").is_dir():
        return materialized
    cache_root = data / "webapp-cache"
    stamp_file = data / ".war.stamp"
    st = war.stat()
    war_sig = f"{st.st_size}:{st.st_mtime_ns}"
    if not cache_root.is_dir() or not stamp_file.exists() or stamp_file.read_text(encoding="utf-8").strip() != war_sig:
        if cache_root.exists():
            shutil.rmtree(cache_root, ignore_errors=True)
        cache_root.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(war) as z:
            z.extractall(cache_root)
        stamp_file.write_text(war_sig, encoding="utf-8")

    # Fast-sync freshly built UI assets & 3D campus GLB so UI tweaks skip slow Maven WAR packaging
    ui_dist_src = root / "src/main/webapp/ui-dist"
    ui_dist_dst = cache_root / "ui-dist"
    if ui_dist_src.is_dir():
        src_idx = ui_dist_src / "index.html"
        dst_idx = ui_dist_dst / "index.html"
        need_ui = (not dst_idx.exists()) or (src_idx.exists() and src_idx.stat().st_mtime_ns > dst_idx.stat().st_mtime_ns)
        if need_ui:
            if ui_dist_dst.exists():
                shutil.rmtree(ui_dist_dst, ignore_errors=True)
            shutil.copytree(ui_dist_src, ui_dist_dst)
        root_idx_dst = cache_root / "index.html"
        if src_idx.exists() and ((not root_idx_dst.exists()) or src_idx.stat().st_mtime_ns > root_idx_dst.stat().st_mtime_ns or src_idx.stat().st_size != root_idx_dst.stat().st_size):
            shutil.copy2(src_idx, root_idx_dst)

    # Keep the selected map, authored meshes and their shared tiles in sync.
    assets = ("campus-world-v3.glb", "campus-world-neutral.glb", "campus-geo-neutral.json",
              *(f"pbr/{surface}-neutral.webp" for surface in ("facade", "landscape", "paving", "road", "roof")))
    for name in assets:
        src = root / "src/main/webapp/assets" / name
        dst = cache_root / "assets" / name
        if src.is_file() and (not dst.exists() or src.stat().st_size != dst.stat().st_size
                              or src.stat().st_mtime_ns > dst.stat().st_mtime_ns):
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    codecs_src = root / "src/main/webapp/assets/twin-codecs"
    codecs_dst = cache_root / "assets/twin-codecs"
    if codecs_src.is_dir():
        for src_file in codecs_src.rglob("*"):
            if not src_file.is_file():
                continue
            dst_file = codecs_dst / src_file.relative_to(codecs_src)
            if (not dst_file.exists()) or src_file.stat().st_size != dst_file.stat().st_size or src_file.stat().st_mtime_ns > dst_file.stat().st_mtime_ns:
                dst_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_file, dst_file)

    asset_source = os.getenv("CAMPUS_CATALOG_DIR")
    if asset_source:
        source = pathlib.Path(asset_source).resolve(strict=True)
        if not (source / "campus-config.json").is_file():
            raise SystemExit("campus-config.json missing from CAMPUS_CATALOG_DIR")
        for item in source.iterdir():
            if item.is_file() and (item.name == "campus-config.json" or item.suffix.lower() in {".webp", ".png", ".jpg", ".jpeg"}):
                shutil.copy2(item, cache_root / "assets" / item.name)

    if not native and not list((cache_root / "WEB-INF/lib").glob("h2-*.jar")):
        shutil.copy(h2, cache_root / "WEB-INF/lib")

    return cache_root

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--tomcat",required=True,type=pathlib.Path)
    ap.add_argument("--native",action="store_true");ap.add_argument("--second",action="store_true");ap.add_argument("--h2",type=pathlib.Path)
    ap.add_argument("--java",default="java")
    ap.add_argument("--bind-host",default=os.getenv("CAMPUS_BIND_HOST","127.0.0.1"),help="Interface for the web and portable H2 services")
    ap.add_argument("--rmi-host",default=os.getenv("CAMPUS_RMI_HOST",None),help="RMI advertised/bind host; defaults to bind host")
    ap.add_argument("--rmi-port",type=int,default=1099);ap.add_argument("--rmi-service-port",type=int,default=1100)
    ap.add_argument("--port",type=int,default=18081)
    ap.add_argument("--data",type=pathlib.Path,default=pathlib.Path("local-data"))
    ap.add_argument("--shared-h2-port",type=int,help="For a second node, use the running primary node's loopback H2 TCP port")
    args=ap.parse_args()
    if not args.rmi_host: args.rmi_host="127.0.0.1" if args.bind_host=="0.0.0.0" else args.bind_host
    if args.shared_h2_port and (args.native or not args.second or not 1<=args.shared_h2_port<=65535):
        ap.error("--shared-h2-port requires a portable --second node and a valid port")
    root=pathlib.Path(__file__).resolve().parent
    home=args.tomcat.resolve(); h2=args.h2.resolve() if args.h2 else None
    data=args.data.resolve(); data.mkdir(parents=True,exist_ok=True)
    for port in ((args.port,) if args.second else (args.port,args.rmi_port,args.rmi_service_port)):
        with socket.socket() as sock:sock.bind((args.bind_host,port))
    war=root/"target/ROOT.war"
    if not war.is_file():raise SystemExit("Run npm ci, npm run build and mvn package first.")
    jdbc="jdbc:h2:file:"+str(data/"campus")+";MODE=MySQL;DATABASE_TO_LOWER=TRUE;AUTO_SERVER=TRUE"
    if not args.native and not args.shared_h2_port:
        run_portable_migrations(args, root, h2, jdbc, data)
    webapp_root = prepare_webapp_dir(root, data, war, h2, args.native)
    with shared_database(args, h2, data, jdbc) as jdbc, tempfile.TemporaryDirectory(prefix="tomcat-",dir=data) as tmp:
        base=pathlib.Path(tmp)
        shutil.copytree(home/"conf",base/"conf")
        xml=base/"conf/server.xml"
        gzip_attrs=' compression="on" compressionMinSize="256" compressibleMimeType="text/html,text/xml,text/plain,text/css,text/javascript,application/javascript,application/json,application/wasm"'
        conf=xml.read_text(encoding="utf-8").replace('port="8005"','port="-1"').replace('port="8080"','address="'+args.bind_host+'" port="'+str(args.port)+'"'+gzip_attrs)
        # Point Tomcat Host appBase directly to cached webapp-cache via ROOT.xml context
        conf = conf.replace("%r", "%m %U %H")
        xml.write_text(conf, encoding="utf-8")
        # Skip JSP TLD scanning across all JARs (project uses zero taglibs; cuts ~30s off Tomcat boot)
        ctx_xml = base / "conf/context.xml"
        if ctx_xml.is_file():
            ctx_text = ctx_xml.read_text(encoding="utf-8")
            if "tldSkip" not in ctx_text and "</Context>" in ctx_text:
                ctx_text = ctx_text.replace("</Context>", '  <JarScanner><JarScanFilter tldSkip="*.jar" /></JarScanner>\n</Context>', 1)
                ctx_xml.write_text(ctx_text, encoding="utf-8")
        for sub in ["temp","logs","work","webapps","conf/Catalina/localhost"]:
            (base/sub).mkdir(parents=True, exist_ok=True)
        root_ctx = base / "conf/Catalina/localhost/ROOT.xml"
        doc_base = str(webapp_root).replace("&", "&amp;").replace('"', "&quot;")
        root_ctx.write_text(f'<Context docBase="{doc_base}" reloadable="false" />\n', encoding="utf-8")

        common=[args.java,"-Dfile.encoding=UTF-8","-Dcampus.rmi="+args.rmi_host,"-Dcampus.rmiPort="+str(args.rmi_port),"-Dcampus.rmiServicePort="+str(args.rmi_service_port)]
        rmi_cp=os.pathsep.join([str(webapp_root/"WEB-INF/classes"),str(webapp_root/"WEB-INF/lib/*")])
        rmi_db="jdbc:mysql://"+os.getenv("CAMPUS_PRIMARY_HOST","127.0.0.1")+":"+os.getenv("CAMPUS_PRIMARY_PORT","19361")+"/campus?allowPublicKeyRetrieval=true&useSSL=false" if args.native else jdbc
        rmi_env=dict(os.environ)
        if not args.native:rmi_env["CAMPUS_DB_PASSWORD"]=""
        registry=None if args.second else subprocess.Popen(common+["-Dcampus.identityJdbc="+rmi_db,"-Dcampus.identityUser="+("app" if args.native else "sa"),"-cp",rmi_cp,"campus.infra.Eligibility"],env=rmi_env)
        try:
            cp=os.pathsep.join(str(home/"bin"/name) for name in ("bootstrap.jar","tomcat-juli.jar"))
            native=["-Dcampus.primary="+os.getenv("CAMPUS_PRIMARY_HOST","127.0.0.1")+":"+os.getenv("CAMPUS_PRIMARY_PORT","19361"),"-Dcampus.replica="+os.getenv("CAMPUS_REPLICA_HOST",os.getenv("CAMPUS_PRIMARY_HOST","127.0.0.1"))+":"+os.getenv("CAMPUS_REPLICA_PORT","19362"),"-Dcampus.mq="+os.getenv("CAMPUS_MQ_HOST",args.bind_host),"-Dcampus.mqPort="+os.getenv("CAMPUS_MQ_PORT","15673"),"-Dcampus.cache="+os.getenv("CAMPUS_CACHE_HOST",args.bind_host),"-Dcampus.cachePort="+os.getenv("CAMPUS_CACHE_PORT","11221"),"-Dcampus.graph="+os.getenv("CAMPUS_GRAPH_URL","bolt://"+args.bind_host+":17687"),"-Dcampus.graphLab=true"]
            mode=native if args.native else [
                "-Dcampus.local=true","-Dcampus.jdbc="+jdbc,
                "-Dspring.main.lazy-initialization=true",
            ]
            fast_start=[] if args.native else ["-XX:TieredStopAtLevel=1","-XX:+UseSerialGC"]
            opens=["--add-opens=java.base/java.lang=ALL-UNNAMED","--add-opens=java.base/java.io=ALL-UNNAMED","--add-opens=java.base/java.util=ALL-UNNAMED","--add-opens=java.rmi/sun.rmi.transport=ALL-UNNAMED"]
            if args.native:
                cmd=[args.java,*opens,*common[1:],*mode,"-Dcampus.node=tomcat-"+str(args.port),"-Dsun.rmi.transport.tcp.responseTimeout=3000","-Dsun.rmi.transport.connectionTimeout=3000","-Dcatalina.home="+str(home),"-Dcatalina.base="+str(base),"-Djava.io.tmpdir="+str(base/"temp"),"-cp",cp,"org.apache.catalina.startup.Bootstrap","start"]
            else:
                embedded_cp=os.pathsep.join([
                    str(webapp_root/"WEB-INF/classes"),
                    str(webapp_root/"WEB-INF/lib/*"),
                    str(home/"lib/*"),
                    str(home/"bin/tomcat-juli.jar"),
                ])
                cmd=[args.java,*fast_start,*opens,*common[1:],*mode,
                     "-Dcampus.embedded=true","-Dcampus.node=portable-"+str(args.port),
                     "-Dserver.address="+args.bind_host,"-Dserver.port="+str(args.port),
                     "-Dserver.servlet.register-default-servlet=true",
                     "-Dspring.web.resources.static-locations="+webapp_root.as_uri()+"/",
                     "-Djava.io.tmpdir="+str(base/"temp"),"-cp",embedded_cp,
                     "campus.CampusApplication"]
            env=dict(os.environ)
            library=None
            if not args.native and not env.get("CAMPUS_AI_URL") and env.get("CAMPUS_LIBRARY_PYTHON"):
                # Share only with this child pair, never via argv or a file.
                if not env.get("INTERNAL_API_TOKEN", "").strip():
                    env["INTERNAL_API_TOKEN"] = secrets.token_urlsafe(32)
                port=auxiliary_port(args)
                library_host=env.get("CAMPUS_LIBRARY_HOST",args.bind_host)
                library=subprocess.Popen([env["CAMPUS_LIBRARY_PYTHON"],"-m","uvicorn","app:app","--host",library_host,"--port",str(port),"--no-access-log"],
                    cwd=root/"ai-service",env=dict(env,DATA_DIR=str(data/"library"),IDENTITY_URL=f"http://{args.bind_host}:{args.port}/api/auth/me",CAMPUS_LIBRARY_MODE="portable"))
                env["CAMPUS_AI_URL"]=f"http://{library_host}:{port}"
            server=subprocess.Popen(cmd,env=env)
            try:
                public=os.getenv("CAMPUS_PUBLIC_URL",f"http://{args.bind_host}:{args.port}")
                print(public,flush=True)
                server.wait()
            finally:
                server.terminate();server.wait()
                if library:library.terminate();library.wait()
        finally:
            if registry:registry.terminate();registry.wait()
if __name__=="__main__":main()
