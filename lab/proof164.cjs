const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('fs')
;(async()=>{
const b=await chromium.launch({channel:'msedge'})
try{
let previous;for(const role of (process.argv.length>2?process.argv.slice(2):['club','gate','admin','operations','reviewer'])){try{const p=await b.newPage(),url='http://127.0.0.1:18088/'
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
const cfg=({club:['草稿','draft','我的申请'],gate:['当前可核验场次','active','现场核验'],admin:['待审核','pending','待我审批'],operations:['主库连接','','/ops'],reviewer:['近24小时审计记录数','','/audit']})[role]
const result=p.waitForResponse(r=>r.url().includes(path)&&r.request().method()==='POST',{timeout:45000})
await t.fill('请只回答'+cfg[0]+'的数值或状态。');await t.press('Enter')
const resp=await result
const id=new URLSearchParams(resp.request().postData()).get('thread')
const api=url+path
try{
const done=JSON.parse((await resp.text()).trim().split('\n').at(-1)).data
const snapshot=done.facts[0].workSnapshot
assert(snapshot.核对时间&&snapshot[cfg[0]]!==undefined)
const panel=p.locator('.work-proof').last()
await panel.waitFor()
await p.setViewportSize({width:390,height:844})
await p.reload()
await panel.waitFor()
assert((await panel.innerText()).includes(snapshot.核对时间))
const link=cfg[1]?panel.locator('a').filter({hasText:cfg[0]}):panel.locator('a').last()
await link.click()
await p.waitForURL(u=>cfg[1]?u.hash.includes('status='+cfg[1]):u.hash.includes(cfg[2]))
if(cfg[1]){
await p.getByRole('heading',{name:cfg[2],exact:true}).first().waitFor()
await p.waitForTimeout(850)
const n=await p.locator('.compact-events:visible > button').count()
console.log(role,done.model_name,done.reply.slice(0,36),snapshot[cfg[0]],'visible',n)
assert.equal(n,Math.min(10,Number(snapshot[cfg[0]])))
}else console.log(role,done.model_name,done.reply.slice(0,36),snapshot[cfg[0]],cfg[2])
}finally{
const h=(await (await p.request.get(api,{headers})).json()).threads.find(x=>x.id===id)
if(h&&h.revision===1)assert((await p.request.post(api,{headers,form:{action:'deleteThread',thread:id,stamp:String(h.updated_at),revision:'1',confirmed:'yes'}})).ok())
}
await p.close()
}catch(e){console.log(role,e.message.slice(0,155));process.exitCode=1}}
}finally{await b.close()}
})()
