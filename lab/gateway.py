"""Expose three loopback-only gateway listeners, one per strategy."""
import argparse, pathlib, subprocess
p=argparse.ArgumentParser();p.add_argument("nginx",type=pathlib.Path);p.add_argument("directory",type=pathlib.Path);a=p.parse_args()
base=a.directory.resolve();base.mkdir(exist_ok=True,parents=True);(base/"logs").mkdir(exist_ok=True);(base/"temp").mkdir(exist_ok=True)
template=(pathlib.Path(__file__).resolve().parents[1]/"nginx.conf").read_text()
from balancer import portable
template=portable(template)
(base/"temp").mkdir(exist_ok=True)
upstreams=[];servers=[]
for name,policy,port in [("round_robin","",18080),("least_conn","least_conn;",18083),("ip_hash","ip_hash;",18084)]:
    upstreams.append(f"upstream {name} {{ {policy} server 127.0.0.1:18081; server 127.0.0.1:18082; }}")
    server=template[template.index("  server { listen 80;"):template.rindex("}")].replace("listen 80","listen 127.0.0.1:"+str(port)).replace("http://campus","http://"+name)
    servers.append(server)
conf=template[:template.index("  upstream")]+ "\n".join(upstreams+servers)+"\n}"
(base/"lab.conf").write_text(conf)
subprocess.run([str(a.nginx.resolve()),"-p",str(base)+"/","-c","lab.conf","-g","daemon off;"],cwd=base,check=True)

