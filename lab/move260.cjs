// Synthetic student only. Deliberately discard a committed HTTP response.
const {chromium}=require('playwright-core')
const fs=require('node:fs'),assert=require('node:assert/strict')
async function main(){
  const port=Number(process.env.CAMPUS_FIXTURE_PORT),vault=process.env.CAMPUS_UI_ACCOUNTS
  assert.ok(port>1024&&port<65536&&![18080,18081,18082,18088,18880].includes(port))
  assert.match(vault,/[/\\]cm175-[\w-]+[/\\]private-accounts\.json$/)
  const origin='http://127.0.0.1:'+port
  const accounts=JSON.parse(fs.readFileSync(vault)),errors=[]
  const browser=await chromium.launch(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})
  const out='work/move260'
  fs.mkdirSync(out,{recursive:true})
  try{
    const p=await browser.newPage({serviceWorkers:'block',viewport:{width:360,height:850}})
    p.setDefaultTimeout(15000)
    p.on('pageerror',e=>errors.push(e.name))
    let writes=0,offline=false,committed=false
    await p.route('**/api/state',r=>offline?r.abort('internetdisconnected'):r.continue())
    await p.route('**/api/ack?*',async r=>{
      writes++
      const result=await r.fetch({maxRetries:0})
      committed=result.ok()&&(await result.json()).choice==='decline'
      offline=true
      await r.abort('failed')
    })
    await p.goto(origin+'/?profile=blind-review#/login')
    await p.getByPlaceholder('输入校园账号').fill('s001')
    await p.getByPlaceholder('输入密码',{exact:true}).fill(accounts.s001)
    await p.getByRole('button',{name:'登录',exact:true}).click()
    await p.waitForURL(url=>url.hash==='#/home')
    await p.goto(origin+'/?profile=blind-review#/notices')
    const task=p.getByTestId('move-task')
    await task.waitFor()
    assert.equal(await p.locator('html').getAttribute('data-campus-profile'),'blind-review')
    const profile=JSON.parse(fs.readFileSync('android/assets/profiles/blind-review.json','utf8'))
    const place=process.env.CM_MOVE_PLACE
    const alias=profile.venueAliases[place]
    assert.ok(alias&&alias!==place)
    const location=await task.locator('p').first().innerText()
    assert.ok(location.startsWith(alias+' ')&&!location.includes(place))
    assert.ok(await task.evaluate(n=>[n,document.documentElement].every(e=>e.scrollWidth<=e.clientWidth+2)))
    await task.screenshot({path:out+'/choose.png',animations:'disabled'})
    await task.getByRole('button',{name:'无法到场，拒绝替代'}).click()
    await p.getByRole('button',{name:'发送回执'}).click()
    await p.getByText('答复结果待核对',{exact:false}).first().waitFor()
    assert.ok(committed&&offline&&writes===1)
    offline=false
    await p.evaluate(()=>window.dispatchEvent(new Event('online')))
    await p.getByTestId('move-receipt').waitFor()
    await p.getByTestId('move-receipt').screenshot({path:out+'/restored.png',animations:'disabled'})
    await p.reload()
    await p.getByTestId('move-receipt').getByText(alias+' · 无法到场，拒绝替代',{exact:true}).waitFor()
    assert.equal(await task.count(),0)
    assert.equal(writes,1)
    assert.deepEqual(errors,[])
    console.log('PASS web lost response, interrupted read, online recovery, reload, one POST at 360px')
  }finally{await browser.close()}
}
main().catch(e=>{console.error(e.name,e.message.slice(0,450));process.exitCode=1})
