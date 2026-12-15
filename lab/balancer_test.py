"""Use isolated loopback Nginx gateways and the two running Tomcats."""
import argparse,base64,collections,http.client,json,os,socket,subprocess,tempfile,time
from pathlib import Path
from balancer import POLICIES,render,portable
ap=argparse.ArgumentParser();ap.add_argument('--nginx',type=Path,required=True);ap.add_argument('--report',type=Path,required=True)
ap.add_argument("--nodes",nargs=2,type=int,default=[18081,18082])
a=ap.parse_args(); results={}
def sample(port):
    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=8)
    try:
        conn.request('GET','/api/board')
        response=conn.getresponse(); assert response.status==200 and 'events' in json.loads(response.read())
        return response.getheader('X-App-Instance')
    finally:conn.close()
def hold(port):
    conn=socket.create_connection(('127.0.0.1',port),timeout=8)
    key=base64.b64encode(os.urandom(16)).decode()
    conn.sendall(f'GET /live HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: Upgrade\r\nUpgrade: websocket\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: {key}\r\n\r\n'.encode())
    data=b''
    while b'\r\n\r\n' not in data:
        chunk=conn.recv(4096)
        if not chunk:raise RuntimeError('no handshake')
        data+=chunk
    assert b' 101 ' in data.split(b'\r\n',1)[0]
    instance=[s.split(': ',1)[1] for s in data.partition(b'\r\n\r\n')[0].decode().split('\r\n') if s.lower().startswith('x-app-instance:')][0]
    return conn,instance
template=(Path(__file__).resolve().parents[1]/'nginx.conf').read_text('utf8')
for policy in POLICIES:
    with tempfile.TemporaryDirectory(prefix='campus-nginx-') as tmp:
        root=Path(tmp);(root/'logs').mkdir();(root/'temp').mkdir();cfg=root/'nginx.conf'
        with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
        conf=portable(render(template,policy)).replace('web1:8080',f'127.0.0.1:{a.nodes[0]}').replace('web2:8080',f'127.0.0.1:{a.nodes[1]}').replace('listen 80;',f'listen 127.0.0.1:{port};').replace('http {','http { access_log off;')
        cfg.write_text(conf,'utf8');cmd=[str(a.nginx.resolve()),'-p',root.as_posix()+'/', '-c','nginx.conf']
        proc=subprocess.Popen(cmd,cwd=root,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)); ws=None
        try:
            for _ in range(100):
                try:sample(port);break
                except OSError:time.sleep(.1)
            before=collections.Counter(sample(port) for _ in range(12))
            ws,pinned=hold(port)
            after=collections.Counter(sample(port) for _ in range(12))
            if policy=='round-robin':assert sorted(after.values())==[6,6]
            elif policy=='ip-hash':assert len(after)==1 and after[pinned]==12
            else:assert sorted(before.values())==[6,6] and after[pinned]==0 and sum(after.values())==12
            results[policy]=dict(baseline=before,heldWebSocket=pinned,duringHeldConnection=after)
        finally:
            if ws:ws.close()
            subprocess.run(cmd+['-s','quit'],cwd=root,capture_output=True,timeout=10)
            proc.wait(timeout=25)
a.report.write_text(json.dumps(results,indent=2),'utf8');print('3 policies verified')
