// Explicit opt-in. Sends three synthetic planning questions. No booking or plan write.
const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('fs')
const url='http://127.0.0.1:18088/',out='work/agent175'
async function run(){
 assert.equal(process.env.CAMPUS_ALLOW_CLOUD_TEST,'1','Set CAMPUS_ALLOW_CLOUD_TEST=1 for the live DeepSeek test')
 const account=JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS,'utf8')).s001
 fs.mkdirSync(out,{recursive:true})
 const b=await chromium.launch({channel:'msedge'})
 try {
  const p=await b.newPage({viewport:{width:1440,height:960}})
  p.setDefaultTimeout(12000)
  await p.goto(url+'#/login')
  await p.getByPlaceholder('输入校园账号').fill('s001')
  await p.getByPlaceholder('输入密码',{exact:true}).fill(account)
  await p.getByRole('button',{name:'登录',exact:true}).first().click()
  await p.waitForURL('**/#/home')
  await p.goto(url+'#/chat')
  const t=p.locator('.composer textarea:visible').first()
  await t.waitFor()
  const fresh=p.getByRole('button',{name:'新对话',exact:true}).first()
  await fresh.click()
  const consent=p.locator('.cloud-status:visible input').first()
  await consent.waitFor()
  assert.equal(await consent.isChecked(),false)
  const panel=p.locator('.itinerary-chat:visible').first()
  let calls=0,writes=0
  p.on('request',r=>{
   if(r.method()!=='POST')return
   if(/personal-plan|chatJoin|\/join\b|\/submit\b/.test(r.url()))writes++
   if(r.url().endsWith('/student-chat.jsp'))calls++
  })
  async function send(text){await t.fill(text);await t.press('Enter')}
  async function cloud(text,day){
   const done=p.waitForResponse(r=>r.url()===url+'student-chat.jsp'&&r.request().method()==='POST',{timeout:27000})
   await send(text)
   const resp=await done
   const form=new URLSearchParams(resp.request().postData())
   assert.equal(form.get('action'),'journey')
   assert.equal(form.get('q'),text)
   assert.equal(resp.status(),200)
   const data=await resp.json()
   console.log('Cloud',data.provider,data.model,data.day,data.gap)
   assert.equal(data.provider,'deepseek')
   assert.equal(data.day,day)
   await panel.getByText(new RegExp(day==='all'?'未来七天 ·':'明天 ·')).waitFor()
   assert.match(await panel.innerText(),/间隔 15 分钟/)
   return form.get('thread')
  }
  await send('未来七天帮我排行程')
  await panel.waitFor()
  assert.match(await panel.innerText(),/规则筛选/)
  assert.equal(calls,0)
  await panel.getByText('收起建议').click()
  await consent.check()
  const thread=await cloud('未来七天帮我排行程，场次之间留15分钟','all')
  const tabs=panel.locator('.route-options button')
  const n=await tabs.count()
  console.log('Plans',n)
  if(n>1){
   await send('换成第二个方案')
   await p.waitForFunction(()=>document.querySelectorAll('.itinerary-chat .route-options button')[1]?.getAttribute('aria-pressed')==='true')
  }
  if(n){
   await panel.getByText('锁定这场',{exact:true}).first().click()
   await panel.getByText('解除全部锁定').click()
   await panel.getByText('保存计划',{exact:true}).click()
   await p.getByRole('button',{name:'取消',exact:true}).last().click()
  }
  await p.locator('.el-message-box:visible').waitFor({state:'hidden'})
  await p.waitForTimeout(400)
  await p.screenshot({path:out+'/desktop.png'})
  assert.ok(thread)
  assert.equal(await cloud('换成明天','tomorrow'),thread)
  await p.setViewportSize({width:390,height:844})
  await send('周五下午有课')
  await panel.getByText(/周五下午忙碌/).waitFor()
  assert.equal(await panel.evaluate(el=>el.scrollWidth<=el.clientWidth+1),true)
  for(const width of [320,390]){
   await p.setViewportSize({width,height:844})
   await p.waitForTimeout(320)
   await p.locator('.assistant-heading').scrollIntoViewIfNeeded()
   assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
   assert.ok(await p.locator('.assistant-heading h1').evaluate(el=>el.offsetHeight<45))
   await p.screenshot({path:out+'/mobile'+width+'.png'})
  }
  assert.equal(await cloud('改为未来七天','all'),thread)
  await panel.getByText(/周五下午忙碌/).waitFor()
  assert.equal(calls,3)
  assert.equal(writes,0)
  console.log('PASS rules, consent, three turns, manual busy slot, mobile width, zero business writes')
 }finally{await b.close()}
}
run().catch(e=>{console.error(e.name,String(e.message).slice(0,300));process.exitCode=1})
