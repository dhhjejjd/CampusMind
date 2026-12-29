// Only the synthetic fixture in short256.py may supply these accounts.
const {chromium}=require('playwright-core')
const fs=require('node:fs'),assert=require('node:assert/strict')
async function main(){
  const port=Number(process.env.CAMPUS_FIXTURE_PORT),vault=process.env.CAMPUS_UI_ACCOUNTS
  assert.ok(port>1024&&port<65536&&![18080,18081,18082,18088,18880].includes(port))
  assert.match(vault,/[/\\]cm175-[\w-]+[/\\]private-accounts\.json$/)
  const origin='http://127.0.0.1:'+port,id=process.env.CM_WISH_ID
  assert.match(id,/^[a-z0-9-]+$/i)
  const accounts=JSON.parse(fs.readFileSync(vault)),errors=[],actions=[]
  const browser=await chromium.launch(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})
  const out='work/short256'
  fs.mkdirSync(out,{recursive:true})
  try{
    const p=await browser.newPage({serviceWorkers:'block',viewport:{width:320,height:900},timezoneId:'America/New_York'})
    p.setDefaultTimeout(15000)
    p.on('pageerror',e=>errors.push(e.name))
    p.on('request',r=>{
      if(!['wishes','peer-study','study-help'].some(path=>r.url()===origin+'/compat/'+path)||r.method()!=='POST')return
      const body=new URLSearchParams(r.postData())
      if(body.get('action')==='memory'){
        assert.equal(body.toString(),'action=memory')
        return
      }
      actions.push([body.get('action'),Array.from(body.keys()).sort()])
    })
    await p.goto(origin+'/#/login')
    await p.getByPlaceholder('输入校园账号').fill('s001')
    await p.getByPlaceholder('输入密码',{exact:true}).fill(accounts.s001)
    await p.getByRole('button',{name:'登录',exact:true}).click()
    await p.waitForURL('**/#/home')
    await p.goto(origin+'/#/wishes')
    const panel=p.locator('article[data-wish="'+id+'"] [data-testid="mix-panel"]')
    const desk=p.getByTestId('peer-desk')
    const shot=async(el,name)=>{
      await el.evaluate(n=>n.scrollIntoView({block:'center',behavior:'instant'}))
      await p.waitForTimeout(200)
      assert.ok(await el.evaluate(n=>[n,document.documentElement].every(e=>e.scrollWidth<=e.clientWidth+2)),name+' overflow')
      await el.screenshot({path:out+'/'+name+'.png',animations:'disabled'})
    }
    await panel.getByTestId('mix-short').waitFor()
    await shot(panel,'intent')
    assert.equal(actions.length,0)
    await panel.getByTestId('mix-short').click()
    await panel.getByTestId('peer-window').click()
    await desk.getByTestId('peer-request').waitFor()
    await shot(desk,'request')
    const check=['shortPreview',['action','id','revision','starts','topic']]
    assert.ok((await desk.getByTestId('peer-preview').innerText()).includes('预演不占座'))
    assert.deepEqual(actions,[['short',['action','answer','consent','id','revision','starts','topic']],check])
    await desk.getByTestId('peer-request').click()
    await desk.getByTestId('peer-hold').first().waitFor()
    assert.equal(await desk.getByTestId('peer-slot').count(),2)
    await shot(desk,'matches')
    assert.deepEqual(actions[2],check)
    assert.deepEqual(actions[3],['shortRequest',['action','consent','id','operation','revision','starts','topic']])
    // Simulate a changed demand arriving after the slot list. Never display an invalid actionable slot.
    const start=Number(process.env.CM_SHORT_START)
    assert.ok(Number.isSafeInteger(start)&&start>0)
    // Keep interception enabled through both GETs. A one-shot slot route can disable
    // Chromium interception just as the page starts its follow-up demand request.
    const refresh=async(path,change)=>{
      let hits=0
      const mock=async route=>{
        hits++
        assert.equal(route.request().method(),'GET')
        const response=await route.fetch()
        assert.equal(response.status(),200,path)
        const body=await response.json()
        change(body)
        await route.fulfill({response,json:body})
      }
      const read=url=>p.waitForResponse(r=>r.url()===origin+url&&r.request().method()==='GET')
      await p.route(origin+path,mock)
      try{
        const [slots,demand]=await Promise.all([
          read('/compat/peer-study'),read('/compat/study-help'),desk.getByTestId('peer-refresh').click()
        ])
        assert.equal(slots.status(),200)
        assert.equal(demand.status(),200)
        await p.locator('[data-testid="peer-desk"][aria-busy="false"]').waitFor()
        assert.equal(hits,1,path)
      }finally{await p.unroute(origin+path,mock)}
    }
    for(const [channel,expires,count] of [['group',start+1,0],['peer',start-1,0],['peer',start,0],['peer',start+1,2]]){
      await refresh('/compat/study-help',body=>{
        assert.equal(body.items.length,1)
        Object.assign(body.items[0],{channel,expires})
      })
      assert.equal(await desk.getByTestId('peer-slot').count(),count)
      assert.equal(await desk.getByTestId('peer-hold').count(),count)
      assert.equal(await desk.getByTestId('peer-request').count(),0)
    }
    assert.deepEqual(actions.slice(4),[check,check,check,check])
    console.log('PASS changed demand responses: group, expiry before/at/after start, two matching slots')
    for(const seats of [[0,1],[0,0],[1,1]]){
      await refresh('/compat/peer-study',body=>{
        const same=body.slots.filter(slot=>slot.starts===start&&slot.topic==='boundary')
        assert.equal(same.length,2)
        same.forEach((slot,i)=>{slot.available=seats[i]})
      })
      const count=seats.filter(n=>n>0).length
      assert.equal(await desk.getByTestId('peer-slot').count(),count)
      assert.equal(await desk.getByTestId('peer-hold').count(),count)
    }
    assert.deepEqual(actions.slice(8),[check,check,check])
    console.log('PASS changing slot responses: 0/1, 0/0, 1/1 leave one, zero, two actionable seats')
    // Each rejected submission must leave the original server-side slot untouched.
    const failures=['http','invalid-json','offline','307','308','business','missing','null','mentor','stale','wrong-slot']
    let redirects=0
    await p.route(origin+'/would-resend',r=>{redirects++;return r.abort()})
    for(const failure of failures){
      const n=actions.length
      let attempted,reads=0
      const inspect=async route=>{
        if(!attempted||route.request().method()!=='GET')return route.continue()
        reads++
        const response=await route.fetch(),body=await response.json()
        const b={id:attempted.get('operation'),slot:attempted.get('slot'),topic:'boundary',starts:start,
          expires:body.now+90,state:'held',mentor:false}
        if(failure==='missing')delete b.mentor
        if(failure==='null')b.mentor=null
        if(failure==='mentor')b.mentor=true
        if(failure==='stale')b.expires=body.now
        if(failure==='wrong-slot')b.slot+='-other'
        if(['missing','null','mentor','stale','wrong-slot'].includes(failure))body.bookings.push(b)
        return route.fulfill({response,json:body})
      }
      const unavailable=async route=>{
        const form=new URLSearchParams(route.request().postData())
        if(form.get('action')!=='shortHold')return route.continue()
        attempted=form
        if(['307','308'].includes(failure))
          return route.fulfill({status:Number(failure),headers:{location:origin+'/would-resend'}})
        if(failure==='business')return route.fulfill({json:{id,operation:form.get('operation'),error:'fixture'}})
        if(['http','invalid-json'].includes(failure))
          return route.fulfill({status:failure==='http'?409:200,contentType:'application/json',body:'{'})
        return route.abort('failed')
      }
      await p.route(origin+'/compat/peer-study',inspect)
      await p.route(origin+'/compat/wishes',unavailable)
      await desk.getByTestId('peer-hold').first().click()
      await p.locator('[data-testid="peer-desk"][aria-busy="false"]').waitFor()
      await p.unroute(origin+'/compat/wishes',unavailable)
      await p.unroute(origin+'/compat/peer-study',inspect)
      assert.deepEqual(actions.slice(n).map(a=>a[0]),['shortPreview','shortHold'])
      assert.equal(redirects,0)
      assert.equal(reads,['http','invalid-json','business'].includes(failure)?0:1,failure)
      assert.equal(await desk.getByTestId('peer-accept').count(),0)
      await desk.getByTestId('peer-refresh').click()
      await desk.getByTestId('peer-hold').first().waitFor()
    }
    console.log('PASS no automatic hold resubmission; 11 transport, redirect and malformed receipt controls')
    const before=actions.length
    let dropped=false,readback=0
    const loseFirstReply=async route=>{
      const body=route.request().postData()
      if(!body||new URLSearchParams(body).get('action')!=='shortHold')return route.continue()
      assert.equal(dropped,false)
      const result=await route.fetch()
      assert.equal(result.status(),200)
      dropped=true
      await route.abort('failed')
    }
    p.on('request',request=>{
      if(dropped&&request.method()==='GET'&&request.url()===origin+'/compat/peer-study')readback++
    })
    await p.route(origin+'/compat/wishes',loseFirstReply)
    await desk.getByTestId('peer-hold').first().click()
    await desk.getByTestId('peer-accept').waitFor()
    assert.deepEqual(actions[before],check)
    assert.deepEqual(actions[before+1],['shortHold',['action','id','operation','revision','rid','slot','starts','topic']])
    assert.ok(dropped);assert.equal(readback,1)
    assert.equal(actions.length,before+2)
    await p.unroute(origin+'/compat/wishes',loseFirstReply)
    console.log('PASS dropped successful hold response, read-only recovery with no second write')
    await desk.getByTestId('peer-accept').click()
    await desk.getByTestId('peer-cancel').waitFor()
    assert.deepEqual(actions[before+2],['accept',['action','id']])
    await shot(desk,'accepted')
    await p.keyboard.press('Escape')
    await desk.waitFor({state:'hidden'})
    await panel.getByTestId('mix-decline').click()
    await panel.getByTestId('mix-short').waitFor()
    assert.deepEqual(actions.map(x=>x[0]),['short','shortPreview','shortPreview','shortRequest',
      ...Array(7).fill('shortPreview'),...Array(failures.length).fill(['shortPreview','shortHold','shortPreview']).flat(),
      'shortPreview','shortHold','accept','short'])
    assert.deepEqual(errors,[])
    console.log('PASS 320px, read-only opening, separate topic consent, exact time, hold, accept and withdraw')
  }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
