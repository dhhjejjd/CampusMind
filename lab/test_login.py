import base64,json,os,pathlib,urllib.parse,urllib.request
tokens={}
def token(user):
    if user not in tokens:
        creds=json.loads(pathlib.Path(os.environ["CAMPUS_TEST_CREDENTIALS"]).read_text("utf8"))
        req=urllib.request.Request(os.environ.get("CAMPUS_URL","http://127.0.0.1:18080").rstrip("/")+"/api/auth/login",data=urllib.parse.urlencode(dict(user=user,password=creds[user])).encode())
        with urllib.request.urlopen(req,timeout=8) as r:tokens[user]=json.load(r)["token"]
    return tokens[user]
