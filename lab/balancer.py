"""Render a validated Nginx policy from the shipped gateway template."""
from pathlib import Path
import argparse

POLICIES={'round-robin':'','least-connections':'least_conn;','ip-hash':'ip_hash;'}
MARK='# Insert least_conn; or ip_hash; on the following line to switch strategy.'
def render(template,strategy):
    if template.count(MARK)!=1:raise ValueError('unexpected gateway template')
    return template.replace(MARK,POLICIES[strategy])
def portable(template):
    """Keep the local gateway on its own prefix and serve the packaged UI from Tomcat."""
    lines=[line for line in template.splitlines() if "stub_status;" not in line]
    return ("\n".join(lines).replace("/tmp/campus-","temp/campus-")
            .replace("/var/log/nginx/access.log","logs/access.log")
            .replace("set $ui frontend:8080;","").replace("http://$ui","http://campus"))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('strategy',choices=POLICIES)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    template=Path(__file__).resolve().parents[1]/'nginx.conf'
    if args.out.resolve()==template:raise SystemExit('choose a separate output file')
    args.out.write_text(render(template.read_text('utf8'),args.strategy),'utf8')
