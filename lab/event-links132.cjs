const {chromium}=require('playwright-core'),fs=require('fs'),assert=require('node:assert/strict')
const url=process.env.CAMPUS_UI_URL,accounts=JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS)),out=process.env.OUT
;(async()=>{
const b=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER})
let errors=[]
try{
for(const user of ['s001','club','admin']){
const p=await b.newPage({viewport:{width:1366,height:850}})
p.setDefaultTimeout(7000)
p.on('pageerror',e=>errors.push(e.message))
p.on('response',r=>{if(r.status()>=400)errors.push([user,new URL(r.url()).pathname,r.status()])})
const click=name=>p.getByRole('button',{name,exact:true}).first().click()
await p.goto(url)
await p.getByPlaceholder('输入校园账号').fill(user)
await p.getByPlaceholder('输入密码',{exact:true}).fill(accounts[user])
await click('登录');await p.waitForURL('**/#/home')
const id=await p.evaluate(async u=>(await (await fetch('/api/state',{headers:{Authorization:'Bearer '+sessionStorage.getItem('zx-session')}})).json()).events.find(e=>e.phase==='live'&&(u!=='club'||e.owner===u))?.id,user)
assert(id)
await p.goto(url+'/classic.html#event/'+id)
await p.waitForURL('**/#/events?id='+id)
await p.locator('.event-services').waitFor()
const open=async n=>{await click(n);await p.waitForTimeout(500)}
if(user!=='club'){
 await open(user==='admin'?'处理反馈':'申请帮助')
 await p.locator('dialog[open]').first().waitFor()
 await click('返回活动')
}
if(user!=='s001'){
 for(const label of ['筹备方案','现场名单与复盘']){
  await open(label)
  await p.locator('dialog[open]').first().waitFor()
  await click('返回活动')
 }
 await open('岗位安排')
}
await open('议题征集与排期');await open('现场问答与投票')
console.log(user,id,'errors',errors,'alerts',await p.locator('.event-services [role=alert]').allInnerTexts())
await p.screenshot({path:out+'/event-'+user+'.png'})
await p.goto(url+'/classic.html')
await p.waitForURL('**/#/apps')
await p.getByRole('heading',{name:'全部应用',exact:true}).waitFor();await p.keyboard.press('Control+k')
await p.getByPlaceholder('搜索活动、场馆、私有文档或功能').fill('校园指南')
await p.keyboard.press('Enter')
await p.waitForURL('**/#/guides')
await p.close()
}
assert.deepEqual(errors,[])
console.log('PASS event deep links, service dialogs, roster, forum, live, Ctrl K')
}finally{await b.close()}
})()