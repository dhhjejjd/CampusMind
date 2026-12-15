const {chromium,request}=require('playwright-core'),fs=require('node:fs'),assert=require('node:assert/strict');
(async()=>{
const pw=JSON.parse(fs.readFileSync(process.argv[2],'utf8')),base=process.argv.slice(3,5).map(n=>'http://127.0.0.1:'+n);
const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
try{
const users={};
async function http(who,n,op,params){
 const r=await request.newContext();try{const resp=await r.fetch(base[n]+'/api/'+op,{method:params?'POST':'GET',headers:users[who]?{Authorization:'Bearer '+users[who].token}:{},form:params});
 assert.ok(resp.ok(),op+' '+resp.status());return resp.json();}finally{await r.dispose();}
}
for(const u of ['gate','club','admin','s002'])users[u]=await http('',0,'auth/login',{user:u,password:pw[u]});
const board=await browser.newPage();await board.goto(base[0]+'/display.html');await board.locator('.wall-kpis').waitFor();
const state=await http('',0,'board');const occupied=new Set(state.events.filter(e=>e.starts<=Date.now()/1000&&Date.now()/1000<e.ends).map(e=>e.place));const place=(await board.evaluate(()=>CampusPlaces.map(v=>v.name))).find(name=>!occupied.has(name));assert.ok(place);await board.locator('aside select').selectOption(place);
const stamp=Date.now(),starts=Math.floor(stamp/1000)+72000,id=(await http('club',0,'create',{title:'签到投屏联调 '+stamp,place,capacity:4,starts,ends:starts+60,deadline:starts})).id;
await http('club',0,'submit?id='+id,{});await http('admin',0,'approve?id='+id,{});await http('s002',1,'join?id='+id,{});
const now=Math.floor(Date.now()/1000);await http('admin',0,'move?id='+id,{place,capacity:4,starts:now-120,ends:now+3600,deadline:now-120});
const st=await http('club',0,'attendance/status',{id});await http('club',0,'attendance/configure',{id,mode:'public',entrance:'验证入口',register:0,show:st.serverTime,start:st.serverTime,stop:st.serverTime+240,revision:st.revision});
async function page(u,n){
 const p=await browser.newPage();await p.goto(base[n]);await p.waitForFunction(()=>document.querySelector('#app').__vue_app__);
 await p.evaluate(async u=>{const app=document.querySelector('#app').__vue_app__._container._vnode.component.proxy;await app.signed(u);},users[u]);
 await p.waitForFunction(id=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.events.some(e=>Number(e.id)===Number(id)),id);
 await p.evaluate(id=>{const app=document.querySelector('#app').__vue_app__._container._vnode.component.proxy;app.showTicket(app.events.find(e=>Number(e.id)===Number(id)));},id);return p;
}
const baseline=parseInt(await board.locator('.wall-kpis strong').last().innerText());
const g=await page('gate',0),s=await page('s002',1);
await g.getByRole('button',{name:'开启现场投屏'}).click();await g.getByRole('button',{name:'关闭现场投屏'}).click();await g.getByRole('button',{name:'开启现场投屏'}).waitFor();assert.equal(await g.locator('.display img').count(),0);await g.getByRole('button',{name:'开启现场投屏'}).click();const image=g.locator('.display img');await image.waitFor();
const code=await image.evaluate(async img=>{await img.decode();const c=document.createElement('canvas');c.width=img.naturalWidth;c.height=img.naturalHeight;const ctx=c.getContext('2d');ctx.drawImage(img,0,0);const data=ctx.getImageData(0,0,c.width,c.height);return decodeQR(data.data,c.width,c.height).data;});
await s.getByLabel('现场短码').fill(code);
await s.route('**/attendance/verify',async route=>{const upstream=await route.fetch();assert.equal((await upstream.json()).status,'accepted');await route.abort('failed');});
await s.getByRole('button',{name:'确认签到',exact:true}).click();
await s.getByText('网络中断，结果待确认。请重新同步或核对原记录。').waitFor();await s.getByRole('button',{name:'重新同步'}).click();
await s.locator('.result').filter({hasText:'此前已签到'}).waitFor();
assert.equal(await s.getByLabel('现场短码').count(),0);
const output=process.argv[5],paths=require('node:path');if(output)await s.locator('.attendance-dialog').screenshot({path:output.endsWith('.png')?output:paths.join(output,'学生恢复签到回执.png')});
assert.equal((await http('',0,'board')).events.find(e=>e.id===id).arrived,1);
console.log('PASS authorized projection QR decoded from rendered image; authenticated submission on second node');
await board.waitForFunction(target=>parseInt([...document.querySelectorAll('.wall-kpis strong')].at(-1)?.textContent)===target,baseline+1,{timeout:25000});
assert.equal(await board.locator('aside select').inputValue(),place);
if(output&&!output.endsWith('.png'))await board.screenshot({path:require('node:path').join(process.argv[5],'跨节点入账后大屏.png')});
console.log('PASS selected venue public dashboard updates its cumulative attendance by exactly one');
console.log('PASS dropped real committed HTTP response shows uncertainty then original receipt; board count exactly one');

await http('club',0,'end?id='+id,{});
}finally{await browser.close();}
})().catch(e=>{console.error(e.message);process.exitCode=1});


