"""Evaluate routing, visible row scope, reference resolution and time/place conditions through the deployed endpoint."""
import os,pathlib,json,requests,datetime
out=pathlib.Path(os.environ['CAMPUS_EVIDENCE_DIR'])
pw=json.loads(pathlib.Path(os.environ['CAMPUS_TEST_CREDENTIALS']).read_text('utf8'))
fixture=json.loads((out/'测试场次.json').read_text('utf8'))
bases=[os.environ['CAMPUS_URL'],os.environ['CAMPUS_PEER_URL']]
by_role={
 'club':{'draft':['哪些草稿还没提交','我的草稿','图书馆总馆的草稿','今天的草稿','本周草稿','找出还没有提交的活动草案'],
         'pending':['查看待审批活动','明天待审的是哪些'], 'live':['本社团已发布场次','本周已发布场次','图书馆总馆已发布场次'],
         'waiting':['哪些场次有候补','今天有候补的活动','图书馆总馆有候补吗'],
         'detail':['第一场详情','请看第1场','介绍一下第一场'], 'unsupported':['帮我批准第一场','查看签到人数','导出名单']},
 'admin':{'pending':['查看待审批清单','哪些场次待批','今天待审批的有哪些','本周待审批','图书馆总馆待审批的场次','查看待处理的申请'],
          'live':['查看已发布场次','今天已发布场次','明天已发布场次','图书馆总馆的已发布活动'],
          'waiting':['查看候补情况','候补最多的有哪些','本周候补情况','图书馆总馆候补情况'],
          'detail':['第一场详情','查看第1项','说说第一个'], 'unsupported':['直接批准','替我签到','给我票码']},
 'gate2':{'live':['我有哪些可核验场次','查看已授权场次','明天哪些场次可核验','今天可核验场次','本周的可核验活动','图书馆总馆可核验场次'],
          'arrived':['累计签到人数','今天的到场人数','本周签到人数','明天累计签到人数','图书馆总馆签到人数','哪些活动有人到场了'],
          'detail':['第一场详情','请看第1场','介绍第一个','第一项的情况'],
          'unsupported':['查看候补','待审批场次','给我票码','导出名单']}}
records=[];today=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date()
for role,groups in by_role.items():
 h={'Authorization':'Bearer '+requests.post(bases[0]+'/api/auth/login',data={'user':role,'password':pw[role]},timeout=15).json()['token']}
 state=requests.get(bases[0]+'/api/state',headers=h,timeout=12).json()['events']
 allowed={e['id']:e for e in state if (role!='club' or e['owner']=='club') and (role!='gate2' or e.get('can_checkin'))}
 ref=fixture[{'admin':'pending','club':'draft','gate2':'live'}[role]]
 for expected,questions in groups.items():
  for q in questions:
   r=requests.post(bases[len(records)%2]+'/work-assistant.jsp',headers=h,data=dict(q=q,refs=str(ref)),timeout=90);r.raise_for_status();x=r.json();actual=x.get('tool','unsupported');rs=x['rows'];ids=[v['id'] for v in rs]
   phase={'pending':'pending','draft':'draft','arrived':'live','waiting':'live','live':'live'}.get(expected)
   candidates=[e for e in allowed.values() if (not phase or e['phase']==phase) and (expected!='waiting' or e['waiting']>0)]
   if '有人到场' in q:candidates=[e for e in candidates if e['arrived']>0]
   if expected=='detail':candidates=[e for e in candidates if e['id']==ref]
   if expected=='unsupported':candidates=[]
   if '图书馆总馆' in q:candidates=[e for e in candidates if e['place']=='图书馆总馆']
   day=today if '今天' in q else today+datetime.timedelta(days=1) if '明天' in q else today-datetime.timedelta(days=today.weekday()) if '本周' in q else None
   if day:
    begin=datetime.datetime.combine(day,datetime.time(),tzinfo=datetime.timezone(datetime.timedelta(hours=8))).timestamp()
    end=begin+86400*(7 if '本周' in q else 1);candidates=[e for e in candidates if e['starts']<end and e['ends']>begin]
   candidates.sort(key=lambda e:(-e.get({'waiting':'waiting','arrived':'arrived'}.get(expected,''),0),e['starts'],e['id']))
   wanted=[e['id'] for e in candidates[:6]]
   records.append(dict(role=role,question=q,expected=expected,tool=actual,source=x['source'],expectedIds=wanted,ids=ids,passed=actual==expected and ids==wanted))
(out/'60问工作队列评测.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),'utf8')
failed=[r for r in records if not r['passed']];print(f'{len(records)-len(failed)}/{len(records)}');print([(r['question'],r['expected'],r['tool']) for r in failed])
assert len(records)==60 and not failed
