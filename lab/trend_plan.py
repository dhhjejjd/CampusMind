"""Measure the actual trend-query predicate with a session-local synthetic fixture."""
import argparse
import json
import pathlib
import subprocess
p=argparse.ArgumentParser()
p.add_argument("--mysql",required=True)
p.add_argument("--port",type=int,default=19361)
p.add_argument("--report",required=True)
a=p.parse_args()
digits="(SELECT 0 n UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4 UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL SELECT 8 UNION ALL SELECT 9)"
q="EXPLAIN ANALYZE SELECT FLOOR(at_time/300)*300 bucket,COUNT(*) n FROM trend_fixture WHERE action='/checkin' AND at_time>=48000 GROUP BY bucket ORDER BY bucket;"
sql=f"""CREATE TEMPORARY TABLE trend_fixture(id INT PRIMARY KEY,action VARCHAR(32),at_time BIGINT);
INSERT INTO trend_fixture SELECT n,IF(MOD(n,5)=0,'/checkin','/join'),n FROM
(SELECT a.n+10*b.n+100*c.n+1000*d.n+10000*e.n AS n FROM {digits} a CROSS JOIN {digits} b CROSS JOIN {digits} c CROSS JOIN {digits} d CROSS JOIN {digits} e) t WHERE n<50000;
CREATE TEMPORARY TABLE saved_counts AS SELECT FLOOR(at_time/300)*300 bucket,COUNT(*) n FROM trend_fixture WHERE action='/checkin' AND at_time>=48000 GROUP BY bucket;
SELECT 'PLAN_BEFORE';{q}
ALTER TABLE trend_fixture ADD INDEX ix_audit_action_time(action,at_time);
SELECT 'PLAN_AFTER';{q}
SELECT 'MATCHED',COUNT(*),SUM(result.n) FROM (SELECT FLOOR(at_time/300)*300 bucket,COUNT(*) n FROM trend_fixture WHERE action='/checkin' AND at_time>=48000 GROUP BY bucket) result JOIN saved_counts USING(bucket,n);
"""
args=[a.mysql,"--no-defaults","--protocol=TCP","--host=127.0.0.1",f"--port={a.port}","--user=root","--batch","--raw","--skip-column-names","campus"]
plans=subprocess.run(args,input=sql,text=True,capture_output=True,check=True).stdout
before,after=plans.split("PLAN_AFTER")
assert 'MATCHED\t7\t400' in after
assert 'Table scan on trend_fixture' in before and 'ix_audit_action_time' in after
report=dict(engine="MySQL",rows=50000,matching=400,fixture="session-local synthetic audit rows",before=before.strip(),after=after.strip())
pathlib.Path(a.report).write_text(json.dumps(report,ensure_ascii=False,indent=2),"utf8")
