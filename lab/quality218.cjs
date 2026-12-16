// Disposable acceptance only. Do not include account values or page content in failures.
const {chromium}=require('playwright-core')
const fs=require('node:fs'), assert=require('node:assert/strict')
async function run(){
 const url=process.env.CAMPUS_UI_URL
 assert.equal(new URL(url).hostname,'127.0.0.1')
 const browser=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER})
 try {
  const p=await browser.newPage({viewport:{width:390,height:844},locale:'en-US'})
  p.setDefaultTimeout(12000)
  const findings=[]
  async function audit(name){
   if(!await p.evaluate(()=>!!window.axe))await p.addScriptTag({path:require.resolve('axe-core/axe.min.js')})
   const violations=await p.evaluate(async()=> (await window.axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}})).violations.map(v=>[v.id,v.impact,v.nodes.length]))
   console.log('audit',name,JSON.stringify(violations))
   findings.push(...violations.filter(v=>v[1]==='critical'))
  }
  await p.goto(url+'/#/login')
  await p.getByPlaceholder('输入校园账号').waitFor()
  await audit('login')
  assert(await p.evaluate(()=>{
    const buttons=[...document.querySelectorAll('.login-options button')]
    return buttons.length===2 && buttons.every(b=>b.offsetHeight>=44)
      && getComputedStyle(buttons[0]).color===getComputedStyle(buttons[1]).color
      && buttons[0].offsetTop===buttons[1].offsetTop
  }),'mobile secondary login actions')
  await p.setViewportSize({width:1440,height:900})
  await p.waitForFunction(()=>getComputedStyle(document.querySelector('.authphoto')).backgroundImage.includes('campus-panorama.webp'))
  assert((await p.request.get(url+'/assets/campus-panorama.webp')).ok())
  await p.setViewportSize({width:390,height:844})
  await p.getByPlaceholder('输入校园账号').fill('s001')
  await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS)).s001)
  await p.getByRole('button',{name:'登录',exact:true}).click()
  await p.waitForURL('**/#/home')
  await p.getByRole('heading',{name:'近期活动'}).waitFor()
  await audit('home')
  for(const width of [320,360,390,430,768,840,1024,1080,1440]){
   await p.setViewportSize({width,height:844})
   await p.waitForFunction(()=>document.querySelector('.rail').inert===(innerWidth<840||innerWidth>=1080))
   const drift=await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth)
   if(width<840)await p.waitForFunction(()=>{
     const icon=document.querySelector('#pocket-assistant .zx-float')
     return icon && icon.getBoundingClientRect().bottom<=document.querySelector('header.top').getBoundingClientRect().bottom+1
   },null,{timeout:3500})
   assert(drift<2,'overflow at '+width+' by '+drift)
  }
  await p.goto(url+'/#/security')
  await p.getByRole('button',{name:'修改密码',exact:true}).click()
  await p.getByLabel('确认新密码',{exact:true}).waitFor()
  await audit('password')
  await p.keyboard.press('Escape')
  await p.goto(url+'/#/chat')
  const question='学习求助：两节课相隔十一分钟，步行却要十二分钟'
  const input=p.locator('textarea[aria-label="给小知发消息"]:visible').first()
  await input.fill(question)
  await p.getByRole('button',{name:'转为私密求助草稿'}).click()
  const draft=p.getByTestId('help-text')
  await draft.waitFor()
  assert.equal(await draft.inputValue(),question.split('：')[1])
  console.log('PASS viewport matrix and explicit private draft transfer')
  assert.equal(findings.length,0,'critical accessibility violations')
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e.message);process.exitCode=1})
