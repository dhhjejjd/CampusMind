"""Create and run two workspace-only MySQL 8 instances. Stop with Ctrl+C."""
import os,re
import argparse, pathlib, subprocess, time, socket, sys
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--bin",required=True,type=pathlib.Path);ap.add_argument("--data",required=True,type=pathlib.Path)
    a=ap.parse_args();base=a.data.resolve();base.mkdir(parents=True,exist_ok=True)
    mysqld=str(a.bin/"mysqld.exe");mysql=str(a.bin/"mysql.exe")
    marker=base/".campus-mysql-lab"
    if any(base.iterdir()) and not marker.exists():raise SystemExit("Use a new, empty lab directory.")
    marker.touch(exist_ok=True)
    app_pw=os.environ["CAMPUS_DB_PASSWORD"];repl_pw=os.environ["CAMPUS_REPL_PASSWORD"]
    if not all(re.fullmatch(r"[a-zA-Z0-9_-]{8,128}",v) for v in (app_pw,repl_pw)):raise ValueError("Invalid DB credential format")
    processes=[];owned_ports=[]
    def sql(port,stmt):
        return subprocess.run([mysql,"--no-defaults","--protocol=TCP","-h127.0.0.1",f"-P{port}","-uroot","--default-character-set=utf8mb4","-N"],input=stmt.encode(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True).stdout.decode("utf8","replace")
    try:
        for idx,port in enumerate((19361,19362),1):
            with socket.socket() as sock:sock.bind(("127.0.0.1",port))
            d=base/f"db{idx}";fresh=not d.exists()
            opts=[mysqld,"--no-defaults","--datadir="+str(d),"--basedir="+str(a.bin.parent),"--server-id="+str(idx),"--mysqlx=OFF","--gtid-mode=ON","--enforce-gtid-consistency=ON","--log-bin="+str(base/f"bin{idx}"),"--bind-address=127.0.0.1","--port="+str(port),"--log-error="+str(base/f"mysql{idx}.log")]
            if idx==2:opts.append("--read-only=ON")
            if fresh:subprocess.run(opts+["--initialize-insecure"],check=True)
            processes.append(subprocess.Popen(opts));owned_ports.append(port);deadline=time.monotonic()+45
            while True:
                try:sql(port,"SELECT 1;");break
                except subprocess.CalledProcessError:
                    if time.monotonic()>deadline:raise
                    time.sleep(.25)
        if not sql(19362,"SHOW REPLICA STATUS;"):
            sql(19361,f"CREATE USER IF NOT EXISTS 'replicator'@'%' IDENTIFIED BY '{repl_pw}'; GRANT REPLICATION SLAVE ON *.* TO 'replicator'@'%';")
            sql(19362,f"CHANGE REPLICATION SOURCE TO SOURCE_HOST='127.0.0.1', SOURCE_PORT=19361,SOURCE_USER='replicator',SOURCE_PASSWORD='{repl_pw}',SOURCE_AUTO_POSITION=1,GET_SOURCE_PUBLIC_KEY=1; START REPLICA; SET GLOBAL read_only=ON;")
        if not sql(19361,"SHOW DATABASES LIKE 'campus';"):
            ddl=(pathlib.Path(__file__).parent/"init.sql").read_text("utf8")
            sql(19361,ddl.replace("CREATE USER 'replicator'","CREATE USER IF NOT EXISTS 'replicator'"))
        sql(19361,"USE campus;"+(pathlib.Path(__file__).parent/"lab/change-schema.sql").read_text("utf8-sig"))
        sql(19361,f"CREATE USER IF NOT EXISTS 'app'@'%' IDENTIFIED BY '{app_pw}'; GRANT SELECT,INSERT,UPDATE,DELETE ON campus.* TO 'app'@'%';")
        print("Primary 19361, replica 19362 are running",flush=True)
        while all(p.poll() is None for p in processes):time.sleep(1)
    finally:
        for port in reversed(owned_ports):
            try:sql(port,"SHUTDOWN;")
            except Exception:pass
        for p in processes:
            if p.poll() is None:p.terminate()
if __name__=="__main__":main()

