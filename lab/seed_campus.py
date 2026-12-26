"""Initialize private teaching identities and deterministic campus demonstration data in MySQL."""
import argparse,base64,concurrent.futures,hashlib,json,os,pathlib,random,re,secrets,subprocess,time,uuid
ROOT=pathlib.Path(__file__).resolve().parents[1]
def enc(b):return base64.urlsafe_b64encode(b).decode().rstrip("=")
def demo_accounts():
    source=ROOT/"src/main/resources/demo-accounts.tsv"
    return {fields[0]:(fields[1],fields[2]) for line in source.read_text("utf-8-sig").splitlines()
            if line and not line.startswith("#") for fields in [line.split("\t")]}

def credential(user):
    pw=secrets.token_urlsafe(20);salt=secrets.token_bytes(16)
    return user,pw,enc(salt)+"."+enc(hashlib.pbkdf2_hmac("sha256",pw.encode(),salt,600000))
def q(value):return "CONVERT(0x"+str(value).encode().hex()+" USING utf8mb4)" if str(value) else "''"
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--mysql",required=True);p.add_argument("--port",type=int,default=19361);p.add_argument("--user",default="root");p.add_argument("--host",default="127.0.0.1")
    p.add_argument("--profile",choices=["demo","campus","load"],default="demo");p.add_argument("--dataset",required=True)
    p.add_argument("--private",type=pathlib.Path,required=True);p.add_argument("--report",type=pathlib.Path,required=True)
    p.add_argument("--seed",type=int,default=1729);p.add_argument("--students",type=int);p.add_argument("--clubs",type=int);p.add_argument("--events",type=int);p.add_argument("--entries",type=int);p.add_argument("--anchor",type=int);p.add_argument("--workers",type=int,default=4);p.add_argument("--clean",action="store_true")
    p.add_argument("--seat-buffer",type=int,default=2,help="Surplus seats in lightly loaded activities")
    p.add_argument("--waitlist-depth",type=int,default=2,help="Waiting members in congested activities")
    p.add_argument("--crowded-every",type=int,default=2,help="One congested activity per N public activities")
    p.add_argument("--checkin-every",type=int,default=3,help="Check in one out of N eligible historical participants")
    a=p.parse_args()
    if min(a.seat_buffer,a.waitlist_depth)<0 or min(a.crowded_every,a.checkin_every)<1:p.error("invalid distribution parameter")
    assert re.fullmatch(r'[A-Za-z0-9_-]{1,30}',a.dataset)
    cmd=[a.mysql,"--no-defaults","--protocol=TCP","--host="+a.host,"--port="+str(a.port),"--user="+a.user,"--default-character-set=utf8mb4","--batch","--skip-column-names","campus"]
    def sql(s):
        proc=subprocess.run(cmd,input=s.encode(),capture_output=True)
        if proc.returncode:raise RuntimeError(proc.stderr.decode(errors="replace")[-1500:])
        return proc.stdout.decode("utf8").strip()
    ds=q(a.dataset);prefix=hashlib.sha256(a.dataset.encode()).hexdigest()[:9]
    sql("CREATE TABLE IF NOT EXISTS dataset_events(dataset VARCHAR(36),event_id INT UNIQUE,PRIMARY KEY(dataset,event_id));")
    ids=f"(SELECT event_id FROM dataset_events WHERE dataset={ds})"
    if a.clean:
        statements=[f"DELETE FROM move_previews WHERE event_id IN {ids}",f"DELETE FROM change_receipts WHERE batch IN (SELECT id FROM venue_changes WHERE event_id IN {ids})"]
        statements += [f"DELETE FROM {t} WHERE event_id IN {ids}" for t in ("attendance_challenge","attendance_receipt","attendance_correction","attendance_rule","campus_time_action","venue_changes","entry_history","tickets","notices","audit_log","outbox")]
        statements += [f"DELETE FROM events WHERE id IN {ids}",f"DELETE FROM dataset_events WHERE dataset={ds}"]
        statements += [f"DELETE FROM {t} WHERE uid IN (SELECT uid FROM identities WHERE dataset={ds})" for t in ("login_sessions","role_grants")]
        statements += [f"DELETE FROM club_gates WHERE club_id IN (SELECT uid FROM identities WHERE dataset={ds})"]
        statements += [f"DELETE FROM identities WHERE dataset={ds}"]
        sql("START TRANSACTION;SELECT id FROM calendar_lock WHERE id=1 FOR UPDATE;"+";".join(statements)+";COMMIT;");return
    N,C,E,T=(30,3,12,72) if a.profile=="demo" else (1200,24,80,6000)
    N,C,E,T=a.students or N,a.clubs or C,a.events or E,a.entries if a.entries is not None else T
    assert 1<=C<=E and N>0 and T<=N*(E-4) and E>=6
    rng=random.Random(a.seed);anchor=a.anchor or int(time.time())
    existing=int(sql(f"SELECT COUNT(*) FROM dataset_events WHERE dataset={ds}"))
    if existing:
        assert a.private.exists(),"Existing dataset: original private credential file required"
        report=dict(dataset=a.dataset,existing=True,events=existing,entries=int(sql(f"SELECT COUNT(*) FROM tickets WHERE event_id IN {ids}")))
        a.report.write_text(json.dumps(report,indent=2),"utf8");return
    vault=json.loads(a.private.read_text("utf8")) if a.private.exists() else {}
    demo=demo_accounts()
    base={uid:spec[0] for uid,spec in demo.items()}
    base.update(operations="system",reviewer="auditor")
    students=[f"s{prefix}{i:04d}" for i in range(N)];clubs=[f"c{prefix}{i:03d}" for i in range(C)];gates=[f"g{prefix}{i:03d}" for i in range(C)]
    roles={**base,**dict.fromkeys(students,"student"),**dict.fromkeys(clubs,"club"),**dict.fromkeys(gates,"gate")}
    old=set(sql("SELECT uid FROM identities").splitlines());new=[u for u in roles if u not in old]
    assert not any(u in old for u in students+clubs+gates),"Dataset ID collision"
    statements=[];venues=json.loads((ROOT/'src/main/webapp/assets/campus-landmarks.json').read_text('utf-8-sig'))['buildings']
    for club,gate in [("club","gate"),("club2","gate2"),*zip(clubs,gates)]:
        statements.append(f"INSERT INTO club_gates SELECT {q(club)},{q(gate)} WHERE NOT EXISTS(SELECT 1 FROM club_gates WHERE club_id={q(club)})")
    for v in venues:
        statements.append("INSERT INTO campus_venues(id,name,seats,equipment,availability,directions,version) SELECT "+",".join(map(q,[v['id'],v['name'],180,"投影","open","请以校方现场指引为准",1]))+" WHERE NOT EXISTS(SELECT 1 FROM campus_venues WHERE id="+q(v['id'])+" OR name="+q(v['name'])+")")
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as pool:
        for u,pw,h in pool.map(credential,new):
            vault[u]=pw
            row=[q(u),q(h),q(hashlib.sha256(secrets.token_bytes(32)).hexdigest()),q(roles[u]),q(demo.get(u,(None,u))[1]),"'active'",str(int(u!="s999")),ds if u not in base else "NULL"]
            statements.append("INSERT INTO identities(uid,pw,recovery,base_role,display_name,status,eligible,dataset) VALUES("+",".join(row)+")")
    last_live=int(sql("SELECT COALESCE(MAX(ends),0) FROM events e JOIN dataset_events d ON d.event_id=e.id WHERE e.phase='live'"))
    live_anchor=max(anchor,last_live+60);activity_ids=[];rows_total=0
    for i in range(E):
        phase=("draft","pending","rejected","cancelled")[i] if i<4 else ("ended" if i==4 else "live")
        v=venues[i%len(venues)];start=live_anchor+(i//len(venues))*3600+900 if i!=4 else anchor-7200
        count=(T//(E-4)+int(i-4<T%(E-4))) if i>=4 else 0
        crowded=(i+1)%a.crowded_every==0
        cap=max(1,count-a.waitlist_depth if crowded else count+a.seat_buffer)
        activity={'体育馆': '羽毛球体验课', '田径场': '校园接力跑', '图书馆总馆': '馆藏检索工作坊', '图书馆东馆': '校园阅读会', '讲堂群': '青年学术讲座', '南教楼': '能源科普讲座'}[v['name']]
        title=f"{v['name']} · {activity} {i+1:02}"
        fields=[q(title),q(v['name']),str(cap),q(phase),q(clubs[i%C]),q(gates[i%C]),str(start),str(start+2700),str(start),str(300 if i%2 else 0)]
        statements.append("INSERT INTO events(title,place,capacity,phase,owner,gate_user,starts,ends,deadline,offer_seconds) VALUES("+",".join(fields)+")")
        statements+=["SET @e=LAST_INSERT_ID()",f"INSERT INTO dataset_events VALUES({ds},@e)"]
        for j,u in enumerate(rng.sample(students,count)):
            state="waiting" if j>=cap else "in" if (phase=="ended" or start<=anchor) and j%a.checkin_every==0 else "booked"
            statements.append("INSERT INTO tickets(event_id,student,state,token,checked_at) VALUES(@e,"+",".join(map(q,[u,state,str(uuid.uuid4()),start if state=="in" else 0]))+")")
            if state=="in":
                statements.append("INSERT INTO entry_history VALUES(LAST_INSERT_ID(),@e,"+",".join(map(q,[v['name'],v['id'],start]))+")")
            rows_total+=1
    # Save credentials before committing; a failure leaves an identifiable, retryable staging file.
    a.private.parent.mkdir(parents=True,exist_ok=True);staged=a.private.with_suffix(".pending");staged.write_text(json.dumps(vault,indent=2),"utf8")
    sql("START TRANSACTION;SELECT id FROM calendar_lock WHERE id=1 FOR UPDATE;"+";\n".join(statements)+";COMMIT;");staged.replace(a.private)
    counts=sql(f"SELECT COUNT(*),COUNT(DISTINCT event_id,student) FROM tickets WHERE event_id IN {ids}").split()
    assert list(map(int,counts))==[T,T]
    report=dict(dataset=a.dataset,profile=a.profile,seed=a.seed,distribution=dict(seat_buffer=a.seat_buffer,waitlist_depth=a.waitlist_depth,crowded_every=a.crowded_every,checkin_every=a.checkin_every),anchor=anchor,students=N,clubs=C,events=E,participations=T,venues=len(venues),unique_registrations=int(counts[1]),event_index=sql(f"SELECT id,title,phase FROM events WHERE id IN {ids} ORDER BY id").splitlines())
    a.report.write_text(json.dumps(report,ensure_ascii=False,indent=2),"utf8")
if __name__=="__main__":main()
