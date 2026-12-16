const {chromium}=require('playwright-core')
const assert=require('node:assert/strict')
const {pathToFileURL}=require('node:url')
const path=require('node:path')
;(async()=>{
 const b=await chromium.launch(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})
 try{
  const p=await b.newPage()
  await p.context().setOffline(true)
  await p.goto(pathToFileURL(path.resolve('competition/rehearsal252.html')).href)
  for(const width of [320,390,1440]){
   await p.setViewportSize({width,height:844})
   for(const [i,name] of ['normal','capacity','interruption'].entries()){
    await p.locator('nav button').nth(i).click()
    assert.equal(await p.locator('li').count(),5)
    assert((await p.locator('code').innerText()).endsWith(name))
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
   }
  }
  await p.locator('#run').click()
  await p.waitForFunction(()=>document.querySelector('time').textContent==='03:59',null,{timeout:5000})
  await p.locator('#run').click()
  await p.locator('#reset').click()
  assert.equal(await p.locator('time').innerText(),'04:00')
  console.log('PASS offline, three rehearsals, widths, timer and reset')
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
