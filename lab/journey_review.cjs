const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{chromium}=require('playwright-core');
(async()=>{
 const url=process.env.CAMPUS_URL||'http://127.0.0.1:18088',pw=JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS)),out=process.argv[2],sessions={};
 const run='QA-'+require('node:crypto').randomUUID().replaceAll('-',''), name='摄影作品讨论会', room='图书馆东馆';
 fs.mkdirSync(out,{recursive:true});
 const browser=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
 const p=await browser.newPage({viewport:{width:390,height:844}});p.setDefaultTimeout(10000);const errors=[];p.on('pageerror',e=>errors.push(e.message));
 async function api(user,op,form,expected=200){
 const r=await p.request.fetch(url+'/api/'+op,{headers:user?{Authorization:'Bearer '+sessions[user].token}:{},method:form?'POST':'GET',form});
 assert.equal(r.status(),expected,op);return r.json()}
 try{
 for(const u of ['admin','club','s002','s003'])sessions[u]=await api(null,'auth/login',{user:u,password:pw[u]});
 const id=(await api('club','create',{title:run+'-'+name,place:room,capacity:1,offer_seconds:300})).id;
 await api('club','submit?id='+id,{});await api('admin','approve?id='+id,{});
 await api('s002','join?id='+id,{});await api('s003','join?id='+id,{});await api('s002','cancel?id='+id,{});
 await p.goto(url);await p.evaluate(async s=>{await document.querySelector('#app').__vue_app__._container._vnode.component.proxy.signed(s)},sessions.s003);
 const nav=p.locator('.workspace-nav');await nav.getByText('消息与记录').click();
 const inbox=p.locator('.inbox-work'),task=inbox.locator('.inbox-tasks article').filter({hasText:name});
 await task.getByRole('button',{name:'确认候补席位'}).waitFor();await task.scrollIntoViewIfNeeded();await p.screenshot({path:path.join(out,'候补确认-390.png')});
 await task.getByRole('button',{name:'确认候补席位'}).click();await inbox.getByRole('status').getByText(/预留席位已确认/).waitFor();assert.equal(await task.count(),0);
 await nav.getByText('我的行程').click();const journey=p.locator('.itinerary article').filter({hasText:name});await journey.getByText('出示电子票').waitFor();
 let state=await api('s003','state');assert.equal(state.mine.find(t=>t.event_id===id).state,'booked');console.log('通过：消息页直接确认候补，回执可见、待办消失，行程中票据变为已报名。');
 await journey.getByText('出示电子票').click();await p.locator('.attendance-dialog').waitFor();await p.locator('.attendance-dialog .exit').click();
 const normal=state.notices.find(n=>n.event_id===id);await api('s003','ack?id='+id,{notice:normal.id},400);
 async function relocate(place){await api('club','venueRequest?id='+id,{place});const changes=(await api('admin','state')).changes;const row=changes.find(b=>b.event_id===id&&b.new_place===place);await api('admin','venueApprove?id='+id,{batch:row.id});return row}
 await relocate('图书馆总馆');const old=(await api('s003','state')).moveTasks.find(t=>t.event_id===id);
 const newest='讲堂群';await relocate(newest);await api('s003','ack?id='+id,{notice:old.notice},400);
 await nav.getByText('消息与记录').click();
 await inbox.getByRole('button',{name:/未读（/}).click();
 const row=p.locator('.notice-row').filter({hasText:newest}).first();await row.locator('summary').click();
 const n=Number(await row.getAttribute('data-notice'));await p.waitForFunction(n=>document.querySelector('[data-notice="'+n+'"] summary span')?.textContent==='已读',n);
 state=await api('s003','state');assert.equal(state.notices.find(x=>x.id===n).ack,0);await row.scrollIntoViewIfNeeded();await p.screenshot({path:path.join(out,'换场通知-390.png')});
 await task.getByRole('button',{name:'确认新地点'}).click();await inbox.getByRole('status').getByText(/已确认新地点/).waitFor();assert.equal(await task.count(),0);await row.getByText('已确认',{exact:true}).waitFor();state=await api('s003','state');assert.equal(state.notices.find(x=>x.id===n).ack,1);assert.ok(!state.moveTasks.some(t=>t.event_id===id));
 await row.locator('summary').click();await row.waitFor({state:'detached'});await inbox.getByRole('button',{name:'全部',exact:true}).click();await row.locator('summary').click();await row.getByText('已确认',{exact:true}).waitFor();await row.getByRole('button',{name:'查看这次行程'}).click();assert.equal(await p.evaluate(()=>document.activeElement.id),'journey-'+id);await journey.getByText(newest,{exact:false}).first().waitFor();assert.equal(await journey.getByText('确认新地点').count(),0);assert.deepEqual(errors,[]);
 console.log('通过：阅读与回执分离，普通通知及旧换场通知不能提交回执，最新换场确认后待办消失，行程显示新地点。');
 }finally{try{if(sessions.admin)await api('admin','cleanup',{run})}finally{await browser.close()}}
})().catch(e=>{console.error(e.message);process.exitCode=1});
