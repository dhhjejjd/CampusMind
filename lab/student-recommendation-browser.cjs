const {chromium}=require('playwright-core');
const fs=require('fs'),assert=require('node:assert/strict'),path=require('path');
(async()=>{
 const out=process.env.CAMPUS_EVIDENCE_DIR,base=process.env.CAMPUS_URL||'http://127.0.0.1:18088';
 const passwords=JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS));
 fs.mkdirSync(out,{recursive:true});const results=[];
 const browser=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER||'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 try{
 const p=await browser.newPage({viewport:{width:1400,height:960}});p.setDefaultTimeout(90000);
 await p.goto(base);await p.locator('input[autocomplete$="username"]:visible').first().fill('s002');
 await p.locator('input[type=password]:visible').first().fill(passwords.s002);
 await p.locator('form:has(input[type=password]:visible) button[type=submit],form:has(input[type=password]:visible) button.primary').first().click();
 await p.getByRole('button',{name:'校园助手',exact:true}).click();
 const chat=p.locator('.campus-chat');
 await chat.getByRole('button',{name:'＋ 新对话'}).click();
 async function ask(q){
  await chat.locator('textarea').fill(q);const pending=p.waitForResponse(r=>r.url().endsWith('/student-chat.jsp')&&r.request().method()==='POST');
  await chat.getByRole('button',{name:'发送',exact:true}).click();const r=await pending;const text=await r.text();assert(r.ok(),text);
  const frame=JSON.parse(text.trim().split('\n').at(-1));assert.equal(frame.type,'done',text);
  const t=frame.data;results.push({question:q,reply:t.reply,filters:t.filters,results:t.facts});await chat.locator('article').nth(t.seq-1).waitFor();return t;
 }
 const first=await ask('推荐适合我的活动');assert(first.facts.length>=2);assert.match(first.facts[0].reason,/已报名或到场/);assert(!first.facts.some(f=>f.id===14));
 const compared=await ask('比较第一场和第二场');assert.deepEqual(compared.facts.map(f=>f.id),first.facts.slice(0,2).map(f=>f.id));
 const why=await ask('为什么推荐第一场？');assert.equal(why.facts[0].id,first.facts[0].id);assert.match(why.reply,/运动/);
 const filtered=await ask('推荐有余位的阅读活动');assert.equal(filtered.filters.topic,'阅读');assert.equal(filtered.filters.seat,true);assert(filtered.facts.length);
 const day=filtered.facts[0].starts.slice(0,10);
 const empty=await ask('换成2001-01-01上午');assert.equal(empty.facts.length,0);assert.equal(empty.filters.topic,'阅读');
 await p.reload();await chat.locator('article').nth(4).waitFor();
 const restored=await ask('改成'+day+'下午');assert.equal(restored.filters.topic,'阅读');assert.equal(restored.filters.seat,true);assert(restored.facts.length);assert.equal(restored.facts[0].id,filtered.facts[0].id);
 await chat.locator('article').last().getByText('查看地图').first().click();await p.waitForURL('**/#campus/**');const map=p.url();assert(decodeURIComponent(map).includes(restored.facts[0].place));assert(map.includes(day));await p.goBack();await chat.locator('article').nth(5).waitFor();
 let shared=false;
 if(process.env.CAMPUS_PEER_URL){
 const login=await p.request.post(base+'/api/auth/login',{form:{user:'s002',password:passwords.s002}});
 assert(login.ok());const token=(await login.json()).token,thread=await p.evaluate(()=>sessionStorage.getItem('campus-chat-thread'));
 const data=await p.request.get(process.env.CAMPUS_PEER_URL+'/student-chat.jsp',{params:{thread},headers:{Authorization:'Bearer '+token}});
 assert(data.ok());const last=(await data.json()).turns.at(-1);assert.deepEqual(last.filters,restored.filters);assert.deepEqual(last.facts,restored.facts);shared=true;
 }
 await p.screenshot({path:path.join(out,'推荐与连续筛选.png')});
 fs.writeFileSync(path.join(out,'网页推荐验收.json'),JSON.stringify({results,map,returned:true,shared},null,2));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
