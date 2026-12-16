const {chromium}=require('playwright-core')
const assert=require('node:assert/strict')
const fs=require('node:fs')
async function run(){
 const port=Number(process.env.CAMPUS_FIXTURE_PORT),vault=process.env.CAMPUS_UI_ACCOUNTS
 assert(port>1024 && port<65536 && ![18080,18081,18082,18088,18880].includes(port))
 assert.match(vault,/[/\\]cm175-[\w-]+[/\\]private-accounts\.json$/)
 const origin='http://127.0.0.1:'+port
 const b=await chromium.launch(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})
 try{
  const p=await b.newPage({viewport:{width:390,height:844},serviceWorkers:'block'})
  p.setDefaultTimeout(16000)
  await p.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort())
  await p.goto(origin+'/#/login')
  await p.getByPlaceholder('输入校园账号').fill('s001')
  await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(vault)).s001)
  await p.getByRole('button',{name:'登录',exact:true}).click()
  await p.waitForURL('**/#/home')
  const box=p.locator('.home-ask input')
  const draft='调整时间前先向我确认'
  await box.fill(draft)
  const writes=[]
  p.on('request',r=>{if(r.method()==='POST')writes.push(new URL(r.url()).pathname)})
  await p.context().setOffline(true)
  const read=()=>p.evaluate(async()=>{try{return (await fetch('/api/board',{cache:'no-store'})).ok}catch{return false}})
  assert.equal(await read(),false)
  assert.equal(await box.inputValue(),draft)
  await p.context().setOffline(false)
  assert.equal(await read(),true)
  assert.equal(await box.inputValue(),draft)
  assert.deepEqual(writes.filter(x=>/join|confirm|attendance|ack$|wishes|chat/i.test(x)),[])
  console.log('PASS simulated offline: public read unavailable, draft retained, no auto-submit, read recovered')
 }finally{await b.close()}
}
run().catch(e=>{console.error('FAIL',e.name,e.message.split('\n')[0].slice(0,100));process.exitCode=1})
