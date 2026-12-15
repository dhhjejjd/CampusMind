const {chromium}=require('playwright-core');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
(async()=>{
 const url=process.env.CAMPUS_URL,out=process.argv[2],pw=JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS));
 const browser=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
 try {
 const c=await browser.newPage(),s=await browser.newPage({viewport:{width:390,height:844}}),tokens={},errors=[];
 for(const p of [c,s])p.on('pageerror',e=>errors.push(e.message));
 async function api(endpoint,user,form){const r=await c.request.fetch(url+endpoint,{method:form?'POST':'GET',form,headers:user?{Authorization:'Bearer '+tokens[user].token}:{}});assert.ok(r.ok(),endpoint+' '+r.status());return r.json()}
 for(const user of ['club','s003','admin'])tokens[user]=await api('/api/auth/login',null,{user,password:pw[user]});
 const starts=Math.floor(Date.now()/1000)+86400*24,place='讲堂群 '+Date.now().toString().slice(-6),title='QA-'+require('node:crypto').randomUUID().replaceAll('-','')+'-影像分享会'+Date.now().toString().slice(-6);
 const {id}=await api('/api/create','club',{title,place,starts,ends:starts+3600,deadline:starts,capacity:20});
 for(const [op,user] of [['submit','club'],['approve','admin']])await api('/api/'+op+'?id='+id,user,{});
 for(const [p,user] of [[c,'club'],[s,'s003']]){await p.goto(url);await p.evaluate(v=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.signed(v),tokens[user])}
 await c.bringToFront();await c.getByRole('searchbox').fill(title.split('-').pop());await c.locator('.office-list button').filter({hasText:'影像分享会'}).first().click();
 await c.locator('#event-'+id).getByText('现场岗位',{exact:true}).click();const owner=c.locator('.shift-desk:visible');
 await owner.getByText('邀请学生值班').click();await owner.getByLabel('学生账号').fill('s003');await owner.getByLabel('岗位职责').fill('展厅入口引导');await owner.getByText('发送岗位邀请').click();await owner.getByText('待回应',{exact:true}).waitFor();
 await s.bringToFront();await s.locator('.workspace-nav').getByText('消息与记录').click();
 await s.evaluate(()=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.refresh());
 const notice=s.locator('.notice-row').filter({hasText:'岗位邀请'}).first();await notice.locator('summary').click();await notice.getByText('查看岗位邀请').click();
 const desk=s.locator('.shift-desk:visible'),student=desk.locator('.shift-item').filter({hasText:title.split('-').pop()});await student.getByText('展厅入口引导',{exact:true}).waitFor();await student.scrollIntoViewIfNeeded();await student.screenshot({path:path.join(out,'学生回应岗位.png')});
 assert.equal(await s.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
 await student.getByText('接受岗位').click();await student.getByText('已确认',{exact:true}).waitFor();
 await c.bringToFront();await owner.getByText('已确认',{exact:true}).waitFor({timeout:22000});await owner.screenshot({path:path.join(out,'社团岗位回执.png')});
 await s.bringToFront();await student.getByText('退出岗位').click();await desk.getByText(/历史岗位/).click();await desk.locator('details p').filter({hasText:title.split('-').pop()}).getByText(/已退出/).or(desk.locator('details p').filter({hasText:title.split('-').pop()}).filter({hasText:'已退出'})).first().waitFor();
 const rows=await api('/shifts.jsp?event='+id,'club');assert.equal(rows.length,1);assert.equal(rows[0].stage,'left');assert.equal(rows[0].revision,3);assert.deepEqual(errors,[]);
 console.log(JSON.stringify({event:id,ownerInvitation:true,studentNoticeOpened:true,acceptedInJourney:true,ownerAutoUpdated:true,leftInHistory:true,storedRevision:3,studentViewport:390,noHorizontalOverflow:true,pageErrors:errors},null,2));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
