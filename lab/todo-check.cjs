const {chromium}=require('playwright-core'),fs=require('fs'),assert=require('node:assert/strict')
;(async()=>{
const b=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER})
try{
const p=await b.newPage({viewport:{width:1366,height:850}})
p.setDefaultTimeout(9000)
const click=name=>p.getByRole('button',{name,exact:true}).first().click()
await p.goto(process.env.CAMPUS_UI_URL)
await p.getByPlaceholder('输入校园账号').fill('s001')
await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS)).s001)
await click('登录')
await p.locator('.week').waitFor()
const url=process.env.CAMPUS_UI_URL
const peer=await b.newPage()
await peer.goto(url)
await peer.getByPlaceholder('输入校园账号').fill('s002')
await peer.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS)).s002)
await peer.getByRole('button',{name:'登录',exact:true}).click()
await peer.locator('.week').waitFor()
const call=(page,payload)=>page.evaluate(async payload=>{
 const r=await fetch('/todo.jsp',{method:payload?'POST':'GET',headers:{Authorization:'Bearer '+sessionStorage.getItem('zx-session')},body:payload?new URLSearchParams(payload):null})
 return {code:r.status,data:await r.json()}
},payload)
const id=require('crypto').randomUUID(),due=(await call(p)).data.now+3600
const create={op:'create',title:'隔离验证',due,id}
const out=await Promise.all([call(p,create),call(p,create)])
assert(out.every(v=>v.code===200))
assert.equal((await call(p)).data.tasks.filter(t=>t.task_id===id).length,1)
assert(!(await call(peer)).data.tasks.some(t=>t.task_id===id))
const op={op:'done',id,revision:1}
assert.equal((await call(peer,op)).code,409)
assert.equal((await call(p,op)).code,200)
assert.equal((await call(p,op)).code,409)
console.log('PASS concurrent duplicate, other account hidden, cross-user edit denied, stale update denied')
}finally{await b.close()}
})()
