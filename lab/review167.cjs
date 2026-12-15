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
return {p,post,read}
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
const t=p.locator('.composer textarea:visible').first()
await t.waitFor();await p.waitForTimeout(650)
await p.getByRole('button',{name:'新对话',exact:true}).first().click()
await p.locator('.cloud-status:visible input').first().check()
const question=command==='提交审核'?'麻烦把 #'+id+' 这份活动申请送到校方审核。':'请把 #'+id+' 的活动申请批准并发布。'
const api=url+'api/agent/chat/stream'
const headers={Authorization:'Bearer '+await p.evaluate(()=>sessionStorage.getItem('zx-session'))}
const done=p.waitForResponse(r=>r.url()===api&&r.request().method()==='POST',{timeout:20000})
await t.fill(question);await t.press('Enter')
const resp=await done
const thread=new URLSearchParams(resp.request().postData()).get('thread')
clean.push(async()=>{const list=(await (await p.request.get(api,{headers})).json()).threads
const h=list.find(x=>x.id===thread&&x.title===question)
if(h)assert((await p.request.post(api,{headers,form:{action:'deleteThread',thread,stamp:String(h.updated_at),revision:String(h.revision),confirmed:'yes'}})).ok())})
const result=JSON.parse((await resp.text()).trim().split('\n').at(-1)).data
assert.equal(result.facts[0].reviewPlan?.target,'#'+id)
console.log(result.model_name,result.facts[0].reviewPlan.action)
await p.locator('.review-link button').last().click()
const panel=p.locator('.review-task:visible')
await panel.locator('.task-options button').filter({hasText:run}).click()
await panel.locator('h3').waitFor()
await panel.getByText('查看申请详情 →').click()
await p.waitForURL('**/#/events?id='+id)
await p.goto(url+'#/chat')
await p.reload()
await p.locator('.review-link button').last().click()
await panel.locator('.resume').waitFor()
assert((await panel.locator('.resume').innerText()).includes(run))
assert.equal(await panel.locator('h3').count(),0)
await panel.locator('.task-options button').filter({hasText:run}).click()
await panel.locator('h3').waitFor()
console.log('resumed after route change and refresh')
return panel
}
try{
admin=await login('admin')
const club=await login('club')
const starts=Math.floor(Date.now()/1000)+86400*60
const exp=await club.post('create',{title:run+'-expiry',place:'讲堂群',starts:starts+7200,ends:starts+9000,deadline:Math.floor(Date.now()/1000)+6,capacity:8})
assert(exp.ok());id=(await exp.json()).id
const baseline=await club.read()
const pre=await club.post('auth/prepareReview',{id,action:'submit',revision:baseline.revision})
assert(pre.ok())
const short=await pre.json()
assert(short.expires-short.issued<=6)
await new Promise(resolve=>setTimeout(resolve,6500))
assert(!(await club.post('submit',{id,revision:baseline.revision,intent:short.code})).ok())
assert.equal((await club.read()).phase,'draft')
console.log('deadline clamp and expiry passed')
const race=await club.post('create',{title:run+'-parallel',place:'讲堂群',starts:starts+14400,ends:starts+16000,deadline:starts+10000,capacity:8})
assert(race.ok());id=(await race.json()).id
const base=await club.read()
const token=await club.post('auth/prepareReview',{id,action:'submit',revision:base.revision})
assert(token.ok())
const data={id,revision:base.revision,intent:(await token.json()).code}
const replies=await Promise.all([club.post('submit',data),club.post('submit',data)])
assert.equal(replies.filter(x=>x.ok()).length,1)
assert.equal((await club.read()).revision,base.revision+1)
console.log('two concurrent submissions, one commit')
const r=await club.post('create',{title:run+'-review',place:'讲堂群',starts,ends:starts+1800,deadline:starts-600,capacity:8})
assert(r.ok(),'create '+r.status());id=(await r.json()).id
const initial=await club.read()
assert.equal(initial.phase,'draft')
const req={id,action:'submit',revision:initial.revision}
const deny=await admin.post('auth/prepareReview',req)
assert([400,403].includes(deny.status()),'denied '+deny.status())
assert(!(await club.post('auth/prepareReview',{...req,revision:initial.revision-1})).ok())
const prepare=async()=>{const r=await club.post('auth/prepareReview',req);assert(r.ok(),'prepare '+r.status());return (await r.json()).code}
const send=intent=>club.post('submit',{id,revision:req.revision,intent})
const old=await prepare()
const newer=await prepare()
assert(!(await send(old)).ok())
await club.post('auth/discardReview',{intent:newer})
assert(!(await send(newer)).ok())
console.log('role, stale version, supersession and cancellation passed')
const form=await open(club,'提交审核')
assert.equal((await club.read()).phase,'draft')
const [response]=await Promise.all([club.p.waitForResponse(r=>r.url().endsWith('/api/submit')),form.getByText('确认提交审核',{exact:true}).click()])
assert(response.ok(),'submit '+response.status())
await form.locator('[role=status]').waitFor()
assert((await form.innerText()).includes('已核对'))
assert(!(await send(new URLSearchParams(response.request().postData()).get('intent'))).ok())
const pending=await admin.read()
assert.equal(pending.phase,'pending')
assert.equal(pending.revision,initial.revision+1)
console.log('club preview → submitted → admin pending, replay refused')
const app=await open(admin,'批准发布')
const [approved]=await Promise.all([admin.p.waitForResponse(r=>r.url().endsWith('/api/approve')),app.getByText('确认批准发布',{exact:true}).click()])
assert(approved.ok(),'approve '+approved.status())
await app.locator('[role=status]').waitFor()
assert((await app.innerText()).includes('已核对'))
const final=await club.read()
assert.equal(final.phase,'live')
assert.equal(final.revision,initial.revision+2)
console.log('approval → live verified, revision +2')
}finally{
try{if(id){assert((await admin.post('cleanup',{run})).ok());assert(!(await admin.read()));console.log('fixture removed');for(const clear of clean)await clear()}}finally{await b.close()}
}
})().catch(e=>{console.log(e.message.split('\n').slice(0,4).join(' ').slice(0,220));process.exitCode=1})
