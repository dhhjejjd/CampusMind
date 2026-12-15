const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('fs')
;(async()=>{
const b=await chromium.launch({channel:'msedge'})
try{
let previous;for(const role of (process.argv.length>2?process.argv.slice(2):['club','gate','admin','operations','reviewer','s001'])){try{const p=await b.newPage(),url='http://127.0.0.1:18088/'
p.setDefaultTimeout(13000)
await p.goto(url+'#/login')
await p.getByPlaceholder('输入校园账号').fill(role)
await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS))[role])
await p.getByRole('button',{name:'登录',exact:true}).first().click()
await p.waitForURL('**/#/home')
await p.goto(url+'#/chat')
const path=role==='s001'?'student-chat.jsp':'api/agent/chat/stream'
const ck=p.locator('.cloud-status:visible input[type=checkbox]').first()
await ck.waitFor({state:'attached'})
await p.getByRole('button',{name:'新对话',exact:true}).first().click()
await ck.check()
const t=p.locator('.composer textarea:visible').first()
const headers={Authorization:'Bearer '+await p.evaluate(()=>sessionStorage.getItem('zx-session'))}
if(previous)assert.equal((await p.request.get(url+path+'?thread='+previous,{headers})).status(),404)
let n=0
for(const input of ['本次校园活动代号为海星蓝，请仅回复代号。','刚才提到的代号是什么？只回复代号。',({club:'我有多少草稿？',admin:'目前待审核多少场？',gate:'目前可核验多少场？',operations:'主库连接是否可用？',reviewer:'近24小时审计记录数是多少？',s001:'用该代号拟一句校园活动标语。'})[role]+'只答一句。']){
const result=p.waitForResponse(r=>r.url().includes(path)&&r.request().method()==='POST',{timeout:45000})
await t.fill(input); await t.press('Enter')
const r=await result
const data=new URLSearchParams(r.request().postData())
previous=data.get('thread')
const frames=(await Promise.race([r.text(),new Promise((_,reject)=>setTimeout(()=>reject(Error('stream timeout')),90000).unref())])).trim().split('\n').map(x=>JSON.parse(x))
const turn=frames.find(x=>x.type==='done')?.data
console.log(role,++n,r.status(),frames.map(f=>f.type).filter(x=>x!=='delta').slice(-4),turn?.model_name,turn?.reply?.slice(0,60),frames.at(-1)?.type==='error'?frames.at(-1).data:'')
assert(turn&&frames.some(x=>x.type==='delta')&&turn.model_name.includes('deepseek'))
if(n<3)assert(turn.reply.includes('海星蓝'))
await p.waitForTimeout(550)
if(n===1&&role!=='s001'){
data.delete('cloudConsent');data.set('requestId',require('crypto').randomUUID());data.set('revision','1')
assert.equal((await p.request.post(url+path,{headers,form:Object.fromEntries(data)})).status(),403);assert.equal((await p.request.get(url+'student-chat.jsp',{headers})).status(),403)
}
}
await p.reload()
await p.locator('article .reply').nth(2).waitFor()
assert(!(await ck.isChecked()))
console.log(role,'restored')
await p.close()
}catch(e){console.log(role,'ERR',e.message.slice(0,130));process.exitCode=1}}
}finally{await b.close()}
})()
