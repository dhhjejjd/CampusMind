"""Preview or apply a deployment-defined audit retention period using a maintenance account."""
import argparse, os, subprocess, time
p=argparse.ArgumentParser()
p.add_argument("--mysql",required=True);p.add_argument("--host",default="127.0.0.1");p.add_argument("--port",type=int,default=3306);p.add_argument("--user",required=True)
p.add_argument("--days",required=True,type=int);p.add_argument("--apply",action="store_true");a=p.parse_args()
if a.days<1:p.error("days must be positive")
cutoff=int(time.time())-a.days*86400
cmd=[a.mysql,"--no-defaults","--protocol=TCP","-h"+a.host,"-P"+str(a.port),"-u"+a.user,"-NB","campus"]
sql=f"SELECT COUNT(*) FROM auth_audit WHERE at_time<{cutoff}"
if a.apply:sql=f"START TRANSACTION;DELETE FROM auth_audit WHERE at_time<{cutoff};SELECT ROW_COUNT();COMMIT"
result=subprocess.check_output(cmd+["-e",sql],text=True).strip()
print(("deleted" if a.apply else "eligible"),result,"cutoff",cutoff)
