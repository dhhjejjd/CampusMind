// Only called with the temporary Tomcat + H2 created by rehearsal187.py.
const {chromium}=require('playwright-core'), fs=require('node:fs'), assert=require('node:assert/strict')
async function main(){
 const port=Number(process.env.CAMPUS_FIXTURE_PORT),vault=process.env.CAMPUS_UI_ACCOUNTS
 assert.ok(port>1024&&port<65536&&![18080,18081,18082,18088,18880].includes(port))
 assert.match(vault,/[/\\]cm175-[\w-]+[/\\]private-accounts\.json$/)
 const origin='http://127.0.0.1:'+port,out=process.env.OUT||'work/rehearsal187'
 fs.mkdirSync(out,{recursive:true})
 const b=await chromium.launch(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})
 const p=await b.newPage({serviceWorkers:'block',viewport:{width:1366,height:910}})
 p.setDefaultTimeout(12500)
 const button=(name)=>p.getByRole('button',{name,exact:true})
 const click=(name)=>button(name).click()
 const shot=name=>p.screenshot({path:out+'/'+name+'.png'})
 const writes=[],errors=[]
 try{
  await p.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort())
  p.on('pageerror',e=>errors.push(e.name))
  p.on('request',r=>{if(r.method()==='POST')writes.push(new URL(r.url()).pathname)})
  await p.goto(origin+'/#/login')
  await p.getByPlaceholder('输入校园账号').fill('club')
  await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(vault)).club)
  await click('登录')
  await p.waitForURL('**/#/home')
  const id=Number(process.env.CM_EVENT_ID)
  assert.ok(Number.isInteger(id)&&id>0)
  await p.goto(origin+'/#/events?id='+id)
  const panel=p.locator('.rehearse')
  const title=panel.locator('h3')
  const desks=panel.getByRole('spinbutton').first()
  const extra=panel.getByRole('spinbutton').last()
  const opened=()=>p.locator('.rehearsal-entry').click()
  const change=async(field,n)=>{await field.fill(String(n));await field.press('Tab')}
  const expect=async s=>title.filter({hasText:s}).waitFor()
  await p.locator('.rehearsal-entry').waitFor()
  writes.length=0
  await opened()
  await expect('首轮可以安排全部 7 组')
  assert.match(await panel.innerText(),/14 人已确认[\s\S]*1 人候补/)
  await change(desks,6)
  await expect('首轮还差 1 个工位')
  await shot('shortage')
  await click('试算加开 1 个')
  await expect('建议 1 组后移，涉及 2 人')
  assert.match(await panel.innerText(),/第 7 组 · 2 人/)
  assert.doesNotMatch(await panel.innerText(),/trial187|s001|实践小组/)
  await shot('proposal')
  for(const width of [390,320]){
   await p.setViewportSize({width,height:820})
   await p.waitForTimeout(280)
   assert.ok(await panel.evaluate(el=>[el,el.closest('.el-dialog'),document.documentElement].every(e=>e.scrollWidth<=e.clientWidth+2)),'overflow at '+width)
   await shot('proposal-'+width)
  }
  await change(extra,0)
  await expect('首轮还差 1 个工位')
  await click('首轮补至 7 个')
  await expect('首轮可以安排全部 7 组')
  console.log('PASS browser 7 teams, 6+0, 6+1, 7+0, 1366/390/320px')
  // Delay the previous response. Its result must not overwrite a more recent input.
  let held,release
  const received=new Promise(resolve=>{held=resolve})
  const resume=new Promise(resolve=>{release=resolve})
  const pattern='**/api/rehearsal?**'
  await p.route(pattern,async route=>{
    if(new URL(route.request().url()).searchParams.get('desks')!=='5')return route.continue()
    const response=await route.fetch()
    held()
    await resume
    await route.fulfill({response}).catch(()=>{})
  })
  await change(desks,5)
  await received
  await change(desks,6)
  await expect('首轮还差 1 个工位')
  release()
  await p.waitForTimeout(400)
  assert.equal(await title.innerText(),'首轮还差 1 个工位')
  await p.unroute(pattern)
  await p.context().setOffline(true)
  await panel.getByText(/网络已断开/).waitFor()
  assert.equal(await title.count(),0)
  await p.context().setOffline(false)
  await expect('首轮还差 1 个工位')
  assert.equal(await desks.inputValue(),'6')
  await click('结束预演')
  await panel.waitFor({state:'hidden'})
  await opened()
  await expect('首轮可以安排全部 7 组')
  assert.equal(await extra.inputValue(),'0')
  assert.deepEqual(writes.filter(w=>/rehearsal|create|join|edit|submit|approve|move|cancel|checkin|teams|canvas/.test(w)),[])
  assert.deepEqual(errors,[])
  console.log('PASS delayed reply, offline masking, resync, reset, no business writes')
 }catch(e){await shot('error');throw e}
 finally{await b.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
