const {chromium}=require('playwright-core');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
(async()=>{
 const url=process.env.CAMPUS_URL||'http://127.0.0.1:18088',out=process.argv[2],creds=JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS));
 const run='QA-'+require('node:crypto').randomUUID().replaceAll('-',''), place='南教楼',title='课程交流',reason='请将名额调整为 18 人再提交。';
 assert.equal(new URL(url).port,'18513','use disposable publishing fixture');
 fs.mkdirSync(out,{recursive:true});
 const b=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
 const sessions={},pages={},errors=[];
 try{
 for(const role of ['club','admin']){
  const p=pages[role]=await b.newPage({viewport:{width:role==='club'?390:1280,height:850}});
  p.on('pageerror',e=>errors.push(e.message));await p.goto(url);
  const r=await p.request.post(url+'/api/auth/login',{form:{user:role,password:creds[role]}});assert.ok(r.ok());sessions[role]=await r.json();
  await p.evaluate(s=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.signed(s),sessions[role]);
 }
 const c=pages.club,a=pages.admin;
 async function refresh(p){await p.evaluate(()=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.refresh())}
 async function action(p,op,fn){const done=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/'+op && r.request().method()==='POST');await fn();const r=await done;assert.ok(r.ok(),op+' '+r.status());console.log(op,r.status());await p.waitForFunction(()=>!document.querySelector('#app').__vue_app__._container._vnode.component.proxy.busy,null,{polling:100,timeout:5000});console.log(op,'ready')}
 await c.locator('.new-activity').click();const f=c.locator('.draft-form');
 await f.getByLabel('活动名称').fill(title);await f.getByLabel('场地',{exact:true}).selectOption(place);await f.getByLabel('开始时间').fill('2027-04-12T15:00');await f.getByLabel('结束时间').fill('2027-04-12T16:30');await f.getByLabel('报名截止').fill('2027-04-12T14:00');
 await f.getByLabel('结束时间').fill('2027-04-12T15:00');await f.getByText('保存草稿').click();await f.getByRole('alert').getByText('结束时间必须晚于开始时间。').waitFor();assert.equal(await f.getByLabel('活动名称').inputValue(),title);await f.getByLabel('结束时间').fill('2027-04-12T16:30');
 await action(c,'create',()=>f.getByText('保存草稿').click());
 const detail=c.locator('.office-detail');await detail.getByText('课程交流',{exact:true}).waitFor();await action(c,'submit',()=>detail.getByText('提交审批').click());
 async function select(p){await p.bringToFront();await refresh(p);await p.getByRole('searchbox').fill(place);await p.locator('.office-list button').filter({hasText:'课程交流'}).click()}
 await select(a);const ad=a.locator('.office-detail');await ad.getByText('退回修改',{exact:true}).click();await ad.getByLabel('需要修改的内容').fill(reason);
 await action(a,'reject',()=>ad.getByText('发送退回意见').click());await c.locator('.tabs button').filter({hasText:'退回修改'}).click();await select(c);
 await detail.getByText('审批退回：'+reason,{exact:true}).waitFor();await c.screenshot({path:path.join(out,'社团退回意见-390.png')});
 await detail.getByText('按退回意见修改时间、场地与名额').click();const edit=detail.locator('.revision-form');assert.equal(await edit.getByLabel('活动场地').inputValue(),place);assert.equal(await edit.getByLabel('活动名额').inputValue(),'30');
 const id=Number((await detail.locator('article').first().getAttribute('id')).replace('event-',''));
 const stateOf=async()=> (await (await c.request.get(url+'/api/state',{headers:{Authorization:'Bearer '+sessions.club.token}})).json()).events.find(x=>x.id===id);
 const initial=await stateOf();const move=form=>a.request.post(url+'/api/move?id='+id,{form,headers:{Authorization:'Bearer '+sessions.admin.token}});
 assert.ok((await move({revision:initial.revision,place,capacity:25})).ok());const stale=await move({revision:initial.revision,place,capacity:12});assert.equal(stale.status(),400);assert.equal((await stateOf()).capacity,25);await refresh(c);await edit.getByText('载入最新场次').click();assert.equal(await edit.getByLabel('活动名额').inputValue(),'25');
 await edit.getByLabel('活动名额').fill('18');await edit.getByLabel('报名截止').fill('2027-04-12T15:30');await edit.getByText('保存场次修改').click();await edit.getByText('报名截止时间不能晚于活动开始时间。').waitFor();assert.equal(await edit.getByLabel('活动名额').inputValue(),'18');await edit.getByLabel('报名截止').fill('2027-04-12T13:45');assert.equal(await edit.getByRole('alert').count(),0);assert.ok(await detail.getByText('提交审批',{exact:true}).isDisabled());await edit.screenshot({path:path.join(out,'退回场次修改-390.png')});await action(c,'move',()=>edit.getByRole('button',{name:'保存场次修改',exact:true}).click());assert.equal((await stateOf()).deadline,Date.parse('2027-04-12T13:45:00+08:00')/1000);console.log('通过：原值回填、时间错误保留输入、旧版本写入被拒、重新载入与北京时间截止值回读。');await action(c,'submit',()=>detail.getByText('提交审批').click());
 await select(a);await ad.getByText(/18 人/).first().waitFor();await ad.locator('.return-note').getByText('上次退回意见').waitFor();assert.ok((await ad.locator('.return-note').innerText()).includes(reason));await a.screenshot({path:path.join(out,'校方待审详情-1280.png')});await action(a,'approve',()=>ad.getByText('批准发布').click());
 const board=await (await a.request.get(url+'/api/board')).json();assert.ok(board.events.some(e=>e.id===id && e.title===title && e.capacity===18 && e.phase==='live'));
 const event=board.events.find(e=>e.id===id);
 const blocked=await c.request.post(url+'/api/create',{headers:{Authorization:'Bearer '+sessions.club.token},form:{title:run+'-冲突验证',place,capacity:1,starts:event.starts,ends:event.ends,deadline:event.deadline}});
 assert.equal(blocked.status(),400);assert.match(await blocked.text(),/场地冲突/);console.log('通过：占用同一场地和时段的新建申请被服务端拒绝。');
 const login=await c.request.post(url+'/api/auth/login',{form:{user:'s003',password:creds.s003}});assert.ok(login.ok());const student=await login.json();
 const joined=await c.request.post(url+'/api/join?id='+event.id,{headers:{Authorization:'Bearer '+student.token},form:{}});assert.ok(joined.ok());
 for(const p of [c,a]){await p.locator('.workspace-nav button').nth(1).click();await p.locator('.task-menu button').filter({hasText:'场地调整'}).click()}
 const next='讲堂群';await refresh(c);const section=c.locator('.venue-assistant');await section.locator(':scope > form select').first().selectOption(String(event.id));await section.locator(':scope > form select').last().selectOption(next);
 await action(c,'venueRequest',()=>section.getByText('检查冲突并提交',{exact:true}).click());await refresh(a);
 const change=a.locator('.venue-assistant>article').filter({hasText:next});await change.locator('.venue-diff').getByText('1 人').waitFor();await change.scrollIntoViewIfNeeded();await change.screenshot({path:path.join(out,'换场审批.png')});
 await action(a,'venueApprove',()=>change.getByText('复核冲突并批准').click());const after=await (await a.request.get(url+'/api/board')).json();
 assert.equal(after.events.find(e=>e.id===event.id).place,next);
 const state=await (await c.request.get(url+'/api/state',{headers:{Authorization:'Bearer '+student.token}})).json();assert.ok(state.notices.some(n=>n.event_id===event.id&&n.body.includes(next)));
 console.log('通过：换场申请显示原场地、新场地和1名预计收件人；批准后公开地点已更新，学生收到换场通知。');
 assert.deepEqual(errors,[]);console.log('通过：创建草稿、首次提交、校方退回、社团读取意见、调整名额、再次提交、校方批准、公开目录核对18人。');
 }finally{try{if(sessions.admin){const r=await pages.admin.request.post(url+'/api/cleanup',{form:{run},headers:{Authorization:'Bearer '+sessions.admin.token}});assert.ok(r.ok())}}finally{await b.close()}}
})().catch(e=>{console.error(e.message);process.exitCode=1});



