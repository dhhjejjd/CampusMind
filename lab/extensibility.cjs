const {chromium}=require('playwright-core'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const base=process.env.CAMPUS_EXTENSION_URL||'http://127.0.0.1:18196',run='QA-'+crypto.randomUUID().replaceAll('-',''),report={};
const accounts={club:'media-lab',admin:'review-z',student:'visitor-z',gate:'entry-z'};
async function call(op,role,form){const headers={};if(role)headers.Authorization='Basic '+Buffer.from(accounts[role]+':fixture').toString('base64');let r=await fetch(base+'/api/'+op,{method:form?'POST':'GET',headers,body:form?new URLSearchParams(form):undefined});assert(r.ok,op+' '+r.status);return r.json()}
async function event(name,place,start,end){const id=(await call('create','club',{title:run+'-'+name,place,starts:start,ends:end,deadline:start,capacity:5})).id;await call('submit?id='+id,'club',{});await call('approve?id='+id,'admin',{});return id}
(async()=>{let b;try{
 const choices=await call('accounts');assert(choices.some(a=>a.id===accounts.student));assert(choices.every(a=>Object.keys(a).sort().join()==='id,label,role'));
 const t=Math.floor(Date.now()/1000)+7200;
 const a=await event('已有预约','创新楼',t,t+3600),c=await event('交叠活动','滨河馆',t+1800,t+4500),d=await event('相邻活动','北侧展厅',t+3600,t+5400);
 await call('join?id='+a,'student',{});const snap=await call('state','club');assert.equal(snap.events.find(e=>e.id===a).gate_user,accounts.gate);report.externalAccounts='PASS';
 b=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});const p=await b.newPage();
 await p.goto(base);await p.locator('header select').selectOption(accounts.student);await p.locator('input[type=password]').fill('fixture');await p.getByRole('button',{name:'载入',exact:true}).click();
 const card=id=>p.locator('#event-'+id);
 await card(c).getByRole('button',{name:'报名参加'}).click();let modal=p.getByRole('dialog',{name:'你的日程有重叠'});await modal.waitFor();assert((await modal.innerText()).includes('已有预约'));
 let state=await call('state','student');assert(!state.mine.some(x=>x.event_id===c));
 await p.screenshot({path:path.join(path.dirname(process.argv[2]),'11-日程冲突提醒.png')});
 await modal.getByRole('button',{name:'查看我的日程'}).click();await p.getByRole('button',{name:'全部活动',exact:true}).click();await card(c).getByRole('button',{name:'报名参加'}).click();await modal.getByRole('button',{name:'仍然报名'}).click();
 await card(c).getByRole('button',{name:'电子票二维码'}).waitFor();await call('cancel?id='+c,'student',{});
 await card(d).getByRole('button',{name:'报名参加'}).click();await card(d).getByRole('button',{name:'电子票二维码'}).waitFor();
 state=await call('state','student');await call('checkin?id='+d,'gate',{token:state.mine.find(x=>x.event_id===d).token});
 report.conflict='PASS: overlap, dismiss without write, acknowledge, touching boundaries and cancellation';report.newGate='PASS';
 await p.locator('header select').selectOption('screen');await p.getByLabel('场馆筛选').selectOption('滨河馆');assert.equal(await p.locator('.cards>article').count(),1);report.unmappedVenue='PASS';
 await p.locator('.map button').filter({hasText:'创新楼'}).click();assert.equal(await p.getByLabel('场馆筛选').inputValue(),'创新楼');assert((await card(a).locator('.cover img').getAttribute('src')).includes('camera.webp'));report.externalCatalog='PASS';
 }finally{if(b)await b.close();await call('cleanup','admin',{run});fs.writeFileSync(process.argv[2],JSON.stringify(report,null,2));console.log(report)}})().catch(e=>{console.error(e);process.exitCode=1})
