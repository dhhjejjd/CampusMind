const {chromium}=require('playwright-core');
const fs=require('fs'),path=require('path'),assert=require('assert/strict');
(async()=>{
const base=process.env.CAMPUS_URL,out=process.env.CAMPUS_EVIDENCE_DIR,pw=JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS));
const fixtures=JSON.parse(fs.readFileSync(path.join(out,'测试场次.json')));
const browser=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER||'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
const checks={};
try{
 for(const [user,fixture,question,button] of [
 ['club','draft','哪些草稿还没提交？','打开场次管理'],
 ['admin','pending','哪些场次待审批？','打开审批申请'],
 ['gate2','live','我有哪些可核验场次？','打开核验工作台'],
 ['s001','','','']]){
 const p=await browser.newPage({viewport:{width:1360,height:900}});p.setDefaultTimeout(30000);
 await p.goto(base);await p.locator('input[autocomplete$="username"]:visible').first().fill(user);await p.locator('input[type=password]:visible').first().fill(pw[user]);await p.locator('form:has(input[type=password]:visible) button[type=submit],form:has(input[type=password]:visible) button.primary').first().click();
 if(user==='s001'){
 await p.getByRole('button',{name:'校园助手',exact:true}).click();await p.getByRole('button',{name:'＋ 新对话'}).click();
 await p.getByLabel('给校园助手发消息').fill('帮我报名 #'+fixtures.live);await p.getByRole('button',{name:'发送',exact:true}).click();
 await p.getByRole('button',{name:'确认报名 · 仅正式席位'}).waitFor();await p.getByRole('button',{name:'放弃本次报名'}).click();await p.getByText('已放弃本次报名',{exact:true}).waitFor();checks.student='报名预览与放弃均通过';await p.close();continue;
 }
 await p.getByRole('button',{name:'工作台助手',exact:true}).click();const box=p.locator('.work-assistant');
 const pending=p.waitForResponse(r=>r.url().endsWith('/work-assistant.jsp'));await box.getByRole('button',{name:question,exact:true}).click();
 const data=await (await pending).json();const target=data.rows.find(r=>r.id===fixtures[fixture]);assert(target);
 const row=box.getByRole('listitem').filter({hasText:target.title});await row.getByRole('button',{name:button}).click();
 if(user==='gate2')await p.locator('.gate-console[open] h2').filter({hasText:target.title}).waitFor();
 else await p.locator('.office-detail #event-'+target.id).waitFor();
 checks[user]={button,id:target.id,title:target.title};await p.screenshot({path:path.join(out,user+'-办理入口.png')});await p.close();
 }
 const p=await browser.newPage();p.setDefaultTimeout(30000);
 for(const wall of [false,true]){
 await p.goto(base+(wall?'/display.html':'/'));if(!wall)await p.getByRole('button',{name:/访客浏览校园总览/}).click();
 const box=p.locator('.board-questions');await box.locator('summary').click();await box.getByRole('button',{name:'累计签到人数是多少？'}).click();
 await box.getByRole('status').filter({hasText:'人次'}).waitFor();
 const board=await (await p.request.get(base+'/api/board')).json();const date=new Date(board.updated+8*3600000).toISOString().slice(0,10);const midnight=Date.parse(date+'T00:00:00+08:00')/1000;
 const scope=wall?board.events.filter(e=>e.starts<midnight+86400&&e.ends>midnight):board.events;
 assert((await box.getByRole('status').innerText()).includes(scope.length+' 个公开场次'));const total=scope.reduce((sum,e)=>sum+Number(e.arrived),0);
 assert((await box.getByRole('status').innerText()).includes('合计 '+total+' 人次'));
 await box.getByRole('textbox').fill('查学生名单');await box.getByRole('button',{name:'查询',exact:true}).click();await box.getByText('大屏只提供公开场次的汇总数据。').waitFor();
 await box.getByRole('textbox').fill('图书馆总馆有几场活动？');await box.getByRole('button',{name:'查询',exact:true}).click();await box.getByRole('button',{name:'定位场馆'}).click();
 assert(decodeURIComponent(p.url()).includes('图书馆总馆'));checks[wall?'wall':'guest']={total,venueLinked:true};
 if(wall)await box.screenshot({path:path.join(out,'公开大屏问数.png')});
 }
 fs.writeFileSync(path.join(out,'五端网页验收.json'),JSON.stringify(checks,null,2));console.log('PASS five surfaces and guest navigation');
}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
