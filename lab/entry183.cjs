// Disposable fixture only. Real API for login, sample intro and fail-closed mode.
// Capture uses a browser test pattern and intercepted responses, never an actual face.
const assert=require('node:assert/strict'),fs=require('node:fs'),{chromium}=require('playwright-core')
async function main(){
 const port=Number(process.env.CAMPUS_FIXTURE_PORT),vault=process.env.CAMPUS_UI_ACCOUNTS
 assert.ok(port>1024&&port<65536&&![18080,18081,18082,18088,18880].includes(port))
 assert.match(vault,/[/\\]cm175-[\w-]+[/\\]private-accounts\.json$/)
 const origin='http://127.0.0.1:'+port,out=process.env.OUT||'work/entry183'
 fs.mkdirSync(out,{recursive:true})
 const b=await chromium.launch({args:['--use-fake-device-for-media-stream'],...(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})})
 try{
  const p=await b.newPage({serviceWorkers:'block'})
  const click=(name)=>p.getByRole('button',{name,exact:true}).click()
  const shot=name=>p.screenshot({path:out+'/'+name+'.png'})
  await p.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort())
  await p.addInitScript(()=>{
   window.captures=0
   const old=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices)
   navigator.mediaDevices.getUserMedia=(...args)=>{window.captures++;return old(...args)}
  })
  p.setDefaultTimeout(10000)
  await p.goto(origin+'/#/login')
  for(const width of [1366,390,320]){
   await p.setViewportSize({width,height:width===1366?860:740})
   await p.locator('.face-entry').waitFor()
   await p.evaluate(()=>document.fonts.ready)
   await shot('login'+width)
   assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth&&[...document.querySelectorAll('.switcher button')].every(el=>el.scrollWidth<=el.clientWidth+1)))
   const resp=p.waitForResponse(r=>r.url().endsWith('/api/face/prepare'))
   await click('刷脸登录')
   const reply=await resp
   assert.equal(reply.status(),200)
   assert.deepEqual(await reply.json(),{state:'unavailable'})
   await p.getByText('暂时不能刷脸',{exact:true}).waitFor()
   assert.equal(await p.locator('input,video,.device-login').count(),0)
   assert.equal(await p.evaluate(()=>window.captures),0)
   await shot('face'+width)
   await click('用账号登录')
  }
  console.log('PASS 1366/390/320 direct face entry, no credentials, camera off, real service unavailable, password fallback')
  await p.setViewportSize({width:1366,height:900})
  await p.getByPlaceholder('输入校园账号').fill('s003')
  await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(vault)).s003)
  const state=p.waitForResponse(r=>r.url().endsWith('/api/state')&&r.ok())
  await click('登录')
  await p.waitForURL('**/#/home')
  const samples=(await (await state).json()).events.filter(e=>e.sample_intro)
  assert.equal(samples.length,24)
  assert.equal(new Set(samples.map(e=>e.place)).size,10)
  for(const place of ['五人制足球场','游泳馆']){
   const e=samples.find(e=>e.place===place)
   await p.goto(origin+'/#/events?id='+e.id)
   await p.locator('.sample-intro p').getByText(e.sample_intro).waitFor()
   await p.locator('.sample-intro small').getByText(/不代表学校实际安排/).waitFor()
   await p.waitForTimeout(450)
   await shot('sample'+e.id)
  }
  console.log('PASS seed 24 then 0, 10 places through authenticated state, deep links, activity descriptions and sample labels')
  let enrolled=false,key='',signed=false
  await p.context().grantPermissions(['camera'],{origin})
  await p.route('**/api/face/manage',r=>r.fulfill({json:{enrolled}}))
  await p.route('**/api/face/prepare',r=>r.fulfill({json:enrolled&&r.request().headers()['x-face-device']===key?{state:'ready',challenge:'a'.repeat(43)}:{state:'setup'}}))
  await p.route('**/api/face/register',r=>{
   const h=r.request().headers()
   key=h['x-face-device']
   enrolled=!!h['x-setup-proof']&&key?.length===122&&h['x-consent']==='face-enrollment-v1'
   return r.fulfill({json:{enrolled}})
  })
  await p.route('**/api/face/login',r=>{
   const h=r.request().headers()
   signed=h['x-face-device']===key&&h['x-face-proof']?.length===86&&!h.authorization&&!h['x-setup-proof']
   return r.fulfill({status:401,json:{ok:false}})
  })
  await p.goto(origin+'/#/profile')
  await click('开启刷脸登录')
  assert.equal(await p.locator('video').count(),0)
  await p.getByText(/我同意保存本人的加密照片/).click()
  await click('拍摄并提交')
  await p.getByPlaceholder('当前账号密码').fill('synthetic-confirmation')
  await click('确认登记')
  await p.getByRole('button',{name:'移除登记'}).waitFor()
  assert.ok(enrolled)
  await p.evaluate(()=>sessionStorage.clear())
  await p.goto(origin+'/#/login')
  await p.reload()
  await click('刷脸登录')
  await click('同意并打开摄像头')
  await click('拍摄并提交')
  await p.getByText('本次未能确认身份').waitFor()
  assert.ok(signed)
  assert.equal(await p.locator('video,input').count(),0)
  console.log('PASS synthetic camera contract only: setup confirmation, signed capture without login password, rejected match stops camera')
 }finally{await b.close()}
}
main().catch(e=>{console.error(e.name,e.message.split('\n')[0],e.stack.split('\n').filter(x=>x.includes('entry183.cjs')).slice(-1));process.exitCode=1})
