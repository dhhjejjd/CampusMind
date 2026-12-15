import json,time,sys,urllib.request
port,name=sys.argv[1:3]
tasks=[('你是谁？能直接帮我签到吗？',['签到']),('活动有60个名额，已确认37人，另有5人占用预留名额。当前还能分配几个名额？只输出数字。',['18']),('用一句话解释什么是光合作用。',['氧']),('**刚才提到的过程会释放什么气体？',['氧']),('请按开始时间从早到晚排序：阅读会15:20，接力跑09:30，讲座13:00。仅输出活动名称，用顿号分隔。',['接力跑、讲座、阅读会'])]
results=[]
for q,keys in tasks:
 if not q.startswith('**'):ms=[dict(role='system',content='你是知行校园的小知，使用简体中文。可以查询活动和行程，不能代签到。请简洁准确作答。')]
 ms.append(dict(role='user',content=q.strip('*')))
 t=time.monotonic()
 r=urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:'+port+'/v1/chat/completions',data=json.dumps(dict(model=name,messages=ms,temperature=0,max_tokens=128)).encode(),headers={'Content-Type':'application/json'}),timeout=75)
 ans=json.load(r)['choices'][0]['message']['content']
 ms.append(dict(role='assistant',content=ans))
 results.append(dict(q=q,answer=ans,seconds=round(time.monotonic()-t,2),contains=all(k in ans for k in keys)))
 print(results[-1],flush=True)
open('../bench'+port+'.json','w',encoding='utf8').write(json.dumps(results,ensure_ascii=False,indent=2))
