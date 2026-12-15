const {chromium}=require('playwright-core'),fs=require('node:fs'),assert=require('node:assert/strict');
(async()=>{
const pw=JSON.parse(fs.readFileSync(process.argv[2],'utf8')),url='http://127.0.0.1:'+process.argv[3];
const b=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
try{
const ctx=await b.newContext({viewport:{width:390,height:844}}),p=await ctx.newPage();let issued=0;
p.on('response',r=>{if(r.url().endsWith('/attendance/issue'))issued++;});
await p.goto(url);await p.waitForFunction(()=>window.campusAttendance&&document.querySelector('#app').__vue_app__);
async function api(s,op,data){const r=await ctx.request.post(url+'/api/'+op,{headers:s?{Authorization:'Bearer '+s}:{},form:data});assert.ok(r.ok(),op);return r.json();}
const club=(await api(null,'auth/login',{user:'club',password:pw.club})).token;
const student=await api(null,'auth/login',{user:'s002',password:pw.s002});
const state=await (await ctx.request.get(url+'/api/state',{headers:{Authorization:'Bearer '+student.token}})).json();
if(!state.mine.some(t=>t.event_id===1))await api(student.token,'join?id=1',{});
const rule=await api(club,'attendance/status',{id:1}),t=rule.serverTime;
await api(club,'attendance/configure',{id:1,revision:rule.revision,mode:'personal',entrance:'West',register:0,show:t,start:t,stop:t+300});
await p.evaluate(async s=>{const app=document.querySelector('#app').__vue_app__._container._vnode.component.proxy;await app.signed(s);},student);
assert.equal(issued,0);console.log('PASS signed-in initial page does not prefetch credentials');
await p.evaluate(()=>{const app=document.querySelector('#app').__vue_app__._container._vnode.component.proxy;app.showTicket(app.events.find(e=>e.id===1));});
await p.locator('.display img').waitFor();
await ctx.setOffline(true);await p.waitForFunction(()=>!document.querySelector('.display img'));
await p.waitForTimeout(31000);assert.equal(await p.locator('.display img').count(),0);
console.log('PASS offline across a full period, no replacement code');
let interrupted=false;
await p.route('**/api/attendance/status',async route=>{
 if(!interrupted){interrupted=true;await route.abort('connectionfailed');return;}
 await route.continue();
});
await ctx.setOffline(false);
await p.locator('.display img').waitFor();assert.ok(interrupted);
console.log('PASS first reconnect request dropped, a new server-issued image recovered automatically');
const before=issued;
await p.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,value:true});document.dispatchEvent(new Event('visibilitychange'));});
await p.waitForTimeout(31000);assert.equal(issued,before);
await p.evaluate(()=>{delete document.hidden;const real=Date.now;Date.now=()=>real()+86400000;document.dispatchEvent(new Event('visibilitychange'));});
await p.locator('.display img').waitFor();assert.ok(issued>before);
console.log('PASS simulated hidden lifecycle for 31s, fresh response before reveal; clock a day fast');
}finally{await b.close();}
})().catch(e=>{console.error(e.message);process.exitCode=1});
