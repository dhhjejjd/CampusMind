const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{chromium}=require('playwright-core');
(async()=>{
const url=process.env.CAMPUS_URL,out=process.argv[2],pw=JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS));
const browser=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'}),p=await browser.newPage({viewport:{width:390,height:850}}),s={};p.setDefaultTimeout(9000);
const run='QA-'+require('node:crypto').randomUUID().replaceAll('-','');
async function api(u,route,body,status=200){const r=await p.request.fetch(url+'/'+route,{method:body?'POST':'GET',headers:u?{Authorization:'Bearer '+s[u].token}:{},form:body});assert.equal(r.status(),status,route);return r.json()}
try{
for(const u of ['admin','club','s003'])s[u]=await api(null,'api/auth/login',{user:u,password:pw[u]});
const day=new Date(Date.now()+86400000*35).toLocaleDateString('sv-SE',{timeZone:'Asia/Shanghai'}),starts=Date.parse(day+'T14:00:00+08:00')/1000;
const id=(await api('club','api/create',{title:run+'-影像交流',place:'南教楼',capacity:5,starts,ends:starts+3600,deadline:starts})).id;
await api('club','api/submit?id='+id,{});await api('admin','api/approve?id='+id,{});
await p.goto(url);await p.evaluate(s=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.signed(s),s.s003);
const nav=p.locator('.workspace-nav');await nav.getByText('活动助手与计划').click();await p.locator('.task-menu').getByText('我的计划').click();const box=p.locator('.student-plan');
if(await box.getByRole('button',{name:'重新安排',exact:true}).isVisible())await box.getByText('重新安排',{exact:true}).click();
await box.getByLabel('起始日期').fill(day);await box.getByLabel('计划周期').selectOption('1');await box.getByText(/保存此方案|用此方案替换已存计划/).click();
const row=box.locator('.saved-plan').filter({hasText:'影像交流'});await row.getByText('计划中 · 可报名').waitFor();const plan=await api('s003','personal-plan.jsp'),old=plan.saved.find(e=>e.id===id);
const mine=async()=>(await api('s003','api/state')).mine.find(x=>x.event_id===id);
assert.ok(!await mine());await api('club','api/venueRequest?id='+id,{place:'讲堂群'});const batch=(await api('admin','api/state')).changes.find(x=>x.event_id===id&&x.status==='pending');await api('admin','api/venueApprove?id='+id,{batch:batch.id});await api('admin','api/move?id='+id,{place:'讲堂群',capacity:5,starts:starts+3600,ends:starts+7200,deadline:starts});
await api('s003','personal-plan.jsp',{revision:plan.revision,ids:String(id),versions:String(old.revision)},409);
await p.evaluate(()=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.refresh());await row.getByText('时间或地点已变更',{exact:true}).waitFor();await row.getByText(/保存时：.*交流室 A/).waitFor();await row.getByText(/最新：.*交流室 B/).waitFor();
await row.screenshot({path:path.join(out,'改期对照-390.png')});await row.getByText('核对最新场次').click();const detail=p.locator('.eventdialog[open]');await detail.getByText('报名参加').click();await p.waitForFunction(id=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.mine[id]?.state==='booked',id);await detail.locator('.detail-back').click();
await box.getByText('日历与计划管理').click();const download=p.waitForEvent('download');await box.getByText('导出当前有效场次日历').click();const ics=fs.readFileSync(await (await download).path(),'utf8');assert.ok(ics.includes('LOCATION:讲堂群'));
await box.getByRole('button',{name:'清空计划',exact:true}).click();await box.getByText('确认清空',{exact:true}).click();await box.getByText('个人计划已清空。').waitFor();assert.equal((await mine()).state,'booked');
console.log('通过：保存计划不报名；旧场次版本保存返回409；对照旧时间地点与最新安排；从详情确认报名；日历使用新地点；清空计划后报名仍有效。');
}finally{try{if(s.admin)await api('admin','api/cleanup',{run})}finally{await browser.close()}}
})().catch(e=>{console.error(e.message);process.exitCode=1});
