/* Run against an isolated portable instance with CAMPUS_URL and CAMPUS_TEST_CREDENTIALS. */
const { chromium, request } = require('playwright-core');
const { readFileSync } = require('node:fs');
const assert = require('node:assert/strict');
const run = 'QA-'+require('node:crypto').randomUUID().replaceAll('-','');
(async()=>{
 const url=process.env.CAMPUS_URL,pw=JSON.parse(readFileSync(process.env.CAMPUS_TEST_CREDENTIALS));
 const client=await request.newContext(),sessions={};
 async function api(user,path,form,expected=200){
  const response=await client.fetch(url+'/api/'+path,{method:form?'POST':'GET',form,headers:sessions[user]?{Authorization:'Bearer '+sessions[user].token}:{}});
  assert.equal(response.status(),expected,path);return response.json();
 }
 const browser=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
 try{
  for(const u of ['club','admin','s003'])sessions[u]=await api(null,'auth/login',{user:u,password:pw[u]});
  const id=(await api('club','create',{title:run+'-registration',place:'南教楼',capacity:1})).id;
  await api('club','submit?id='+id,{});await api('admin','approve?id='+id,{});
  const rule=await api('club','attendance/status',{id}),now=rule.serverTime;
  const config={id,entrance:'主入口',mode:'personal',register:now+600,show:now+610,start:now+620,stop:now+700,revision:0};
  await api('club','attendance/configure',config);
  for(const [u,path] of [[null,'board'],['s003','state'],['club','state'],['admin','state']]){
   const event=(await api(u,path)).events.find(e=>e.id===id);assert.equal(event.registration_state,'scheduled');
  }
  await api('s003','join?id='+id,{},400);console.log('PASS same scheduled state on four views; early join rejected');
  const p=await browser.newPage();await p.goto(url);
  await p.waitForFunction(()=>document.querySelector('#app').__vue_app__);
  await p.evaluate(async s=>{const app=document.querySelector('#app').__vue_app__._container._vnode.component.proxy;await app.signed(s);},sessions.s003);
  const card=p.locator('#event-'+id);
  const detail=p.locator('.eventdialog[open]');await card.locator('.card-title').click();await detail.getByRole('button',{name:'报名尚未开放'}).waitFor();assert.ok(await detail.getByRole('button',{name:'报名尚未开放'}).isDisabled());
  console.log('PASS student card explains why registration is unavailable');
  const discovery=await p.evaluate(id=>{
    const app=document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
    const e=app.events.find(x=>x.id===id);
    const result=campusSearch('可报名',[e],CampusPlaces);
    const vm={...window.CampusPlan.data(),events:[e],mine:{},ready:true,eligible:true,shifts:[]};
    return [window.PersonalEventAgent.methods.openFor(e),result.rows.length,window.CampusPlan.computed.availability.call(vm).pool.length];
  },id);
  assert.deepEqual(discovery,[false,0,0]);console.log('PASS assistant, map search and plan candidate calculation exclude scheduled activity');
  await api('club','attendance/configure',{...config,register:now-1,revision:1});
  await p.evaluate(()=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.refresh());
  await detail.getByRole('button',{name:'报名参加'}).click();
  await p.waitForFunction(()=>!document.querySelector('#app').__vue_app__._container._vnode.component.proxy.busy);
  const confirm=p.getByRole('button',{name:'仍然报名'});if(await confirm.isVisible())await confirm.click();
  const diagnostic=await p.evaluate(()=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.message);
  if(diagnostic)console.log('Student feedback:',diagnostic);
  await p.waitForFunction(id=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.mine[id]?.state==='booked',id);
  assert.equal((await api('s003','state')).mine.find(t=>t.event_id===id).state,'booked');
  console.log('PASS reopened card enrolls through UI; ticket and refreshed state agree');
  await detail.locator('.detail-back').click();await p.locator('.workspace-nav button').filter({hasText:/活动助手与计划|组织活动|场地与提案|使用指南/}).click();
  const assistant=p.locator('.student-concierge');
  await p.route('**/student-intent.jsp',route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:'测试：推理暂不可用'})}));
  await assistant.getByText('本次兴趣与查询设置',{exact:true}).click();await assistant.getByRole('checkbox').check();await assistant.getByLabel('给活动助手发消息').fill('我的日程');
  await assistant.getByRole('button',{name:'发送',exact:true}).click();
  await assistant.getByText('模型不可用 · 快捷查询').waitFor();
  await assistant.getByLabel('给活动助手发消息').fill('取消报名');await assistant.getByRole('button',{name:'发送',exact:true}).click();
  await assistant.getByText('测试：推理暂不可用').waitFor();
  assert.equal((await api('s003','state')).mine.find(t=>t.event_id===id).state,'booked');
  console.log('PASS model-unavailable branch serves read-only schedule and preserves enrollment on action request');
  let release,seen;const held=new Promise(r=>release=r),posted=new Promise(r=>seen=r);
  await p.route('**/api/cancel?*',async route=>{const response=await route.fetch();seen();await held;await route.fulfill({response});});
  await p.locator('.workspace-nav button').first().click();
  await card.locator('.card-title').click();await detail.getByText('行程管理',{exact:true}).click();await detail.getByRole('button',{name:'取消报名',exact:true}).click();await posted;
  await p.evaluate(async next=>{const app=document.querySelector('#app').__vue_app__._container._vnode.component.proxy;await app.signed(next);app.message='新工作台';},sessions.club);
  const done=p.waitForResponse(r=>r.url().includes('/api/cancel?'));release();await done;
  assert.equal(await p.evaluate(()=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.message),'新工作台');
  assert.ok(!(await api('s003','state')).mine.some(t=>t.event_id===id));
  console.log('PASS committed cancellation cannot overwrite next account feedback');
  await p.evaluate(id=>{const app=document.querySelector('#app').__vue_app__._container._vnode.component.proxy;app.showTicket(app.events.find(e=>e.id===id));},id);
  await p.getByRole('button',{name:'保存规则'}).click();
  await p.locator('.attendance-dialog .result').filter({hasText:'规则已保存'}).waitFor();
  await p.locator('.attendance-dialog .exit').click();console.log('PASS organizer rule receipt survives status reload');
  await p.evaluate(async()=>{const room=window.SessionRoomPanel.methods;
   const vm={opened:false,panelVersion:0,cancelLoad(){clearTimeout(this.timer)},event:{id:1}};
   let release;vm.load=()=>new Promise(r=>release=r);const pending=room.toggle.call(vm);
   await room.toggle.call(vm);release();await pending;
   if(vm.timer||vm.qr)throw Error('closed room restarted polling');
  });
  console.log('PASS delayed initial room read cannot restart polling after close');
 }finally{try{if(sessions.admin)await api('admin','cleanup',{run})}finally{await browser.close();await client.dispose();}}
})().catch(e=>{console.error(e.message);process.exitCode=1;});
