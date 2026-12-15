const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('fs')
const base='http://127.0.0.1:18460/',accounts=JSON.parse(fs.readFileSync((process.env.CAMPUS_TEST_DATA||'../isolated160')+'/private-accounts.json'))
;(async()=>{
const b=await chromium.launch({channel:'msedge'})
try{
async function login(role){
 const p=await b.newPage({viewport:{width:390,height:844}})
 p.setDefaultTimeout(8000)
 await p.goto(base+'#/login')
 await p.getByPlaceholder('输入校园账号').fill(role)
 await p.getByPlaceholder('输入密码',{exact:true}).fill(accounts[role])
 await p.getByRole('button',{name:'登录',exact:true}).first().click()
 await p.waitForURL('**/#/home')
 return p
}
async function post(p,path,click){
 const wait=p.waitForResponse(r=>r.url().endsWith('/api/'+path)&&r.request().method()==='POST')
 await click()
 const r=await wait
 console.log(path,r.status());assert.equal(r.status(),200)
 return r.json()
}
const btn=(p,name)=>p.getByRole('button',{name,exact:true}).last()
const id=Number(fs.readFileSync((process.env.CAMPUS_TEST_DATA||'../isolated160')+'/last-test-event'))
const api=async(p,op,fields={})=>p.evaluate(async({op,fields,id})=>{
const r=await fetch('/api/attendance/'+op,{method:'POST',headers:{Authorization:'Bearer '+sessionStorage.getItem('zx-session')},body:new URLSearchParams({id,...fields})})
if(r.status!==200)throw Error('Attendance '+op+' '+r.status)
return r.json()
},{op,fields,id})
const c=await login('club'),u=await login('s001')
const rule=await api(c,'status')
const t=rule.serverTime
await api(c,'configure',{revision:rule.revision,mode:'personal',register:0,show:t,start:t,stop:t+600,entrance:'图书馆总馆入口'})
const g=await login('gate')
await g.goto(base+'#/events?gate=1&id='+id)
await btn(g,'开启现场核验').click()
const consoleUI=g.locator('dialog.gate-console')
const input=consoleUI.locator('input[data-scan-control]')
await input.waitFor()
const ticket=await api(u,'issue',{entrance:'图书馆总馆入口'})
assert(ticket.code)
for(const text of ['本次签到成功','此前已签到']){
 await input.fill(ticket.code)
 await btn(consoleUI,'确认签到').click()
 await consoleUI.locator('.result').filter({hasText:text}).waitFor()
 console.log('PASS',text)
}
assert.equal(await input.inputValue(),'')
await g.screenshot({path:'../receipt160.png'})
const stats=await api(g,'status')
const board=await (await g.request.get(base+'api/board')).json()
assert.equal(stats.entries[0].total,1)
assert.equal(board.events.find(e=>e.id===id).arrived,1)
console.log('PASS board and gate total=1')
}finally{await b.close()}
})()
