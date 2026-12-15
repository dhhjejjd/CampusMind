// Only for the synthetic service launched by venue_http181.py.
const fs=require('node:fs'),assert=require('node:assert/strict'),{chromium}=require('playwright-core')
async function run(){
 const port=Number(process.env.CAMPUS_FIXTURE_PORT)
 const creds=process.env.CAMPUS_UI_ACCOUNTS
 assert.ok(port>1024&&port<65536&&![18080,18081,18082,18088,18880].includes(port))
 assert.match(creds,/[/\\]cm175-[\w-]+[/\\]private-accounts\.json$/)
 const secret=JSON.parse(fs.readFileSync(creds)).club2
 const root='http://127.0.0.1:'+port+'/',out=process.env.OUT||'work/venue181'
 fs.mkdirSync(out,{recursive:true})
 const b=await chromium.launch({...(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'}),args:['--enable-unsafe-swiftshader']})
 try{
  const p=await b.newPage({viewport:{width:1366,height:880}})
  p.setDefaultTimeout(10000)
  const calls=[]
  p.on('request',r=>{if(r.url().includes('/api/venue')&&r.method()==='POST')calls.push(new URL(r.url()).pathname)})
  await p.goto(root+'#/login')
  await p.getByPlaceholder('输入校园账号').fill('club2')
  await p.getByPlaceholder('输入密码',{exact:true}).fill(secret)
  await p.getByRole('button',{name:'登录',exact:true}).click()
  await p.waitForURL('**/#/home')
  await p.goto(root+'#/venues')
  const section=p.locator('.impact')
  await section.locator('.picker select').selectOption('3')
  await section.getByPlaceholder('投影，无障碍入口').fill('投影')
  await section.getByText('比较场地与时段').click()
  const choices=section.locator('.choices button')
  await choices.first().waitFor()
  assert.equal(await choices.count(),4)
  await choices.last().click()
  assert.equal(await section.locator('.next button').count(),0)
  await choices.nth(1).click()
  assert.deepEqual(calls,[])
  await section.getByRole('button',{name:/预览换至/}).click()
  const submit=section.getByText('确认预览并提交')
  await submit.waitFor()
  const map=section.locator('.venue-route')
  await map.waitFor()
  for(const width of [390,1366]){
   await p.setViewportSize({width,height:880})
   await p.waitForTimeout(320)
   assert.equal(await p.locator('.zx-float').count(),0)
   assert.ok(await p.getByRole('button',{name:'打开小知助手'}).isVisible())
   assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
   assert.ok(await section.evaluate(s=>s.scrollWidth<=s.clientWidth+1))
   assert.ok(await map.evaluate(s=>getComputedStyle(s).backgroundImage==='none'&&s.querySelector('input').offsetWidth<=22))
   await section.screenshot({path:out+'/owner-'+width+'.png'})
  }
  assert.deepEqual(calls,['/api/venuePreview'])
  await submit.click()
  await section.getByText(/已提交校方复核/).waitFor()
  assert.deepEqual(calls,['/api/venuePreview','/api/venueSubmit'])
  console.log('PASS live owner UI 4 scenarios, delay read-only, one preview and one application')
 }finally{await b.close()}
}
run().catch(e=>{console.error(e.name,e.message.split('\n')[0],e.stack.split('\n').filter(s=>s.includes('venue_live181.cjs')).slice(-1));process.exitCode=1})
