"""No persistent campus data. Optional real-service run uses a new temporary H2 directory."""
import argparse,json,os,secrets,subprocess,tempfile
from pathlib import Path
from unittest.mock import patch
import plan_save175 as fixture

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--isolated',action='store_true')
    parser.add_argument('--browser',action='store_true',help='Verify the Android receipt in the student web UI')
    parser.add_argument('--https', action='store_true', help='Use a private TLS fixture for the Android review client')
    args=parser.parse_args()
    if args.https and not args.isolated:
        parser.error('--https requires --isolated')
    if args.browser and not args.isolated:
        parser.error('--browser requires --isolated')
    client=Path(__file__).resolve().parents[1]/'android'
    jar=Path(os.environ.get('CAMPUS_ANDROID_TOOLS','.runtime/android-tools')).resolve()/'json.jar'
    with tempfile.TemporaryDirectory() as d:
        cp=os.pathsep.join((d,str(jar)))
        subprocess.run(['javac','--release','17','-encoding','UTF-8','-proc:none','-cp',cp,'-d',d,
                        'src/Api.java','src/SitePair.java','src/ReviewLogin.java','src/TicketAction.java','src/ResumeTasks.java','tools/Probe.java','tests/PortableOriginTest.java','tests/Resume245Test.java'],cwd=client,check=True)
        cmd=['java','-cp',cp,'app.campusmind.mobile.Resume245Test']
        def verify(port,vault):
            fixture.require(port not in fixture.BLOCKED and vault.parent.name.startswith('cm175-'),'fixture only')
            keys=json.loads(vault.read_text('utf-8-sig'))
            def login(uid):
                return fixture.call(port,'/api/auth/login',form=dict(user=uid,password=keys[uid]))[1]['token']
            club,admin=login('club2'),login('admin')
            def batches():
                state=fixture.call(port,'/api/state',admin)[1]
                fixture.require(state['mode']=='本机集成','local only')
                return [row for row in state['changes'] if row['event_id']==3]
            fixture.require(not batches(),'new fixture required')
            rows=fixture.call(port,'/api/venueImpact?id=3&revision=1',club)[1]['scenarios']
            place=next(row['place'] for row in rows if row['canPreview'] and not row['blockers'])
            fixture.call(port,'/api/venueRequest?id=3',club,dict(place=place))
            batch=batches()[0]['id']
            fixture.call(port,'/api/venueApprove?id=3',admin,dict(batch=batch))
            test=[*cmd,str(port),str(vault)]
            if args.https:
                hosts=Path(d)/'hosts'
                hosts.write_text('127.0.0.1 review.campus.test\n',encoding='ascii')
                test.insert(1,'-Djdk.net.hosts.file='+str(hosts))
                test.append('--https')
                subprocess.run(test,cwd=d,env=dict(os.environ,FIXTURE_PASS=secrets.token_hex(16)),
                               check=True,timeout=100)
            else:
                subprocess.run(test,check=True,timeout=100)
            row=batches()[0]
            fixture.require(row['recipients']==2 and row['acknowledged']==2,'organizer count')
            print('PASS two distinct receipts counted on organizer endpoint')
            if args.browser:
                student=fixture.call(port,'/api/state',login('s002'))[1]
                receipt=next(r for r in student['moveReceipts'] if r['event_id']==3 and r['batch']==batch)
                fixture.require(receipt['choice']=='ack' and receipt['place']==place,'receipt mismatch')
                subprocess.run(['node','lab/mobile245.cjs'],cwd=fixture.ROOT,check=True,timeout=80,
                    input=json.dumps({'port':port,'vault':str(vault),'title':receipt['title'],'place':place}).encode())
        if args.isolated:
            with patch.object(fixture,'checks',verify):
                fixture.isolated()
        else:
            subprocess.run(cmd,check=True)
if __name__=='__main__':
    main()
