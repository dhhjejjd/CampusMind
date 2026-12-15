const {chromium}=require('playwright-core');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
(async()=>{
const url=process.env.CAMPUS_URL||'http://127.0.0.1:18088',pw=JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS)),dir=process.argv[2];
fs.mkdirSync(dir,{recursive:true});const run='QA-'+require('node:crypto').randomUUID().replaceAll('-','');
const b=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'}),p=await b.newPage({viewport:{width:390,height:844}}),s={};
async function api(who,op,form){const r=await p.request.fetch(url+'/api/'+op,{method:form?'POST':'GET',headers:who?{Authorization:'Bearer '+s[who].token}:{},form});assert.ok(r.ok(),op+' '+r.status());return r.json()}
try{
 for(const u of ['club','admin','s003'])s[u]=await api(null,'auth/login',{user:u,password:pw[u]});
 const stamp=Math.floor(Date.now()/1000)+864000;const id=(await api('club','create',{title:run+'-摄影构图实习',place:'讲堂群',capacity:2,starts:stamp,ends:stamp+1800,deadline:stamp})).id;
 await api('club','submit?id='+id,{});await api('admin','approve?id='+id,{});
 await p.goto(url);await p.evaluate(s=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.signed(s),s.s003);
 const tool=p.locator('.student-concierge'),nav=p.locator('.workspace-nav');
 await nav.getByText('活动助手与计划').click();await tool.getByText('本次兴趣与查询设置').click();await tool.getByRole('button',{name:'摄影',exact:true}).click();
 const ask=async q=>{await tool.getByLabel('给活动助手发消息').fill(q);await tool.getByRole('button',{name:'发送',exact:true}).click()};
 await ask('推荐讲堂群的摄影活动');
 const row=tool.locator('.agent-matches li').filter({hasText:'摄影构图实习'});await row.getByText(/本次选择：摄影/).waitFor();
 await row.locator('h3 button').click();await p.locator('.eventdialog[open] h2').getByText('摄影构图实习').waitFor();await p.locator('.detail-more summary').click();await p.getByText('让助手核对我的日程').click();await tool.getByText('已核对这场活动。').waitFor();await row.screenshot({path:path.join(dir,'场次与日程核对.png')});
 const ticket=async()=>(await api('s003','state')).mine.find(x=>x.event_id===id);
 await row.getByRole('button',{name:'办理报名'}).click();await tool.locator('.agent-confirm').waitFor();assert.ok(!await ticket());await tool.getByText('先不办理').click();assert.ok(!await ticket());
 await row.getByRole('button',{name:'办理报名'}).click();await tool.locator('.agent-confirm').screenshot({path:path.join(dir,'报名核对.png')});
 await tool.getByText('确认办理',{exact:true}).click();await tool.getByRole('button',{name:'查看这次行程'}).click();assert.equal(await p.evaluate(()=>document.activeElement.id),'journey-'+id);assert.equal((await ticket()).state,'booked');
 await nav.getByText('活动助手与计划').click();await ask('取消报名 #'+id);await tool.getByText('确认取消报名',{exact:true}).waitFor();assert.equal((await ticket()).state,'booked');await tool.getByText('确认办理',{exact:true}).click();await tool.getByText('返回活动详情',{exact:true}).waitFor();assert.ok(!await ticket());
 const clash=(await api('club','create',{title:run+'-阅读讨论',place:'图书馆东馆',capacity:2,starts:stamp+60,ends:stamp+900,deadline:stamp})).id;
 await api('club','submit?id='+clash,{});await api('admin','approve?id='+clash,{});await api('s003','join?id='+clash,{});
 await tool.getByText('返回活动详情',{exact:true}).click();await p.locator('.detail-more summary').evaluate(el=>{if(!el.parentElement.open)el.click()});await p.getByText('让助手核对我的日程').click();
 await row.getByText(/与以下行程重叠：阅读讨论/).waitFor();assert.ok(!await ticket());
 console.log('通过：临时增加一条已报名的重叠行程后，重新核对显示具体冲突活动，目标场次仍未报名。');
 console.log('通过：兴趣与场馆推荐、显示推荐理由、打开详情并返回、准备和撤回均不占座、确认报名、回执定位到本人行程、确认退票及票据释放。');
}finally{try{if(s.admin)await api('admin','cleanup',{run})}finally{await b.close()}}
})().catch(e=>{console.error(e.message);process.exitCode=1});
