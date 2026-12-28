"""Local pairing tests and opt-in HTTPS review preflight."""
import argparse,os,subprocess,tempfile
from pathlib import Path

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--poster',nargs=2,metavar=('HTTPS_ORIGIN','OUTPUT_PNG'))
    ap.add_argument('--preview',action='store_true',help='Also probe public localhost demo')
    ap.add_argument('--review-origin', metavar='HTTPS_ORIGIN', help='Check a team-controlled review endpoint')
    ap.add_argument('--student', action='store_true', help='Also check CM_USER and CM_PASSWORD against the review service')
    args=ap.parse_args()
    if args.student and not args.review_origin:
        ap.error('--student requires --review-origin')
    if args.student and not all(os.environ.get(k) for k in ('CM_USER','CM_PASSWORD')):
        ap.error('Missing CM_USER or CM_PASSWORD')
    client=Path(__file__).resolve().parents[1]/'android'
    tools=Path(os.getenv('CAMPUS_ANDROID_TOOLS','.runtime/android-tools')).resolve()
    with tempfile.TemporaryDirectory() as d:
        cp=os.pathsep.join((d,str(tools/'json.jar'),str(tools/'zxing.jar')))
        subprocess.run(['javac','--release','17','-proc:none','-encoding','UTF-8','-cp',cp,'-d',d,
                        'src/SitePair.java','src/ReviewLogin.java','src/Api.java','src/QrCodec.java','tools/SitePoster.java','tests/SitePairTest.java'],cwd=client,check=True)
        subprocess.run(['java','-cp',cp,'app.campusmind.mobile.SitePairTest']+(['preview'] if args.preview else []),check=True)
        if args.review_origin:
            subprocess.run(['javac','--release','17','-proc:none','-encoding','UTF-8','-cp',cp,'-d',d,
                            'src/TicketAction.java','src/ResumeTasks.java','tools/Probe.java'],cwd=client,check=True)
            probe=['java','-cp',cp,'app.campusmind.mobile.Probe',args.review_origin]
            if args.student:
                probe.append('--student')
            subprocess.run(probe,cwd=d,check=True,timeout=90)
        if args.poster:
            path=Path(args.poster[1])
            if path.suffix.lower()!='.png' or path.exists():
                raise ValueError('Provide a fresh PNG path')
            subprocess.run(['java','-cp',cp,'app.campusmind.mobile.SitePoster',*args.poster],check=True)
if __name__=='__main__':
    main()
