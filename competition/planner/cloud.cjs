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
try{
for(const [role,question] of [['club','请不要提交草稿，只回复收到。'],['admin','批准发布的流程是什么？只用一句话解释。']]){
const {p}=await login(role)
await p.goto(url+'#/chat')
const t=p.locator('.composer textarea:visible').first()
await t.waitFor();await p.waitForTimeout(600)
let writes=0
p.on('request',r=>{if(/api\/(submit|approve|auth\/prepareReview)$/.test(r.url()))writes++})
await p.getByRole('button',{name:'新对话',exact:true}).first().click()
await p.locator('.cloud-status:visible input').first().check()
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

assert(result.reply&&result.facts[0].workSnapshot&&!result.facts[0].reviewPlan)
assert.equal(writes,0)
assert.equal(await p.locator('.review-link').count(),0)
console.log(role,result.model_name,'no plan, no writes')
}
}finally{try{for(const clear of clean)await clear()}finally{await b.close()}}
})().catch(e=>{console.log(e.message.split('\n').slice(0,4).join(' ').slice(0,220));process.exitCode=1})

