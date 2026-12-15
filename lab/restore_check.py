"""Restore a local synthetic campus database to a fresh, isolated schema on the lab engine.
Requires a local lab DBA account. Never persists or prints dump data or credentials.
"""
import argparse, collections, hashlib, json, os, re, subprocess, uuid
from pathlib import Path
ap=argparse.ArgumentParser()
ap.add_argument('--bin',type=Path,required=True)
ap.add_argument('--report',type=Path,required=True)
a=ap.parse_args()
opts=['--no-defaults','--host=127.0.0.1','--port=19361','--protocol=TCP','--user=root','--default-character-set=utf8mb4']
def invoke(exe,args,data=None):
    result=subprocess.run([str(a.bin/(exe+'.exe')),*opts,*args],input=data,capture_output=True,timeout=120)
    if result.returncode: raise RuntimeError(exe+' failed, exit '+str(result.returncode))
    return result.stdout
def sql(statement):return invoke('mysql',['--batch','--skip-column-names'],statement.encode() if isinstance(statement,str) else statement)
def dump(db):
    return invoke('mysqldump',['--set-gtid-purged=OFF','--single-transaction','--skip-add-drop-table','--no-tablespaces','--skip-extended-insert','--hex-blob','--skip-comments','--skip-triggers',db])
def rows(blob):
    tables={}
    for line in blob.splitlines():
        m=re.match(rb'CREATE TABLE `([a-zA-Z0-9_]+)`',line)
        if m:tables[m[1].decode()]=[]
        m=re.match(rb'INSERT INTO `([a-zA-Z0-9_]+)`',line)
        if m:tables[m[1].decode()].append(hashlib.sha256(line).digest())
    return {t:(len(x),hashlib.sha256(b''.join(sorted(x))).hexdigest()) for t,x in tables.items()}
name='campus_restore_'+uuid.uuid4().hex
prefix='SET SESSION sql_log_bin=0; '
created=False
try:
    original=dump('campus');expected=rows(original)
    assert expected.get('event_help',(0,))[0]>=2 and expected.get('events',(0,))[0]>0
    sql(prefix+'CREATE DATABASE '+name+' CHARACTER SET utf8mb4;');created=True
    sql((prefix+'USE '+name+';\n').encode()+original)
    recovered=rows(dump(name))
    assert recovered==expected,'row fingerprint mismatch'
    result={'scope':'本机 MySQL 同实例隔离库（表结构、表数据）；未演练跨主机灾备或二进制日志恢复','tables':len(expected),'records':sum(x[0] for x in expected.values()),'eventHelpRows':expected['event_help'][0],'allTableRowFingerprintsMatch':True,'excluded':'账号授权、例程、触发器、事件调度及外部中间件'}
finally:
    if created:
        assert re.fullmatch('campus_restore_[a-f0-9]{32}',name)
        sql(prefix+'DROP DATABASE '+name+';')
result['isolatedSchemaRemoved']=True
a.report.write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8')
print(result['tables'],'tables,',result['records'],'rows verified')
