#!/usr/bin/env node
/* Measure a controlled task with the production ActionCards component. */
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const {chromium}=require('playwright-core')

function arg(name,fallback){
  const index=process.argv.indexOf('--'+name)
  return index>=0?process.argv[index+1]:fallback
}
function percentile(values,p){
  const sorted=[...values].sort((a,b)=>a-b)
  return sorted[Math.max(0,Math.ceil(p*values.length)-1)]
}
function summary(values){
  return {
    mean_ms:Number((values.reduce((a,b)=>a+b,0)/values.length).toFixed(2)),
    p95_ms:Number(percentile(values,.95).toFixed(2)),
  }
}
function browserPath(){
  const candidates=[process.env.CAMPUS_BROWSER,process.env.CHROME_PATH,
    '/usr/bin/google-chrome','/usr/bin/chromium','/usr/bin/chromium-browser',
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'].filter(Boolean)
  return candidates.find(candidate=>fs.existsSync(candidate))
}
async function baseline(page){
  await page.locator('#baseline-open-events').click()
  await page.locator('#baseline-search').fill('阅读会')
  await page.locator('#baseline-select').click()
  await page.locator('#baseline-add').click()
  await page.locator('#baseline-confirm').click()
  await page.locator('#baseline-done').waitFor()
  return 5
}
async function actionCard(page){
  await page.getByRole('button',{name:'加入日历'}).click()
  await page.locator('#confirm-action').click()
  await page.locator('#product-done').waitFor()
  return 2
}
;(async()=>{
  const runs=Math.max(3,Number(arg('runs','10')))
  const output=arg('output')
  let server,browser
  try{
    const {createServer}=await import('vite')
    server=await createServer({
      configFile:path.resolve('ui/vite.config.ts'),
      logLevel:'silent',
      server:{host:'127.0.0.1',port:0,strictPort:false},
    })
    await server.listen()
    const address=server.httpServer.address()
    browser=await chromium.launch({headless:true,...(browserPath()?{executablePath:browserPath()}:{})})
    const page=await browser.newPage({viewport:{width:1100,height:760},reducedMotion:'reduce'})
    await page.goto(`http://127.0.0.1:${address.port}/path-cost-fixture.html`,{waitUntil:'networkidle'})
    await baseline(page)
    await page.reload({waitUntil:'networkidle'})
    await actionCard(page)
    const baselineMs=[],cardMs=[]
    for(let index=0;index<runs;index++){
      await page.reload({waitUntil:'networkidle'})
      let started=performance.now()
      const baselineInteractions=await baseline(page)
      baselineMs.push(performance.now()-started)
      await page.reload({waitUntil:'networkidle'})
      started=performance.now()
      const cardInteractions=await actionCard(page)
      cardMs.push(performance.now()-started)
      assert.equal(baselineInteractions,5)
      assert.equal(cardInteractions,2)
    }
    const result={
      kind:'controlled-browser-interaction-benchmark',
      disclaimer:'Synthetic task data in a controlled fixture; uses the production ActionCards.vue component, but is not a field user study.',
      utc:new Date().toISOString(),
      browser:browser.version(),
      viewport:'1100x760',
      runs,
      component:'ui/src/components/ActionCards.vue',
      fixture:'ui/path-cost-fixture.html',
      paths:{
        conventional_list_flow:{interactions:5,...summary(baselineMs)},
        controlled_action_card:{interactions:2,...summary(cardMs)},
      },
      comparison:{
        interactions_saved:3,
        interaction_reduction_percent:60,
        timing_note:'Wall time includes Playwright action dispatch and is secondary to intentional interaction count.',
      },
    }
    const rendered=JSON.stringify(result,null,2)+'\n'
    if(output){fs.mkdirSync(path.dirname(output),{recursive:true});fs.writeFileSync(output,rendered,'utf8')}
    process.stdout.write(rendered)
  }finally{
    if(browser)await browser.close()
    if(server)await server.close()
  }
})().catch(error=>{console.error(error);process.exitCode=1})
