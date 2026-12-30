"""Synthetic move acknowledgements across two Tomcats, Android transports and a browser."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from threading import Barrier
from unittest.mock import patch
from urllib.parse import urlencode

import peer193 as peer
from plan_save175 import ROOT, call, require
from review_samples import review_venue


def native(data,env):
    jar=Path(os.getenv("CAMPUS_ANDROID_TOOLS",".runtime/android-tools")).resolve()/"json.jar"
    require(sha256(jar.read_bytes()).hexdigest()=="3cf6cd6892e32e2b4c1c39e0f52f5248a2f5b37646fdfbb79a66b46b618414ed","verified JSON library")
    subprocess.run(["javac","--release","17","-proc:none","-encoding","UTF-8","-cp",str(jar),"-d",str(data),
                    "src/Api.java","src/ReviewLogin.java","src/SitePair.java","src/ResumeTasks.java",
                    "src/TicketAction.java","tests/Move260Test.java"],
                   cwd=ROOT/"android",env=env,timeout=60,check=True)
    return os.pathsep.join((str(data),str(jar)))


@contextmanager
def phones(cp,env,first,second,vault,user,expected):
    cmd=["java","-cp",cp,"app.campusmind.mobile.Move260Test",str(first),str(second),str(vault),user]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,env=env) as proc:
        try:
            require(proc.stdout.readline().strip()=="READY","two Android transport sessions ready")
            yield
            out,_=proc.communicate(expected+"\n",timeout=60)
            require(proc.returncode==0 and "PASS" in out,"Android transport handoff")
            print(out.strip(),flush=True)
        finally:
            if proc.poll() is None:
                proc.kill()


def verify(data,first,second,env,_cp,_browser):
    cp=native(data,env)
    vault=data/"private-accounts.json"
    require(data.name.startswith("cm175-"),"isolated data")
    accounts=json.loads(vault.read_text("utf-8-sig"))
    def login(user,port=first):
        return call(port,"/api/auth/login",form=dict(user=user,password=accounts[user]))[1]["token"]
    tokens={user:login(user) for user in ("admin","club2","club","s001","s002","s003")}
    def api(user,path,form=None,port=first,expected=(200,)):
        return call(port,"/api/"+path,tokens[user],form,expected)[1]
    def state(user,port=first):
        return api(user,"state",port=port)
    for port in (first,second):
        require(state("admin",port)["mode"]=="本机集成","local only")
    def changes(user="club2"):
        return [b for b in state(user,second)["changes"] if b["event_id"]==3]
    def move(revision):
        if revision == 1:
            place=review_venue(lambda path: call(first,path,tokens["club2"])[1],3,revision)
        else:
            offers=api("club2",f"venueImpact?id=3&revision={revision}")["scenarios"]
            place=next(x["place"] for x in offers if x["canPreview"] and not x["blockers"])
        api("club2","venueRequest?id=3",dict(place=place))
        batch=next(x["id"] for x in changes() if x["status"]=="pending")
        api("admin","venueApprove?id=3",dict(batch=batch),second)
        return batch
    def tally(batch,expected):
        for user in ("club2","admin"):
            row=next(x for x in changes(user) if x["id"]==batch)
            got=tuple(row[k+"_count"] for k in ("pending","remindable","accepted","declined","help"))
            require(got==expected,"incorrect organizer totals "+str(got))
        require(not changes("club"),"other owner")
    def task(user):
        return next(row for row in state(user)["moveTasks"] if row["event_id"]==3)
    def reply(m,choice):
        return dict(notice=m["notice"],ticket_id=m["ticket_id"],revision=m["revision"],batch=m["batch"],choice=choice)
    def snapshot():
        return [(r["ticket_id"],r["state"]) for u in ("s001","s002")
                for r in state(u)["mine"] if r["event_id"]==3]
    def race(user,m,choices):
        barrier=Barrier(2,timeout=10)
        sessions=(tokens[user],login(user,second))
        def send(i):
            barrier.wait()
            return call((first,second)[i],"/api/ack?id=3",sessions[i],reply(m,choices[i]),(200,400))
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(send,[0,1]))
        successes=[r[1] for r in results if r[0]==200]
        require(len(successes)==(2 if choices[0]==choices[1] else 1),"one decision")
        require(all(r==successes[0] for r in successes),"identical replay")
        return successes[0]["choice"]

    require(not changes(),"fresh database")
    baseline=snapshot()
    first_move=move(1)
    tally(first_move,(2,2,0,0,0))
    a,b=task("s001"),task("s002")
    require(a["notice"]!=b["notice"] and a["batch"]==b["batch"]==first_move,"personal bindings")
    require(not state("s003")["moveTasks"] and "moveTasks" not in state("admin"),"owner only")
    for override in (dict(ticket_id=b["ticket_id"]),dict(batch="stale"),dict(revision=1),
                     dict(choice="other"),dict(notice=b["notice"])):
        api("s001","ack?id=3",dict(reply(a,"ack"),**override),second,(400,))
    api("s001","ack?id=3",dict(notice=a["notice"],choice="decline"),second,(400,))
    api("s001","ack?id=3",[("notice",a["notice"]),("notice",b["notice"])],second,(400,))
    api("s003","ack?id=3",reply(a,"ack"),second,(400,))
    api("club","ack?id=3",reply(a,"ack"),second,(403,))
    api("club2","venueRemind?id=3",dict(batch=first_move))
    tally(first_move,(2,0,0,0,0))
    with phones(cp,env,first,second,vault,"s001","decline"):
        browser_env=dict(env,CAMPUS_FIXTURE_PORT=str(second),CAMPUS_UI_ACCOUNTS=str(vault),
                         CM_MOVE_PLACE=a["place"])
        if os.environ.get("CAMPUS_BROWSER"):
            browser_env["CAMPUS_BROWSER"]=os.environ["CAMPUS_BROWSER"]
        subprocess.run(["node","lab/move260.cjs"],cwd=ROOT,check=True,timeout=110,env=browser_env)
    tally(first_move,(1,0,0,1,0))
    saved=state("s001",second)["moveReceipts"][0]
    require(saved["choice"]=="decline" and saved["reminder"] is not None,"decline saved")
    ids={saved["notice"],saved["reminder"]}
    require(sum(r["ack"] for r in state("s001")["notices"] if r["id"] in ids)==2,"paired ack")
    api("s001","ack?id=3",dict(notice=saved["reminder"]),second,(400,))
    with phones(cp,env,first,second,vault,"s002","help"):
        pass
    tally(first_move,(0,0,0,1,1))
    roster=api("club2","venueRoster?"+urlencode(dict(id=3,batch=first_move)))
    require(len(roster)==2 and all("choice" not in r and r["ack"]==1 for r in roster),"private decisions")
    require(snapshot()==baseline,"feedback altered tickets")
    print("PASS declined alternative and requested help. Tickets unchanged. Both notices marked.",flush=True)
    second_move=move(2)
    for u,old in (("s001",a),("s002",b)):
        require(not state(u)["moveReceipts"],"old receipt removed")
        api(u,"ack?id=3",reply(old,"ack"),second,(400,))
    tally(first_move,(0,0,0,0,0))
    with phones(cp,env,first,second,vault,"s001","changed"):
        third_move=move(3)
    tally(second_move,(0,0,0,0,0))
    a,b=task("s001"),task("s002")
    require(race("s001",a,["ack","ack"])=="ack","duplicate")
    winner=race("s002",b,["decline","help"])
    tally(third_move,(0,0,1,int(winner=="decline"),int(winner=="help")))
    require(snapshot()==baseline,"duplicate or conflict changed tickets")
    print("PASS supersession, concurrent duplicate and conflict on separate Tomcats",flush=True)
    fourth_move=move(4)
    a,b=task("s001"),task("s002")
    api("s001","cancel?id=3",{})
    api("s001","ack?id=3",reply(a,"ack"),second,(400,))
    api("s001","join?id=3",{})
    api("s001","ack?id=3",dict(notice=a["notice"]),second,(400,))
    require(not state("s001")["moveTasks"] and snapshot()[0][0]!=baseline[0][0],"rebooking")
    tally(fourth_move,(1,1,0,0,0))
    api("s002","auth/logout",{})
    api("s002","ack?id=3",reply(b,"ack"),second,(401,403))
    tokens["s002"]=login("s002")
    api("club2","withdraw?id=3",{})
    api("s002","ack?id=3",reply(b,"ack"),second,(400,))
    tally(fourth_move,(0,0,0,0,0))
    print("PASS ticket cancellation, rebooking, session revocation and withdrawal",flush=True)


if __name__=="__main__":
    with patch.object(peer,"verify",verify):
        peer.run(False,True)
