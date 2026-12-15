from wish_http import *
for u in ['club','s002']:tokens[u]=api('api/auth/login',fields=dict(user=u,password=pw[u]))['token']
eid=int(os.environ['CAMPUS_ROOM_EVENT']);path='room-minutes.jsp?event='+str(eid)
old=api(path);rev=old[0]['revision'] if old else 0
api(path,'s002',dict(action='suggest'),403);v=api(path,'club',dict(action='suggest'))
ck('模型建议保留已发布答复',v['model']=='qwen2.5:7b' and '可以，请准备三张主题相关的照片。' in v['draft'])
ck('生成草稿不影响公开纪要',api(path)==old)
api(path,'club',dict(action='publish',body=v['draft'],revision=rev));ck('负责人确认后公开，过时发布被拒绝',api(path)[0]['revision']==rev+1)
api(path,'club',dict(action='publish',body='过时编辑',revision=rev),409)
print(json.dumps(dict(event=eid,model=v['model'],checks=checks),ensure_ascii=False,indent=2))
