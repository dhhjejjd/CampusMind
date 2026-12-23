"""Start an isolated Tomcat + H2 + separate RMI JVM. No Docker required."""
from contextlib import contextmanager
import argparse, os, pathlib, shutil, socket, subprocess, tempfile, time, urllib.request, zipfile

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
    if not args.native and not args.shared_h2_port and not (data/"campus.mv.db").exists():
        subprocess.run([args.java,"-cp",str(h2),"org.h2.tools.RunScript","-url",jdbc,"-user","sa","-script",str(root/"local-schema.sql")],check=True)
    if not args.native and not args.shared_h2_port:
        subprocess.run([args.java,"-cp",str(h2),"org.h2.tools.RunScript","-url",jdbc,"-user","sa","-script",str(root/"lab/change-schema.sql")],check=True)
        subprocess.run([args.java,"-cp",str(h2),"org.h2.tools.RunScript","-url",jdbc,"-user","sa","-script",str(root/"lab/attendance.sql")],check=True)
        subprocess.run([args.java,"-cp",str(h2),"org.h2.tools.RunScript","-url",jdbc,"-user","sa","-script",str(root/"lab/student-chat.sql")],check=True)
        subprocess.run([args.java,"-cp",str(h2),"org.h2.tools.RunScript","-url",jdbc,"-user","sa","-script",str(root/"lab/spring-phase2.sql")],check=True)
        subprocess.run([args.java,"-cp",str(h2),"org.h2.tools.RunScript","-url",jdbc,"-user","sa","-script",str(root/"lab/shifts.sql")],check=True)
        subprocess.run([args.java,"-cp",str(h2),"org.h2.tools.RunScript","-url",jdbc,"-user","sa","-script",str(root/"lab/preparation.sql")],check=True)
        for script in ("forum.sql", "venue-migration.sql"):
            subprocess.run([args.java,"-cp",str(h2),"org.h2.tools.RunScript","-url",jdbc,"-user","sa","-script",str(root/"lab"/script)],check=True)
        # The portable H2 profile has four introductory activities. Preserve any edited cover.
        pictures={"天文科普讲座":"sky-0","校园影像工作坊":"workshop-0","湿地声景分享会":"nature-0","春季摄影展":"photo-0"}
        import hashlib
        with tempfile.TemporaryDirectory() as scratch:
            seed=pathlib.Path(scratch)/"covers.sql"
            statements=[]
            for title,filename in pictures.items():
                image=(root/"src/main/webapp/assets/event-posters"/(filename+".jpg")).read_bytes()
                version=hashlib.sha256(image).hexdigest()[:32]
                statements.append(f"INSERT INTO event_art SELECT id,'{version}',X'{image.hex()}' FROM events e WHERE title='{title}' AND NOT EXISTS(SELECT 1 FROM event_art a WHERE a.event_id=e.id);")
            seed.write_text("\n".join(statements),encoding="utf8")
            subprocess.run([args.java,"-cp",str(h2),"org.h2.tools.RunScript","-url",jdbc,"-user","sa","-script",str(seed)],check=True)
        from portable_accounts import initialize
        initialize(args.java,h2,jdbc,data)
    with shared_database(args, h2, data, jdbc) as jdbc, tempfile.TemporaryDirectory(prefix="tomcat-",dir=data) as tmp:
        base=pathlib.Path(tmp)
        shutil.copytree(home/"conf",base/"conf")
        xml=base/"conf/server.xml"
        conf=xml.read_text().replace('port="8005"','port="-1"').replace('port="8080"','address="'+args.bind_host+'" port="'+str(args.port)+'"')
        xml.write_text(conf.replace("%r", "%m %U %H"))
        for sub in ["temp","logs","work","webapps/ROOT"]:(base/sub).mkdir(parents=True)
        with zipfile.ZipFile(war) as z:z.extractall(base/"webapps/ROOT")
        # A deployment can supply a catalog and its photographs without rebuilding the WAR.
        asset_source=os.getenv("CAMPUS_CATALOG_DIR")
        if asset_source:
            source=pathlib.Path(asset_source).resolve(strict=True)
            if not (source/"campus-config.json").is_file():raise SystemExit("campus-config.json missing from CAMPUS_CATALOG_DIR")
            for item in source.iterdir():
                if item.is_file() and (item.name=="campus-config.json" or item.suffix.lower() in {".webp",".png",".jpg",".jpeg"}):
                    shutil.copy2(item,base/"webapps/ROOT/assets"/item.name)
        if not args.native and not list((base/"webapps/ROOT/WEB-INF/lib").glob("h2-*.jar")):shutil.copy(h2,base/"webapps/ROOT/WEB-INF/lib")
        common=[args.java,"-Dfile.encoding=UTF-8","-Dcampus.rmi="+args.rmi_host,"-Dcampus.rmiPort="+str(args.rmi_port),"-Dcampus.rmiServicePort="+str(args.rmi_service_port)]
        rmi_cp=os.pathsep.join([str(base/"webapps/ROOT/WEB-INF/classes"),str(base/"webapps/ROOT/WEB-INF/lib/*")])
        rmi_db="jdbc:mysql://"+os.getenv("CAMPUS_PRIMARY_HOST","127.0.0.1")+":"+os.getenv("CAMPUS_PRIMARY_PORT","19361")+"/campus?allowPublicKeyRetrieval=true&useSSL=false" if args.native else jdbc
        rmi_env=dict(os.environ)
        if not args.native:rmi_env["CAMPUS_DB_PASSWORD"]=""
        registry=None if args.second else subprocess.Popen(common+["-Dcampus.identityJdbc="+rmi_db,"-Dcampus.identityUser="+("app" if args.native else "sa"),"-cp",rmi_cp,"campus.model.Eligibility"],env=rmi_env)
        try:
            cp=os.pathsep.join(str(home/"bin"/name) for name in ("bootstrap.jar","tomcat-juli.jar"))
            native=["-Dcampus.primary="+os.getenv("CAMPUS_PRIMARY_HOST","127.0.0.1")+":"+os.getenv("CAMPUS_PRIMARY_PORT","19361"),"-Dcampus.replica="+os.getenv("CAMPUS_REPLICA_HOST",os.getenv("CAMPUS_PRIMARY_HOST","127.0.0.1"))+":"+os.getenv("CAMPUS_REPLICA_PORT","19362"),"-Dcampus.mq="+os.getenv("CAMPUS_MQ_HOST",args.bind_host),"-Dcampus.mqPort="+os.getenv("CAMPUS_MQ_PORT","15673"),"-Dcampus.cache="+os.getenv("CAMPUS_CACHE_HOST",args.bind_host),"-Dcampus.cachePort="+os.getenv("CAMPUS_CACHE_PORT","11221"),"-Dcampus.graph="+os.getenv("CAMPUS_GRAPH_URL","bolt://"+args.bind_host+":17687"),"-Dcampus.graphLab=true"]
            mode=native if args.native else ["-Dcampus.local=true","-Dcampus.jdbc="+jdbc]
            cmd=common+mode+["-Dcampus.node=tomcat-"+str(args.port),"-Dsun.rmi.transport.tcp.responseTimeout=3000","-Dsun.rmi.transport.connectionTimeout=3000","-Dcatalina.home="+str(home),"-Dcatalina.base="+str(base),"-Djava.io.tmpdir="+str(base/"temp"),"-cp",cp,"org.apache.catalina.startup.Bootstrap","start"]
            env=dict(os.environ)
            library=None
            if not args.native and not env.get("CAMPUS_AI_URL") and env.get("CAMPUS_LIBRARY_PYTHON"):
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

