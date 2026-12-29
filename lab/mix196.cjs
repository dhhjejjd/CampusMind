// Run only via mix196.py, with the disposable localhost demo and synthetic accounts.
const {chromium}=require('playwright-core'),fs=require('node:fs'),assert=require('node:assert/strict')
async function main(){
  const port=Number(process.env.CAMPUS_FIXTURE_PORT),vault=process.env.CAMPUS_UI_ACCOUNTS
  assert.ok(port>1024&&port<65536&&![18080,18081,18082,18088,18880].includes(port))
  assert.match(vault,/[/\\]cm175-[\w-]+[/\\]private-accounts\.json$/)
  const origin='http://127.0.0.1:'+port,id=process.env.CM_WISH_ID,out=process.env.OUT||'work/mix196'
  assert.match(id,/^[a-z0-9-]+$/i)
  const accounts=JSON.parse(fs.readFileSync(vault)),errors=[],actions=[]
  fs.mkdirSync(out,{recursive:true})
  const b=await chromium.launch(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})
  const endpoint=origin+'/compat/wishes'
  const wait=(p,method)=>p.waitForResponse(r=>r.url()===endpoint&&r.request().method()===method)
  async function load(user,width){
    const p=await b.newPage({serviceWorkers:'block',viewport:{width,height:1140},timezoneId:'America/New_York'})
    p.setDefaultTimeout(12000)
    p.on('pageerror',e=>errors.push(e.name))
    p.on('request',r=>{
      if(r.url()===endpoint&&r.method()==='POST')actions.push(new URLSearchParams(r.postData()).get('action'))
    })
    await p.goto(origin+'/#/login')
    await p.getByPlaceholder('输入校园账号').fill(user)
    await p.getByPlaceholder('输入密码',{exact:true}).fill(accounts[user])
    await p.getByRole('button',{name:'登录',exact:true}).click()
    await p.waitForURL('**/#/home')
    const read=wait(p,'GET')
    await p.goto(origin+'/#/wishes')
    const wish=(await (await read).json()).find(w=>String(w.id)===id)
    assert.equal(wish.mixTopic,'boundary')
    const panel=p.locator('article[data-wish="'+id+'"] [data-testid="mix-panel"]')
    await panel.waitFor()
    const el=k=>panel.getByTestId('mix-'+k)
    return {p,panel,wish,el,click:k=>el(k).click()}
  }
  async function shot({p,panel},name){
    await panel.evaluate(n=>n.scrollIntoView({block:'center',behavior:'instant'}))
    await p.waitForTimeout(240)
    assert.ok(await panel.evaluate(n=>[n,document.documentElement].every(e=>e.scrollWidth<=e.clientWidth+2)),name+' overflow')
    await panel.screenshot({path:out+'/'+name+'.png',animations:'disabled'})
  }
  try{
    const club=await load('club',1280)
    const {p,el,click}=club
    async function preview(button,status=200){
      const result=wait(p,'POST')
      await click(button)
      const response=await result
      assert.equal(response.status(),status)
      const form=new URLSearchParams(response.request().postData())
      assert.equal(form.get('action'),'mix')
      assert.equal(form.get('id'),id)
      assert.equal(form.get('place'),'文理楼')
      if(status===409){
        await el('stale').waitFor()
        assert.equal(await el('result').count(),0)
      }else{
        await el('demo').waitFor()
        assert.equal(await el('demo').innerText(),'模拟数据')
      }
      return form
    }
    async function coverage(expected){
      const values=await Promise.all(['baseline','withoutB','withPeer'].map(k=>el(k).getAttribute('data-covered')))
      assert.deepEqual(values.map(Number),expected)
      assert.match(await el('budget').innerText(),/预计用.*分钟覆盖/)
      assert.doesNotMatch(await el('result').innerText(),/s001|s002|trial196_mentor/)
    }
    assert.ok(await el('preview').isDisabled())
    await el('place').selectOption({label:'文理楼'})
    assert.equal((await preview('preview')).has('snapshot'),false)
    await coverage([6,4,6])
    await shot(club,'six')
    await click('withoutB')
    assert.equal(await el('withoutB').getAttribute('aria-pressed'),'true')
    await p.setViewportSize({width:390,height:1140})
    await shot(club,'four')
    await click('withPeer')
    assert.deepEqual(actions,['mix'])
    const snapshot=(await preview('recheck')).get('snapshot')
    assert.match(snapshot,/^[0-9a-f]{64}$/)
    await coverage([6,4,6])
    await shot(club,'restored')

    const student=await load('s001',320)
    assert.equal(student.wish.mixOnline,true)
    await student.el('decline').waitFor()
    await shot(student,'student')
    const answer=wait(student.p,'POST'),updated=wait(student.p,'GET')
    await student.click('decline')
    const reply=await answer
    assert.equal(reply.status(),200)
    const form=new URLSearchParams(reply.request().postData())
    assert.equal(form.get('answer'),'no')
    assert.equal(form.get('revision'),String(student.wish.mixVersion))
    const next=(await (await updated).json()).find(w=>String(w.id)===id)
    assert.ok(next.mixEligible&&!next.mixOnline&&next.mixVersion>student.wish.mixVersion)
    assert.ok(next.mine.some(v=>Number(v.slot_no)===2&&v.answer==='yes'))
    await student.el('allow').waitFor()
    assert.equal((await preview('recheck',409)).get('snapshot'),snapshot)
    await shot(club,'stale')
    assert.equal((await preview('preview')).has('snapshot'),false)
    await coverage([6,4,5])
    await p.setViewportSize({width:320,height:1140})
    await shot(club,'five')
    const onlyA=await load('s002',390)
    assert.equal(onlyA.wish.mixEligible,false)
    assert.equal(await onlyA.el('allow').count(),0)
    assert.deepEqual(actions,['mix','mix','online','mix','mix'])
    assert.deepEqual(errors,[])
    console.log('PASS demo 6/4/6 then 5, stale snapshot cleared, withdrawal preserves B vote, B maybe ineligible, 1280/390/320px')
  }finally{await b.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
