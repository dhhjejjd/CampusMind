"""Initialize missing teaching accounts with independently generated credentials in a portable H2 database."""
import json,pathlib,subprocess,tempfile
from lab.seed_campus import credential,ROOT,demo_accounts
def initialize(java,h2,jdbc,data):
    dest=data/"private-accounts.json"
    if dest.exists():return
    demo=demo_accounts()
    base={uid:spec[0] for uid,spec in demo.items()}
    base.update(operations="system",reviewer="auditor")
    statements=[];vault={}
    for u,role in base.items():
        _,pw,h=credential(u);vault[u]=pw
        label=demo.get(u,(None,u))[1].replace("'", "''")
        statements.append(f"INSERT INTO identities(uid,pw,recovery,base_role,display_name,status,eligible) SELECT '{u}','{h}','_','{role}','{label}','active',{int(u!='s999')} WHERE NOT EXISTS(SELECT 1 FROM identities WHERE uid='{u}');")
    for club,gate in [('club','gate'),('club2','gate2')]:
        statements.append(f"INSERT INTO club_gates SELECT '{club}','{gate}' WHERE NOT EXISTS(SELECT 1 FROM club_gates WHERE club_id='{club}');")
    for v in json.loads((ROOT/"src/main/webapp/assets/tangdao.json").read_text("utf-8-sig"))["buildings"]:
        statements.append(f"INSERT INTO campus_venues SELECT '{v['id']}','{v['name']}',180,'投影','open','以现场指引为准',1 WHERE NOT EXISTS(SELECT 1 FROM campus_venues WHERE id='{v['id']}' OR name='{v['name']}');")
    with tempfile.TemporaryDirectory(dir=data) as tmp:
        f=pathlib.Path(tmp)/"accounts.sql";f.write_text("\n".join(statements),"utf8")
        subprocess.run([java,"-cp",str(h2),"org.h2.tools.RunScript","-url",jdbc,"-user","sa","-script",str(f)],check=True)
    dest.write_text(json.dumps(vault,indent=2),"utf8")
