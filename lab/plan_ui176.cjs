// Only for the synthetic service launched by plan_ui176.py.
const fs=require('node:fs'),assert=require('node:assert/strict'),{chromium}=require('playwright-core')
async function run(){
 const port=Number(process.env.CAMPUS_FIXTURE_PORT)
 const creds=process.env.CAMPUS_UI_ACCOUNTS
 assert.ok(port>1024&&port<65536&&![18080,18081,18082,18088,18880].includes(port))
 assert.match(creds,/[/\\]cm175-[\w-]+[/\\]private-accounts\.json$/)
 const secret=JSON.parse(fs.readFileSync(creds)).s003
 const root='http://127.0.0.1:'+port+'/',out=process.env.OUT||'work/plan176'
 fs.mkdirSync(out,{recursive:true})
 const b=await chromium.launch({...(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'}),args:['--enable-unsafe-swiftshader']})
 try{
  const p=await b.newPage({viewport:{width:1366,height:880}})
  p.setDefaultTimeout(10000)
  const errors=[]
  p.on('pageerror',e=>errors.push(e.name))
  const login=await p.request.post(root+'api/auth/login',{form:{user:'s003',password:secret}})
  assert.ok(login.ok())
  const headers={Authorization:'Bearer '+(await login.json()).token}
  const get=async path=>(await p.request.get(root+path,{headers})).json()
  const state=await get('api/state')
  assert.equal(state.mode,'本机集成')
  const events=state.events
  async function put(revision,ids){
   const response=await p.request.post(root+'personal-plan.jsp',{headers,form:{
    revision:String(revision),ids:ids.join(),versions:ids.map(id=>events.find(e=>e.id===id).revision).join()
   }})
   assert.equal(response.status(),200)
  }
  await put(0,[1,3,4])
  let calls=0,planWrites=0
  p.on('request',r=>{
   if(r.method()!=='POST')return
   if(r.url().endsWith('/student-chat.jsp'))calls++
   if(/\/(personal-plan\.jsp|compat\/personal-plan)$/.test(r.url()))planWrites++
  })
  await p.goto(root+'#/login')
  await p.getByPlaceholder('输入校园账号').fill('s003')
  await p.getByPlaceholder('输入密码',{exact:true}).fill(secret)
  const click=name=>p.getByRole('button',{name,exact:true}).first().click()
  await click('登录')
  await p.waitForURL('**/#/home')
  const pulse=p.locator('.plan-pulse')
  await pulse.getByText(/场需要核对/).waitFor()
  await click('看计划')
  await pulse.getByText(/第 1 版/).waitFor()
  await pulse.screenshot({path:out+'/plan-home.png'})
  await p.setViewportSize({width:320,height:844})
  await p.waitForTimeout(280)
  assert.ok(await pulse.evaluate(el=>el.scrollWidth<=el.clientWidth+1))
  await p.setViewportSize({width:1366,height:880})
  await click('小知帮我重排')
  const panel=p.locator('.itinerary-chat')
  await panel.getByText(/以已保存的第 1 版/).waitFor()
  await panel.getByText(/移出计划/).waitFor()
  await click('展开为完整对话')
  await p.waitForURL('**/#/chat')
  if(process.env.CM_TEST_179==='1'){
   for(const name of ['转场从容','少走路','兴趣优先']){
    await click(name)
    assert.equal(await panel.getByRole('button',{name,exact:true}).getAttribute('aria-pressed'),'true')
   }
   await click('模拟路段关闭')
   await panel.getByText(/未发布路况/).waitFor()
   assert.equal(await panel.locator('button:enabled').filter({hasText:'保存计划'}).count(),0)
   await panel.screenshot({path:out+'/closure.png'})
   await click('恢复路网')
   await panel.getByText('模拟路段关闭').first().waitFor()
   assert.equal(planWrites,0)
   console.log('PASS strategy switching, blocked road cannot persist, restore without writes')
  }
  await p.screenshot({path:out+'/replan.png'})
  await put(1,[3])
  await panel.getByText('保存计划',{exact:true}).click()
  await p.locator('.saved-plan').getByText(events.find(e=>e.id===3).title,{exact:false}).first().waitFor()
  assert.equal(planWrites,0)
  await click('检查并重排')
  await panel.getByText(/第 2 版/).waitFor()
  await panel.getByText('保存计划',{exact:true}).click()
  await click('确认保存计划')
  await p.getByText('个人计划已保存，尚未报名').waitFor()
  assert.equal(planWrites,1)
  const saved=await get('personal-plan.jsp')
  assert.equal(saved.revision,3)
  assert.ok(saved.saved.some(e=>e.id===3))
  assert.deepEqual((await get('api/state')).mine,state.mine)
  assert.equal(calls,0)
  console.log('PASS mobile snapshot, proactive review, compare, stale replacement blocked, explicit save, independent readback, no tickets or model writes')
  if(process.env.CM_TEST_178==='1'){
   let leaked=false
   p.on('request',r=>{if((r.url()+r.postData()).includes('SENSITIVE178'))leaked=true})
   const ask=async s=>{
    await p.getByLabel('给小知发消息',{exact:true}).fill(s)
    await click('发送')
   }
   await ask('明天14:10我从南教楼下课，17:30前必须到体育馆值班，避开台阶，帮我安排摄影活动。')
   const bounds=p.locator('.window-line')
   await bounds.getByText(/14:10/).waitFor()
   await bounds.getByText(/17:30/).waitFor()
   await ask('改为14:30下课')
   await bounds.getByText(/14:30/).waitFor()
   await ask('取消值班约束')
   await bounds.getByText(/17:30/).waitFor({state:'detached'})
   await click('我的日历')
   const dialog=p.locator('.private-calendar')
   const ics=['BEGIN:VCALENDAR','VERSION:2.0','BEGIN:VEVENT','DTSTART:20261215T000000Z','DTEND:20261215T010000Z','SUMMARY:SENSITIVE178','END:VEVENT','END:VCALENDAR'].join('\r\n')
   await dialog.locator('input[type=file]').setInputFiles({name:'sample.ics',mimeType:'text/calendar',buffer:Buffer.from(ics)})
   await click('确认导入')
   await p.getByLabel(/刷新后在本标签页/).check()
   await click('完成核对')
   await p.getByText(/已核对 1 条本机日程/).waitFor()
   await p.reload()
   await p.getByRole('button',{name:/我的日历.*1/}).first().click()
   await click('移除导入的 1 条')
   await click('确认移除')
   await click('完成核对')
   assert.equal(await p.evaluate(()=>sessionStorage.getItem('zx:private-calendar:v1')),null)
   assert.equal(calls,0);assert.equal(planWrites,1);assert.equal(leaked,false)
   console.log('PASS precise edit, clear destination, private calendar confirmation, reload, revoke and no model/plan write')
  }
  await p.goto(root+'#/schedule')
  await p.locator('.student-plan .saved-plan').first().waitFor()
  await p.getByText('日历与计划管理',{exact:true}).click()
  await click('清空计划')
  await put(3,[1])
  await click('确认清空')
  await p.locator('.student-plan [role=alert]').filter({hasText:/未覆盖|已更新/}).first().waitFor()
  await click('重新读取')
  await p.locator('.student-plan .saved-plan').getByText(events.find(e=>e.id===1).title,{exact:true}).waitFor()
  assert.equal((await get('personal-plan.jsp')).revision,4)
  console.log('PASS schedule does not clear a newer remote plan, explicit refresh')
  for(const id of ['wishes','buddies']){
   const done=p.waitForResponse(r=>r.url()===root+id+'.jsp'&&r.request().method()==='GET')
   await p.goto(root+'#/'+id)
   const response=await done
   assert.equal(response.status(),200)
   await response.json()
  }
  console.log('PASS wishes and buddies open their initial data requests')
  await p.goto(root+'#/map')
  await p.waitForTimeout(3300)
  const nav=p.getByRole('navigation',{name:'选择场馆'})
  for(const [name,start,meters] of [['图书馆总馆','南门',750],['田径场','西北门',103]]){
   await nav.getByText(name,{exact:true}).click()
   await click('规划步行路线')
   await p.locator('.geoview .route select').first().selectOption({label:start})
   await p.locator('.geoview polyline').waitFor()
   assert.match(await p.locator('.geoview p[aria-live]').innerText(),new RegExp(meters+' 米'))
   await p.locator('.geoview .place-note').first().waitFor()
   await p.screenshot({path:out+'/walk-'+meters+'.png'})
  }
  await click('清除路线')
  await click('3D 校园')
  await p.locator('.geoview canvas').waitFor()
  await p.waitForTimeout(600)
  await p.screenshot({path:out+'/track3d.png'})
  await click('平面分布')
  await nav.getByText('图书馆东馆',{exact:true}).click()
  await p.getByText(/尚未确认对应建筑/).waitFor()
  assert.equal(await p.getByRole('button',{name:'规划步行路线'}).count(),0)
  for(const width of [320,390,1440]){
   await p.setViewportSize({width,height:860})
   await p.waitForTimeout(280)
   assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
   assert.ok(await p.locator('.map-title h1').evaluate(el=>el.offsetHeight<50))
  }
  assert.deepEqual(errors,[])
  console.log('PASS library and stadium endpoints, track 3D, unverified east library, responsive map')
 }finally{await b.close()}
}
run().catch(e=>{console.error(e.name,String(e.message).slice(0,270));process.exitCode=1})
