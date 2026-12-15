const {chromium}=require('playwright-core');
const assert=require('node:assert/strict'),fs=require('fs'),path=require('path');
(async()=>{
 const base=process.env.CAMPUS_URL,out=process.env.CAMPUS_EVIDENCE_DIR;
 const pw=JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS));
 const browser=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER||'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 let event,club;const p=await browser.newPage({viewport:{width:1400,height:960}});p.setDefaultTimeout(90000);
 async function post(route,headers,form){const r=await p.request.post(base+'/api/'+route,{headers,form});assert(r.ok(),await r.text());return r.json()}
 async function auth(user){return {Authorization:'Bearer '+(await post('auth/login',{},{user,password:pw[user]})).token}}
 try{
 club=await auth('club');const admin=await auth('admin'),student=await auth('s001');
 const start=Math.floor(Date.now()/1000)+86400;
 event=(await post('create',club,{title:'阅读交流 · 助手报名体验',place:'图书馆总馆',starts:start,ends:start+1800,deadline:start,capacity:2})).id;
 await post('submit',club,{id:event});await post('approve',admin,{id:event});
 const mine=async()=>(await (await p.request.get(base+'/api/state',{headers:student})).json()).mine.filter(t=>t.event_id===event);
 await p.goto(base);await p.locator('input[autocomplete$="username"]:visible').first().fill('s001');await p.locator('input[type=password]:visible').first().fill(pw.s001);
 await p.locator('form:has(input[type=password]:visible) button[type=submit],form:has(input[type=password]:visible) button.primary').first().click();
 await p.getByRole('button',{name:'校园助手',exact:true}).click();const chat=p.locator('.campus-chat');
 await chat.getByRole('button',{name:'＋ 新对话'}).click();
 async function ask(q){const response=p.waitForResponse(r=>r.url().endsWith('/student-chat.jsp')&&r.request().method()==='POST');await chat.locator('textarea').fill(q);await chat.getByRole('button',{name:'发送',exact:true}).click();const r=await response;const text=await r.text();assert(r.ok(),text);return JSON.parse(text.trim().split('\n').at(-1)).data}
 const list=await ask('列出即将举行的校园活动，按开始时间排序。');const pos=list.facts.findIndex(f=>f.id===event)+1;assert(pos>0);
 const preview=await ask('帮我报名第'+pos+'场，只要正式席位');assert.equal(preview.booking.event,event);assert.equal(preview.booking.status,'pending');assert.equal((await mine()).length,0);
 await chat.getByRole('button',{name:'确认报名 · 仅正式席位'}).scrollIntoViewIfNeeded();
 await p.screenshot({path:path.join(out,'报名确认前.png')});
 await p.reload();await chat.getByRole('button',{name:'确认报名 · 仅正式席位'}).click();
 await chat.getByText(/报名成功 · 正式席位/).waitFor();const tickets=await mine();assert.equal(tickets.length,1);assert.equal(tickets[0].state,'booked');
 await p.reload();await chat.getByText('报名成功 · 正式席位，回执票号 '+tickets[0].ticket_id).waitFor();
 await p.screenshot({path:path.join(out,'刷新后报名回执.png')});
 fs.writeFileSync(path.join(out,'浏览器报名验收.json'),JSON.stringify({event,title:preview.facts[0].title,position:pos,preview:preview.booking.status,beforeTickets:0,afterTickets:tickets.length,receipt:tickets[0].ticket_id,reloaded:true},null,2));
 console.log('PASS preview, reload, confirm, receipt');
 }finally{if(event&&club)await post('withdraw',club,{id:event});await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
