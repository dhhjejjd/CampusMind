const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('fs')
const url='http://127.0.0.1:18088/',run='QA-'+require('crypto').randomUUID().replaceAll('-','')
;(async()=>{
const b=await chromium.launch({channel:'msedge'})
let admin,id;const clean=[]
async function login(role){
const p=await b.newPage({viewport:{width:390,height:844}})
p.setDefaultTimeout(8500)
await p.goto(url+'#/login')
await p.getByPlaceholder('输入校园账号').fill(role)
await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS))[role])
await p.getByRole('button',{name:'登录',exact:true}).first().click()
await p.waitForURL('**/#/home')
const headers={Authorization:'Bearer '+await p.evaluate(()=>sessionStorage.getItem('zx-session'))}
const post=(path,form)=>p.request.post(url+'api/'+path,{headers,form})
const read=async()=> (await (await p.request.get(url+'api/state',{headers})).json()).events.find(e=>e.id===id)
const history=()=>p.request.get(url+'api/auth/reviewHistory',{headers})
return {p,post,read,history}
}
async function open(user,command){
const {p}=user
// The staging fixture is hidden by public_catalog. Opt it in only in this browser.
await p.route('**/api/state',async route=>{
 const r=await route.fetch(),json=await r.json()
 for(const e of json.events)if(e.id===id&&e.title.startsWith(run+'-'))e.public_catalog=1
 await route.fulfill({response:r,json})
})
await p.goto(url+'#/chat')
await p.reload()
await p.getByRole('button',{name:'草稿送审',exact:true}).click()
const panel=p.locator('.review-task:visible')
await panel.locator('.resume').filter({hasText:run}).waitFor()
return panel
}
try{
admin=await login('admin')
const a=await login('club'),other=await login('club2'),student=await login('s001')
const starts=Math.floor(Date.now()/1000)+86400*70
const r=await a.post('create',{title:run+'-resume',place:'讲堂群',starts,ends:starts+1800,deadline:Math.floor(Date.now()/1000)+7200,capacity:8})
assert(r.ok());id=(await r.json()).id
const initial=await a.read()
const pre=await a.post('auth/prepareReview',{action:'submit',id,revision:initial.revision})
assert(pre.ok())
const b2=await login('club')
const lookup=async user=>(await (await user.history()).json()).find(x=>x.id===id)
const row=await lookup(b2)
assert(row)
assert.deepEqual(Object.keys(row).sort(),['checked_revision','expires','id'])
assert.equal(await lookup(other),undefined)
assert.equal(await lookup(admin),undefined)
assert.equal((await student.history()).status(),403)
const forget={id,revision:row.checked_revision,expires:row.expires}
assert(!(await other.post('auth/forgetReview',forget)).ok())
assert(!(await a.post('auth/forgetReview',{...forget,expires:row.expires-1})).ok())
console.log('account isolation, fields, stale removal passed')
const panel=await open(b2)
const rec=panel.locator('.resume').filter({hasText:run})
assert((await rec.innerText()).includes('距报名截止'))
assert.equal(await panel.locator('h3').count(),0)
const ready=await pre.json()
const submit=await a.post('submit',{id,revision:initial.revision,intent:ready.code})
assert(submit.ok())
await panel.getByText('刷新进度',{exact:true}).click()
await rec.getByText(/待审核/).waitFor()
assert((await rec.innerText()).includes('已更新'))
await rec.getByText('移除记录').click()
await rec.waitFor({state:'detached'})
assert.equal(await lookup(a),undefined)
assert.equal((await a.read()).phase,'pending')
console.log('two browser contexts: deadline reminder, draft → pending, remove synced, state intact')
}finally{
try{if(id){assert((await admin.post('cleanup',{run})).ok());assert(!(await admin.read()));console.log('fixture removed');for(const clear of clean)await clear()}}finally{await b.close()}
}
})().catch(e=>{console.log(e.message.split('\n').slice(0,4).join(' ').slice(0,220));process.exitCode=1})
