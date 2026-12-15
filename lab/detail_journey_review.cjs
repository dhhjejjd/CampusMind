const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
(async()=>{
 const url=process.env.CAMPUS_URL,out=process.argv[2],pw=JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS));
 const browser=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
 try{
 const api=await browser.newContext(),auth={},errors=[],checks=[];
 async function call(route,user,form){const r=await api.request.fetch(url+'/api/'+route,{method:form?'POST':'GET',form,headers:user?{Authorization:'Bearer '+auth[user].token}:{}});assert.ok(r.ok(),route+' '+r.status());return r.json()}
 for(const u of ['club','admin','s001','s003'])auth[u]=await call('auth/login',null,{user:u,password:pw[u]});
 const start=Math.max(Math.floor(Date.now()/1000)+86400*8,...(await call("state","club")).events.filter(e=>e.title==="摄影作品交流").map(e=>Number(e.ends)+600)),stamp=Date.now().toString().slice(-6),name='摄影作品交流',place='讲堂群 '+stamp;
 const {id}=await call('create','club',{title:name,place,capacity:1,starts:start,ends:start+3600,deadline:start,offer_seconds:300});await call('submit?id='+id,'club',{});await call('approve?id='+id,'admin',{});
 async function enter(u,width){const p=await browser.newPage({viewport:{width,height:850}});p.on('pageerror',e=>errors.push(e.message));await p.goto(url);await p.evaluate(a=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.signed(a),auth[u]);await p.getByRole('searchbox').fill(place);await p.locator('#event-'+id+' .card-title').click();const d=p.locator('.eventdialog[open]');await d.getByRole('heading',{name:'时间与地点'}).waitFor();return [p,d]}
 const [p,d]=await enter('s001',390),button=(box,name)=>box.getByRole('button',{name,exact:true});
 await d.getByText('剩余 1 席，共 1 席').waitFor();await button(d,'报名参加').click();await d.getByText('报名成功',{exact:true}).waitFor();await d.getByText('剩余 0 席，共 1 席').waitFor();assert.ok(await d.evaluate(el=>el.scrollWidth<=el.clientWidth));await p.screenshot({path:path.join(out,'学生报名-390.png')});checks.push('目录搜索进入详情；报名成功；剩余席位从 1 变为 0；390px 无详情横向溢出');
 await button(d,'查看我的行程').click();await p.locator('#journey-'+id).waitFor();assert.equal(await d.count(),0);await p.locator('#journey-'+id).getByRole('button',{name}).click();await d.waitFor();checks.push('从详情定位本人行程，再由同一行程返回场次');
 const [q,f]=await enter('s003',1280);await button(f,'加入候补').click();await f.locator('.booking-status').getByText('候补中').waitFor();await f.getByText('名额与候补规则').click();await f.getByText(/候补 1 人/).waitFor();await q.screenshot({path:path.join(out,'满额候补-1280.png')});checks.push('第二位学生进入满额场次并加入候补，详情显示候补 1 人');
 await p.bringToFront();await d.getByText('行程管理').click();await button(d,'取消报名').click();await button(d,'保留报名').click();let snapshot=await call('state','s001');assert.equal(snapshot.mine.find(t=>t.event_id===id).state,'booked');await button(d,'取消报名').click();await button(d,'确认取消报名').click();await d.getByRole('status').getByText('报名已取消').waitFor();checks.push('保留报名后服务端票据仍有效，确认取消后详情显示回执');
 await q.bringToFront();await button(f,'确认预留席位').waitFor({timeout:25000});await button(f,'确认预留席位').click();await f.locator('.booking-status').getByText('报名成功').waitFor();snapshot=await call('state','s003');assert.equal(snapshot.mine.find(t=>t.event_id===id).state,'booked');assert.ok(!(await call('state','s001')).mine.find(t=>t.event_id===id));checks.push('首位学生退位后第二位在原页面获得邀请并确认；服务端最终仅第二位持票');assert.deepEqual(errors,[]);
 console.log(JSON.stringify({event:id,checks,pageErrors:errors},null,2));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
