from pathlib import Path
import requests,hashlib,concurrent.futures,os,time
h='85e4a5b7b8ef0e48af0e8658f5aaab9c2324c76c1641493f4d1e25fce54b18b9'
base=Path(os.environ.get('CAMPUS_MODEL_DIR','.runtime/models'))
base.mkdir(parents=True,exist_ok=True)
dest=base/'qwen3-4b-instruct-2507-q4_K_M.gguf'
if dest.exists():assert hashlib.file_digest(dest.open('rb'),'sha256').hexdigest()==h;quit()
url='https://registry.ollama.ai/v2/library/qwen3/blobs/sha256:'+h
size=2497280480
step=8*1024**2
tmp=base/'qwen3-parts'
tmp.mkdir(exist_ok=True)
def part(i):
 a=i*step;b=min(size,a+step)-1
 p=tmp/str(i)
 if p.exists() and p.stat().st_size==b-a+1:return
 for n in range(12):
  try:
   with requests.get(url,headers={'Range':f'bytes={a}-{b}'},timeout=(25,85),stream=True) as r:
    if r.status_code!=206 or r.headers.get('Content-Range')!=f'bytes {a}-{b}/{size}':
     print(i,r.status_code,r.headers.get('Content-Range'),flush=True);raise ValueError()
    data=r.content
    if len(data)==b-a+1:p.write_bytes(data);return
  except Exception as e:print(i,type(e).__name__,flush=True);time.sleep(1+n)
 raise RuntimeError(i)
count=(size+step-1)//step
with concurrent.futures.ThreadPoolExecutor(20) as pool:list(pool.map(part,range(count)))
with dest.with_suffix('.part').open('wb') as f:
 for i in range(count):f.write((tmp/str(i)).read_bytes())
assert hashlib.file_digest(dest.with_suffix('.part').open('rb'),'sha256').hexdigest()==h
dest.with_suffix('.part').rename(dest)
for i in range(count):(tmp/str(i)).unlink()
tmp.rmdir()
print('verified',h)

