"""Local Android pairing checks. Never takes a user credential or sends it to the origin."""
import argparse,os,subprocess,tempfile
from pathlib import Path

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--poster',nargs=2,metavar=('HTTPS_ORIGIN','OUTPUT_PNG'))
    ap.add_argument('--preview',action='store_true',help='Also probe public localhost demo')
    args=ap.parse_args()
    client=Path(__file__).resolve().parents[1]/'android'
    tools=Path(os.getenv('CAMPUS_ANDROID_TOOLS','.runtime/android-tools')).resolve()
    with tempfile.TemporaryDirectory() as d:
        cp=os.pathsep.join((d,str(tools/'json.jar'),str(tools/'zxing.jar')))
        subprocess.run(['javac','--release','17','-proc:none','-encoding','UTF-8','-cp',cp,'-d',d,
                        'src/SitePair.java','src/ReviewLogin.java','src/Api.java','src/QrCodec.java','tools/SitePoster.java','tests/SitePairTest.java'],cwd=client,check=True)
        subprocess.run(['java','-cp',cp,'app.campusmind.mobile.SitePairTest']+(['preview'] if args.preview else []),check=True)
        if args.poster:
            path=Path(args.poster[1])
            if path.suffix.lower()!='.png' or path.exists():
                raise ValueError('Provide a fresh PNG path')
            subprocess.run(['java','-cp',cp,'app.campusmind.mobile.SitePoster',*args.poster],check=True)
if __name__=='__main__':
    main()
