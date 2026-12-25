from concurrent.futures import ThreadPoolExecutor
import urllib.request as u,zipfile,hashlib,pathlib
import os, tempfile, time, shutil, urllib.error
root=pathlib.Path(os.environ.get('CAMPUS_ANDROID_TOOLS',str(pathlib.Path.home()/'.campusmind-android-tools')))


pins={'zxing':'8d8064c1636fdaef7189dd9055c7d59950a8940a12f2293956446ec3c109fd82','android': '6be2218c6a53fe3c57bc22ebdc723edcb7270a8a6f187545708aa5c0ed813977', 'r8': '58366f77067207c39a17d469de7b05701d2877212a9c55201bcb0af43e59e903', 'apksig': 'c070ed1394629d74641aa0906f60b2ffa1ee77e6366a1f93437f59717b1aeb89', 'aapt': '9406af8e4742da01e4ce65773e23bda40ed5f599917b38cacc261c9ba0952331', 'json': '3cf6cd6892e32e2b4c1c39e0f52f5248a2f5b37646fdfbb79a66b46b618414ed'}
def fetch(p,url,expected):
    central='https://repo.maven.apache.org/maven2/'
    sources=[url]
    if url.startswith(central):
        sources.append('https://maven-central.storage-download.googleapis.com/maven2/'+url[len(central):])
    for attempt in range(4):
        try:
            with tempfile.TemporaryDirectory(dir=p.parent) as folder:
                tmp=pathlib.Path(folder)/p.name
                with u.urlopen(sources[attempt%len(sources)],timeout=90) as src,tmp.open('wb') as dest:
                    shutil.copyfileobj(src,dest)
                if hashlib.sha256(tmp.read_bytes()).hexdigest()!=expected:
                    raise ValueError(p.name+' checksum mismatch')
                tmp.replace(p)
            return
        except (urllib.error.URLError,TimeoutError,ConnectionError) as err:
            code=getattr(err,'code',None)
            if attempt==3 or (code and code not in (408,429,500,502,503,504)):
                raise
            print('retry',p.name,code or 'network',flush=True)
            time.sleep(2**attempt)


def download(entry):
 name,url=entry
 p=pathlib.Path(name+'.jar')
 if not p.exists():fetch(p,url,pins[name])
 digest=hashlib.sha256(p.read_bytes()).hexdigest();print(name,digest,flush=True)
 if digest!=pins[name]:raise ValueError(name+' checksum mismatch')
 if name=='aapt':zipfile.ZipFile(p).extract('aapt2.exe')
 if name=='android':print([s for s in zipfile.ZipFile(p).namelist() if s in ['AndroidManifest.xml','resources.arsc','android/app/Activity.class']])
links={'zxing':'https://repo.maven.apache.org/maven2/com/google/zxing/core/3.5.3/core-3.5.3.jar','android':'https://repo.maven.apache.org/maven2/org/robolectric/android-all/14-robolectric-10818077/android-all-14-robolectric-10818077.jar','aapt':'https://dl.google.com/dl/android/maven2/com/android/tools/build/aapt2/8.7.3-12006047/aapt2-8.7.3-12006047-windows.jar','r8':'https://dl.google.com/dl/android/maven2/com/android/tools/r8/8.7.18/r8-8.7.18.jar','apksig':'https://dl.google.com/dl/android/maven2/com/android/tools/build/apksig/8.7.3/apksig-8.7.3.jar','json':'https://repo.maven.apache.org/maven2/org/json/json/20240303/json-20240303.jar'}
if os.name!="nt":links.pop("aapt")
if __name__=='__main__':
    root.mkdir(exist_ok=True,parents=True)
    os.chdir(root)
    with ThreadPoolExecutor(3) as t:
        list(t.map(download,links.items()))
