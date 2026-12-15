const {chromium}=require('playwright-core');
const fs=require('fs'),assert=require('assert/strict');
const out=process.env.CAMPUS_EVIDENCE_DIR||'student-chat-evidence';fs.mkdirSync(out,{recursive:true});
(async()=>{const browser=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER||'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
try{const p=await browser.newPage({viewport:{width:1440,height:1024}});p.setDefaultTimeout(90000);
const pw=JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS));const base=process.env.CAMPUS_URL||'http://127.0.0.1:18088';
await p.goto(base);await p.locator('input[autocomplete$="username"]:visible').first().fill('s001');await p.locator('input[type=password]:visible').first().fill(pw.s001);
await p.locator('form:has(input[type=password]:visible) button[type=submit], form:has(input[type=password]:visible) button.primary').first().click();
await p.getByRole('button',{name:'校园助手',exact:true}).click();const chat=p.locator('.campus-chat');await chat.getByRole('button',{name:'＋ 新对话'}).click();
const evidence=[];async function ask(q){const start=Date.now(),pending=p.waitForResponse(r=>r.url().endsWith('/student-chat.jsp')&&r.request().method()==='POST');await chat.locator('textarea').fill(q);await chat.getByRole('button',{name:'发送',exact:true}).click();const r=await pending;const payload=await r.text();if(!r.ok())throw Error(payload);const frames=payload.trim().split('\n').map(JSON.parse),t=frames.at(-1).data;assert.equal(frames.at(-1).type,'done',JSON.stringify(t));assert(frames.filter(f=>f.type==='delta').length>1);evidence.push({q,reply:t.reply,model:t.model_name,ids:t.facts.map(x=>x.id),ms:Date.now()-start,streamChunks:frames.filter(f=>f.type==='delta').length});await chat.locator('article').nth(t.seq-1).waitFor();return t}
const first=await ask('列出即将举行的校园活动，按开始时间排序。');assert(first.facts.length>=2);const second=await ask('第二场在哪里，几点开始？');assert.equal(second.facts.length,1);assert.equal(second.facts[0].id,first.facts[1].id);
await p.reload();await chat.locator('article').nth(1).waitFor();const third=await ask('刚才那一场什么时候结束？');assert.equal(third.facts[0].id,second.facts[0].id);
await chat.locator('article').last().getByText('查看地图').click();await p.waitForURL('**/#campus/**');await p.goBack();await chat.locator('article').nth(2).waitFor();await p.screenshot({path:out+'/刷新续聊.png'});
fs.writeFileSync(out+'/网页验收.json',JSON.stringify({thread:await p.evaluate(()=>sessionStorage.getItem('campus-chat-thread')),evidence,restoredTurns:2,mapReturned:true},null,2));}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1});
