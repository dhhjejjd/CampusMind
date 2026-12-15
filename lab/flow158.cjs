const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('fs')
;(async()=>{
const b=await chromium.launch({channel:'msedge'})
try{
const p=await b.newPage(),url='http://127.0.0.1:18088/'
p.setDefaultTimeout(13000)
await p.goto(url+'#/login')
await p.getByPlaceholder('输入校园账号').fill('s001')
await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS)).s001)
await p.getByRole('button',{name:'登录',exact:true}).first().click()
await p.waitForURL('**/#/home')

let writes=0
p.on('request',r=>{if(/api\/(confirm|join|cancel|book)(\?|$)/.test(r.url())&&r.method()==='POST')writes++})
await p.setViewportSize({width:390,height:844})
for(const [ix,key] of ['booked','waiting','in'].entries()){
 await p.goto(url+'#/profile')
 await p.locator('.activity-summary button').nth(ix).click()
 await p.waitForURL('**/events?wallet=1&pocket='+key)
 const tab=p.locator('.pocket-tabs [aria-pressed=true]')
 console.log('tab',await tab.innerText())
 assert((await tab.innerText()).includes(['已报名','候补中','已签到'][ix]))
}
await p.locator('.pocket-tabs button').first().click()
assert(!/QA-[a-f0-9]{32}/.test(await p.locator('.stubs').innerText()))
await p.locator('.pass-tail').filter({hasText:'处理邀请'}).first().click()
for(const name of ['确认递补席位','报名参加']){
 if(name==='报名参加')await p.goto(url+'#/events?id=40')
 const btn=p.locator('.primary-ticket-actions').getByText(name,{exact:true})
 await btn.waitFor();await p.waitForTimeout(450)
 for(const fraction of [0,1]){
  await p.locator('.personal-detail .el-drawer__body').evaluate((el,f)=>el.scrollTop=el.scrollHeight*f,fraction)
  await btn.click({timeout:3000})
  const dialog=p.locator('.el-message-box:visible')
  await dialog.waitFor()
  console.log(name,fraction,'dialog')
  await p.keyboard.press('Escape')
  await dialog.waitFor({state:'hidden'})
 }
 await p.keyboard.press('Escape')
 await p.waitForTimeout(500)
}
assert.equal(writes,0)
console.log('PASS no writes')
}finally{await b.close()}
})()
