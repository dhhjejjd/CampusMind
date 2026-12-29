// Disposable fixture from demand195.py only. Four students already opted in.
const {chromium}=require('playwright-core'),fs=require('node:fs'),assert=require('node:assert/strict')
async function main(){
  const port=Number(process.env.CAMPUS_FIXTURE_PORT),vault=process.env.CAMPUS_UI_ACCOUNTS
  assert.ok(port>1024&&port<65536&&![18080,18081,18082,18088,18880].includes(port))
  assert.match(vault,/[/\\]cm175-[\w-]+[/\\]private-accounts\.json$/)
  const origin='http://127.0.0.1:'+port,out=process.env.OUT||'work/demand195'
  const accounts=JSON.parse(fs.readFileSync(vault)),errors=[],writes=[]
  fs.mkdirSync(out,{recursive:true})
  const b=await chromium.launch(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})
  const el=(p,k)=>p.locator('[data-testid="demand-'+k+'"]:visible')
  const click=(p,k)=>el(p,k).click()
  async function open(uid,width){
    const p=await b.newPage({serviceWorkers:'block',viewport:{width,height:930},timezoneId:'America/New_York'})
    p.setDefaultTimeout(11000)
    p.on('pageerror',e=>errors.push(e.name))
    p.on('request',req=>{
      if(req.url()!==origin+'/compat/demand')return
      const f=new URLSearchParams(req.postData())
      if(f.get('action')!=='read')writes.push(f.get('action'))
      if(['text','answer','student','uid'].some(k=>f.has(k)))errors.push('private field')
    })
    await p.goto(origin+'/#/login')
    await p.getByPlaceholder('输入校园账号').fill(uid)
    await p.getByPlaceholder('输入密码',{exact:true}).fill(accounts[uid])
    await p.getByRole('button',{name:'登录',exact:true}).click()
    await p.waitForURL('**/#/home')
    if(uid==='club'){
      await p.goto(origin+'/#/wishes')
      await click(p,'open')
    }else{
      await p.locator('.learn-entry').click()
      await p.locator('.lesson [data-testid="help-open"]').click()
      await p.getByTestId('help-mine').click()
      await p.locator('[data-testid="demand-open"][data-topic="boundary"]').click()
    }
    return p
  }
  async function shot(p,name){
    const panel=el(p,'panel')
    await p.waitForTimeout(360)
    assert.ok(await panel.evaluate(n=>[n,document.documentElement].every(e=>e.scrollWidth<=e.clientWidth+2)),name+' overflow')
    await p.screenshot({path:out+'/'+name+'.png',animations:'disabled'})
  }
  try{
    const club=await open('club',1220)
    await el(club,'empty').waitFor()
    const student=await open('s001',390)
    await click(student,'optin')
    await shot(student,'consent')
    await click(student,'cancel')
    assert.deepEqual(writes,[])
    async function consent(){
      await click(student,'optin')
      await click(student,'confirm')
      await el(student,'optout').waitFor()
      await click(club,'refresh')
      await el(club,'plan').waitFor()
      assert.match(await el(club,'boundary').innerText(),/5–9 人/)
      assert.doesNotMatch(await el(club,'panel').innerText(),/s00\d/)
    }
    await consent()
    await click(student,'optout')
    await el(student,'optin').waitFor()
    await click(club,'refresh')
    await el(club,'empty').waitFor()
    await student.setViewportSize({width:320,height:900})
    await consent()
    await shot(student,'progress')
    await shot(club,'overview')
    await club.setViewportSize({width:390,height:930})
    await click(club,'plan')
    const starts=Math.floor(Date.now()/60000)*60+3*86400
    const local=new Date((starts+28800)*1000).toISOString().slice(0,16)
    await el(club,'start').fill(local)
    await el(club,'place').selectOption({label:'文理楼'})
    await el(club,'capacity').fill('31')
    assert.ok(await el(club,'review').isDisabled())
    await el(club,'capacity').fill('8')
    await shot(club,'plan')
    await click(club,'review')
    await shot(club,'review')
    assert.deepEqual(writes,['optin','optout','optin'])
    const pending=club.waitForResponse(r=>r.url()===origin+'/compat/demand'&&new URLSearchParams(r.request().postData()).get('action')==='draft')
    await click(club,'confirm')
    const response=await pending
    assert.equal(response.status(),200)
    const form=new URLSearchParams(response.request().postData())
    assert.equal(Number(form.get('starts')),starts)
    assert.equal(form.get('topic'),'boundary')
    assert.equal(form.get('place'),'文理楼')
    assert.equal(form.get('capacity'),'8')
    const {event}=await response.json()
    assert.ok(event>0)
    await el(club,'manage').waitFor()
    await shot(club,'draft')
    await click(club,'manage')
    await club.waitForURL('**/#/events?id='+event)
    await click(student,'refresh')
    await el(student,'panel').locator('xpath=self::*[@aria-busy="false"]').waitFor()
    assert.equal(await el(student,'service').count(),0)
    await click(student,'solve')
    await click(student,'confirm')
    await student.getByTestId('help-items').getByText(/已标为我会了/).waitFor()
    assert.equal(await el(student,'open').count(),0)
    assert.deepEqual(writes,['optin','optout','optin','draft','solve'])
    assert.deepEqual(errors,[])
    console.log('PASS 4/5 threshold, explicit opt-in and withdrawal, 320/390 px, Beijing time, one confirmed draft, no private draft published, solved')
  }finally{await b.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
