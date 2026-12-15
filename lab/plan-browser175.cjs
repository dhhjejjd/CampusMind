// Companion of plan_save175.py --isolated --browser only. The fixture is disposable.
const fs=require('fs'),assert=require('node:assert/strict'),{chromium}=require('playwright-core')
async function run(){
 const port=Number(process.env.CAMPUS_FIXTURE_PORT)
 assert.ok(port>1024&&port<65536&&![18080,18081,18082,18088,18880].includes(port))
 const path=process.env.CAMPUS_UI_ACCOUNTS
 assert.ok(/[/\\]cm175-[\w-]+[/\\]private-accounts\.json$/.test(path))
 const url='http://127.0.0.1:'+port+'/'
 const browser=await chromium.launch({channel:'msedge'})
 try{
  const page=await browser.newPage({viewport:{width:1366,height:850}})
  page.setDefaultTimeout(10000)
  await page.goto(url+'#/login')
  await page.getByPlaceholder('输入校园账号').fill('s003')
  await page.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(path)).s003)
  const click=name=>page.getByRole('button',{name,exact:true}).first().click()
  await click('登录')
  await page.waitForURL('**/#/home')
  const headers={Authorization:'Bearer '+await page.evaluate(()=>sessionStorage.getItem('zx-session'))}
  const get=async key=>(await page.request.get(url+key,{headers})).json()
  const snapshot=async()=>{
   const state=await get('api/state')
   assert.equal(state.mode,'本机集成')
   return [state.mine.map(t=>[t.event_id,t.state,t.ticket_id]).sort(),state.events.map(e=>[e.id,e.booked,e.waiting,e.offered,e.arrived]).sort()]
  }
  const initial=await snapshot()
  const pathPlan='compat/personal-plan'
  const old=await get(pathPlan)
  assert.equal(old.saved.length,0)
  await page.goto(url+'#/chat')
  await click('新对话')
  const ask=async text=>{const t=page.locator('.composer textarea:visible').first();await t.fill(text);await click('发送')}
  await ask('明天下午想运动，两场之间留半小时')
  await page.getByText('明天 · 下午 · 运动 · 间隔 30 分钟').waitFor()
  await ask('换成今天')
  await page.getByText('今天 · 下午 · 运动 · 间隔 30 分钟').waitFor()
  await click('不限时段')
  await click('不限主题')
  await click('未来七天')
  const pick=page.locator('.itinerary-chat .pick').first()
  await pick.waitFor()
  await click('换掉这场')
  await click('恢复已排除活动')
  const title=await pick.locator('h3').innerText()
  const total=await page.locator('.itinerary-chat .pick').count()
  await click('保存计划')
  const sent=page.waitForResponse(r=>r.url()===url+pathPlan&&r.request().method()==='POST')
  await click('确认保存计划')
  const response=await sent
  assert.equal(response.status(),200)
  const payload=new URLSearchParams(response.request().postData())
  assert.equal(payload.get('versions').split(',').length,total)
  await page.getByText('个人计划已保存，尚未报名').waitFor()
  const current=await get(pathPlan)
  assert.equal(current.revision,old.revision+1)
  assert.equal(current.saved.length,total)
  assert.equal(current.saved[0].title,title)
  assert.deepEqual(await snapshot(),initial)
  await page.reload()
  await click('新对话')
  await ask('查看个人计划')
  await page.locator('.saved-plan').getByText(title,{exact:false}).first().waitFor()
  console.log('PASS browser constraints, confirmed save, version list, reload, saved plan and ticket counts')
  await ask('未来七天帮我排行程')
  await pick.waitFor()
  await ask('只报名第一场')
  await click('暂不报名')
  await page.getByText(/已放弃申请/).first().waitFor()
  assert.deepEqual(await snapshot(),initial)
  assert.deepEqual(await get(pathPlan),current)
  console.log('PASS first-item registration preview dismissed, unchanged plan and tickets')
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e.name,String(e.message).slice(0,240));process.exitCode=1})
