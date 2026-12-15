const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{chromium}=require('playwright-core');
(async()=>{
 const url=process.env.CAMPUS_URL,out=process.argv[2],pw=JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS));assert.equal(new URL(url).port,'18501','use disposable wall fixture');
 const b=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
 try{
 const clients=await b.newContext(),display=await b.newContext({viewport:{width:1920,height:1080}}),p=await display.newPage(),sessions={},errors=[],frames=[],requests=[];
 p.on('pageerror',e=>errors.push(e.message));p.on('request',r=>requests.push({path:new URL(r.url()).pathname,auth:!!r.headers().authorization}));p.on('websocket',s=>s.on('framereceived',e=>frames.push(e.payload)));
 // Eliminate a false pass caused by interval polling during the push assertion.
 await p.addInitScript(()=>{const original=window.setInterval;window.setInterval=function(f,ms,...args){return original(f,ms===15000?120000:ms,...args)}});
 async function api(op,user,form){const r=await clients.request.fetch(url+'/api/'+op,{method:form?'POST':'GET',form,headers:user?{Authorization:'Bearer '+sessions[user]}:{}});assert.ok(r.ok(),op+' '+r.status());return r.json()}
 for(const user of ['admin','club2','gate2','s001','s002'])sessions[user]=(await api('auth/login',null,{user,password:pw[user]})).token;
 const baseBoard=await api('board');const e=baseBoard.events.find(e=>e.id===3);assert.ok(e);const now=Math.floor(Date.now()/1000),end=now+3600;
 await p.goto(url+'/display.html');await p.locator('.wall-kpis').waitFor();await p.getByText('实时连接',{exact:true}).waitFor();
 const k=p.locator('.wall-kpis strong');const before=async()=>Number.parseInt(await k.nth(3).innerText());const qty=await before();const empty=Number.parseInt(await k.first().innerText())===0;if(empty)await p.screenshot({path:path.join(out,'今日无活动-1920.png')});
 await api('move?id=3','admin',{place:e.place,capacity:12,starts:now-360,ends:end,deadline:now-360});
 const att=(op,u,form={})=>api('attendance/'+op,u,{id:3,...form});
 const rule=await att('status','club2');await att('configure','club2',{mode:'personal',entrance:'活动入口',register:0,revision:rule.revision,show:now-60,start:now-60,stop:end});
 await p.locator('.wall-agenda').getByText('进行中',{exact:true}).first().waitFor();await p.locator('aside select').selectOption(e.place);await p.locator('.venue-bar').filter({hasText:e.title}).waitFor();
 const waitValue=async n=>p.waitForFunction(n=>parseInt(document.querySelectorAll('.wall-kpis strong')[3].innerText)===n,n,{timeout:7500,polling:80});
 const sum=async()=> (await p.locator('.buckets strong').allTextContents()).reduce((a,n)=>a+Number(n),0);const startTrend=await sum();
 async function issue(u){return (await att('issue',u,{entrance:'活动入口'})).code}const verify=code=>att('verify','gate2',{entrance:'活动入口',mode:'personal',code});
 const code=await issue('s001'),nFrames=frames.length,t0=Date.now();const first=await verify(code);assert.equal(first.status,'accepted');await waitValue(qty+1);const lag=Date.now()-t0;assert.ok(frames.slice(nFrames).includes('refresh'));assert.equal(await sum(),startTrend+1);await p.locator('.venue-bar').filter({hasText:e.title}).getByText('1 人次').waitFor();
 const twice=await verify(code);assert.equal(twice.status,'already');assert.equal(twice.receiptId,first.receiptId);
 const same=await api('board');assert.equal(same.events.find(x=>x.id===3).arrived,1);await p.screenshot({path:path.join(out,'签到实时增量-1920.png')});
 await display.setOffline(true);await p.getByText(/连接中断，显示最后一次/).waitFor();await p.screenshot({path:path.join(out,'断线保留数据-1920.png')});const second=await verify(await issue('s002'));assert.equal(second.status,'accepted');assert.equal(await before(),qty+1);
 await display.setOffline(false);await waitValue(qty+2);await p.getByText('实时连接',{exact:true}).waitFor();assert.equal(await sum(),startTrend+2);await p.locator('.venue-bar').filter({hasText:e.title}).getByText('2 人次').waitFor();
 const receipt=await att('status','gate2');assert.equal(receipt.entries.reduce((a,x)=>a+Number(x.total),0),2);assert.deepEqual(errors,[]);assert.ok(frames.every(m=>m==='refresh'));assert.ok(requests.every(r=>!r.auth&&(!r.path.startsWith('/api/')||r.path==='/api/board')));
 assert.ok(await p.evaluate(()=>document.documentElement.scrollHeight<=innerHeight),'1920×1080');await p.screenshot({path:path.join(out,'重连后对账-1920.png')});
 console.log(JSON.stringify({environment:'single disposable Tomcat + H2, separate display and authenticated clients',emptyScenario:empty,pushedIncrementMs:lag,duplicateReceiptPreserved:true,offlineDisplayedDelta:1,afterReconnectDelta:2,venueReceipts:2,trendDelta:2,publicFramesOnly:true,noScroll1920:true,pageErrors:errors},null,2))
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
