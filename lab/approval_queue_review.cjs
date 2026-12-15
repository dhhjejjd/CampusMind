const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
(async()=>{
 const url=process.env.CAMPUS_URL, accounts=JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS)),out=process.argv[2];
 const run='QA-'+require('node:crypto').randomUUID().replaceAll('-',''),place='南教楼';
 const browser=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'}),p=await browser.newPage({viewport:{width:390,height:844}}),sessions={};
 const errors=[];p.on('pageerror',e=>errors.push(e.message));
 async function api(route,user,form,expected=200){const r=await p.request.fetch(url+'/api/'+route,{method:form?'POST':'GET',form,headers:user?{Authorization:'Bearer '+sessions[user].token}:{}});assert.equal(r.status(),expected,route);return r.json()}
 try{
 for(const user of ['admin','club'])sessions[user]=await api('auth/login',null,{user,password:accounts[user]});
 const ids=[],titles=['摄影作品评议','校园阅读讨论'],reason='请说明现场分组安排。';
 for(let i=0;i<2;i++){const starts=Math.floor(Date.now()/1000)+86400*(10+i);const {id}=await api('create','club',{title:run+'-'+titles[i],place,capacity:16,starts,ends:starts+3600,deadline:starts});ids.push(id);await api('submit?id='+id,'club',{})}
 await p.goto(url);await p.evaluate(s=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.signed(s),sessions.admin);
 await p.getByRole('searchbox').fill(place);const list=p.locator('.office-list'),sheet=p.locator('.approval-sheet');await list.getByText(titles[0]).click();
 await sheet.getByText('退回修改').click();await sheet.getByLabel('需要修改的内容').fill(reason);
 await list.getByText(titles[1]).click();assert.equal(await sheet.locator('textarea').count(),0);await list.getByText(titles[0]).click();assert.equal(await sheet.locator('textarea').inputValue(),reason);
 const old=(await api('state','admin')).events.find(e=>e.id===ids[0]);await api('move?id='+ids[0],'admin',{place,capacity:20,revision:old.revision});
 for(const op of ['approve','reject'])await api(op+'?id='+ids[0],'admin',{revision:old.revision,reason},400);
 await p.evaluate(()=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.refresh());await sheet.getByText('20 人').waitFor();assert.ok(await sheet.getByText('发送退回意见').isDisabled());await sheet.getByText('已核对最新申请').click();
 await sheet.screenshot({path:path.join(out,'校方核对与退回-390.png')});assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await sheet.getByText('发送退回意见').click();const receipt=p.locator('.approval-receipt');await receipt.getByText(/摄影作品评议已退回/).waitFor();await sheet.getByText(titles[1]).waitFor();assert.equal(await p.getByRole('searchbox').inputValue(),place);
 await sheet.getByText('批准发布').click();await receipt.getByText(/校园阅读讨论已批准发布。当前筛选下的待审场次已处理完/).waitFor();
 const state=await api('state','club');assert.equal(state.events.find(e=>e.id===ids[0]).phase,'rejected');assert.equal(state.events.find(e=>e.id===ids[1]).phase,'live');assert.ok(state.reviewNotes.some(n=>n.event_id===ids[0]&&n.body.includes(reason)));assert.deepEqual(errors,[]);
 console.log('通过：两场切换保留各自退回草稿；旧版本批准与退回均被服务端拒绝；核对新名额后可退回；自动定位下一场、保留搜索、队列清空回执；社团端核对一场退回一场发布。390px 无横向溢出。');
 }finally{try{if(sessions.admin)await api('cleanup','admin',{run})}finally{await browser.close()}}
})().catch(e=>{console.error(e);process.exitCode=1});
