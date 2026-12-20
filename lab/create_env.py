"""Private deployment settings for Compose. Never overwrite an existing secrets file."""
import base64,os,pathlib,secrets,sys
p=pathlib.Path(sys.argv[1])
with p.open('x',encoding='ascii') as f:
    for k in ('MYSQL_ROOT_PASSWORD','CAMPUS_DB_PASSWORD','CAMPUS_REPL_PASSWORD','CAMPUS_MQ_PASSWORD','CAMPUS_GRAPH_PASSWORD'):
        size=16 if k=='CAMPUS_REPL_PASSWORD' else 24
        f.write(k+'='+secrets.token_hex(size)+'\n')

    for k in ('QDRANT_KEY','GRAFANA_PASSWORD','CAMPUS_JWT_KEY'):
        f.write(k+'='+secrets.token_hex(32)+'\n')
    f.write('FACE_AES_KEY='+base64.b64encode(secrets.token_bytes(32)).decode()+'\n')
    # CI-only diagnostics are opt-in by the hosted runner marker. Production
    # and local generated settings never expose exception details to clients.
    if os.getenv('GITHUB_ACTIONS','').lower() == 'true':
        f.write('CAMPUS_DEBUG_ERRORS=1\n')
