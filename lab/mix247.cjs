// For the isolated, synthetic fixture in mix247.py only.
const {chromium}=require('playwright-core'), fs=require('node:fs'), assert=require('node:assert/strict')
async function check(){
  const port=Number(process.env.CAMPUS_FIXTURE_PORT),vault=process.env.CAMPUS_UI_ACCOUNTS,id=process.env.CM_WISH_ID
  assert.ok(port>1024&&port<65536&&![18080,18081,18082,18088,18880].includes(port))
  assert.match(vault,/[/\\]cm175-[\w-]+[/\\]private-accounts\.json$/)
  assert.match(id,/^[a-z0-9-]+$/i)
  const browser=await chromium.launch(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})
  const origin='http://127.0.0.1:'+port
  try{
    const p=await browser.newPage({serviceWorkers:'block',viewport:{width:1280,height:1080}})
    const actions=[]
    await p.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort())
    p.on('request',r=>{
      if(r.url()===origin+'/compat/wishes'&&r.method()==='POST')actions.push(new URLSearchParams(r.postData()).get('action'))
    })
    await p.goto(origin+'/#/login')
    await p.getByPlaceholder('输入校园账号').fill('club')
    await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(vault)).club)
    await p.getByRole('button',{name:'登录',exact:true}).click()
    await p.waitForURL('**/#/home')
    await p.goto(origin+'/#/wishes')
    const root=p.locator('article[data-wish="'+id+'"] [data-testid="mix-panel"]')
    await root.getByTestId('mix-place').selectOption({label:'文理楼'})
    await root.getByTestId('mix-preview').click()
    const box=root.getByTestId('mix-outage')
    await box.waitFor()
    assert.deepEqual(await box.locator('dd').allInnerTexts(),['4 人','6 人'])
    assert.match(await box.innerText(),/60 分钟内/)
    assert.match(await box.innerText(),/15 分钟 · 待审批/)
    assert.match(await box.innerText(),/合计 75 分钟/)
    assert.equal(await box.locator('button,a').count(),0)
    for(const width of [1280,390,320]){
      await p.setViewportSize({width,height:940})
      await box.scrollIntoViewIfNeeded()
      assert.ok(await box.evaluate(e=>[e,document.documentElement].every(n=>n.scrollWidth<=n.clientWidth+2)))
      fs.mkdirSync('work/mix247',{recursive:true})
      await box.screenshot({path:'work/mix247/proposal-'+width+'.png',animations:'disabled'})
    }
    assert.deepEqual(actions,['mix'])
    const detail=root.getByTestId('mix-change')
    assert.equal(await detail.count(),0)
    await root.getByTestId('mix-goal').click()
    await detail.waitFor()
    assert.match(await detail.innerText(),/覆盖 4 人，变动 3 人/)
    assert.match(await detail.innerText(),/覆盖 6 人，变动 3 人/)
    assert.match(await detail.innerText(),/没有可靠的历次让位记录/)
    for(const width of [320,390,1280]){
      await p.setViewportSize({width,height:940})
      await detail.scrollIntoViewIfNeeded()
      assert.ok(await detail.evaluate(e=>[e,document.documentElement].every(n=>n.scrollWidth<=n.clientWidth+2)))
      await detail.screenshot({path:'work/mix247/change-'+width+'.png',animations:'disabled'})
    }
    await root.getByTestId('mix-recheck').click()
    await root.getByTestId('mix-outage').waitFor()
    assert.equal(await detail.count(),0)
    assert.deepEqual(actions,['mix','mix','mix'])
    console.log('PASS owner outage preview, no writes, 1280/390/320')
  }finally{await browser.close()}
}
check().catch(e=>{console.error(e.name,e.message.split('\n')[0].slice(0,130));process.exitCode=1})
