from wish_http import *
for u in ['club','admin','s002']:tokens[u]=api('api/auth/login',fields=dict(user=u,password=pw[u]))['token']
event=int(os.environ['CAMPUS_ROOM_EVENT']);path='canvas.jsp?event='+str(event)
def obj(name):return dict(id=str(uuid.uuid4()),action='save',revision=0,title=name,category='任务',stage='待办',lead='筹备组',due_day='',dependency='')
a=obj('确认展品清单');b=obj('核对展签');b['dependency']=a['id']
api(path,'s002',expect=403);api(path,'admin',a,403);api(path,'club',a);api(path,'club',b)
api(path,'club',{**b,'stage':'完成','revision':1},400);api(path,'club',{**a,'revision':1,'dependency':b['id']},400)
ck('阻止循环依赖，未完成前置时拒绝完成后项',True)
api(path,'club',{**a,'revision':1,'stage':'完成'});api(path,'club',{**a,'revision':1,'title':'覆盖'},409)
api(path,'club',{**b,'revision':1,'stage':'完成'});api(path,'club',dict(action='comment',id=b['id'],revision=2,body='已核对展签。'))
v=api(path,'admin');ck('校方只读，版本记录包含真实负责人评论',not v['editable'] and any(h['body']=='已核对展签。' for h in v['history']))
ck('两个场次对象保持独立标识且进度持久化',all(next(x for x in v['objects'] if x['id']==r['id'])['stage']=='完成' for r in (a,b)))
print(json.dumps(dict(event=event,checks=checks),ensure_ascii=False,indent=2))
