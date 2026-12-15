const {chromium}=require('playwright-core');
const fs=require('node:fs'),assert=require('node:assert/strict');
(async()=>{
const pw=JSON.parse(fs.readFileSync(process.argv[2],'utf8')),url='http://127.0.0.1:'+process.argv[3];
const b=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
try{
const ctx=await b.newContext(),p=await ctx.newPage();
await p.goto(url);await p.waitForFunction(()=>window.campusAttendance&&document.querySelector('#app').__vue_app__);
async function api(s,op,data){const r=await ctx.request.post(url+'/api/'+op,{headers:s?{Authorization:'Bearer '+s}:{},form:data});assert.ok(r.ok(),op+' '+r.status());return r.json();}
const club=(await api(null,'auth/login',{user:'club',password:pw.club})).token;
const student=await api(null,'auth/login',{user:'s002',password:pw.s002});
const status=await api(club,'attendance/status',{id:4}),now=status.serverTime;
await api(club,'attendance/configure',{id:4,mode:'personal',entrance:'North',revision:status.revision,register:0,show:now+5,start:now+5,stop:now+300});
await p.evaluate(async s=>{const app=document.querySelector('#app').__vue_app__._container._vnode.component.proxy;await app.signed(s);app.showTicket(app.events.find(e=>e.id===4));},student);
await p.locator('.attendance-dialog .result').filter({hasText:'允许亮码时间'}).waitFor();
await p.locator('.display img').waitFor({timeout:12000});console.log('PASS browser waits then displays on same document');
await ctx.setOffline(true);await p.waitForFunction(()=>!document.querySelector('.display img'));console.log('PASS browser masks credential offline');
await ctx.setOffline(false);await p.locator('.display img').waitFor();console.log('PASS reconnect synchronizes and reissues');
await p.evaluate(()=>{const real=Date.now;Date.now=()=>real()-86400000});await p.locator('.retry').click();await p.locator('.display img').waitFor();console.log('PASS display works with client clock a day slow');
let release,started;const ready=new Promise(r=>started=r),hold=new Promise(r=>release=r);
await p.route('**/api/attendance/issue',async route=>{const resp=await route.fetch();started();await hold;await route.fulfill({response:resp}).catch(()=>{});});
await p.locator('.retry').click();await ready;
await p.evaluate(()=>{const app=document.querySelector('#app').__vue_app__._container._vnode.component.proxy;app.showTicket(app.events.find(e=>e.id===3));});
release();await p.waitForFunction(()=>document.querySelector('.attendance-dialog .result')?.textContent.includes('此前已签到'));
assert.equal(await p.locator('.display img').count(),0);console.log('PASS delayed A response cannot paint B');
await p.locator('.exit').click();assert.equal(await p.locator('.attendance-dialog').count(),0);console.log('PASS modal teardown');
}finally{await b.close();}
})().catch(e=>{console.error(e.message);process.exitCode=1});
