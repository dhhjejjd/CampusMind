// Verify the offline internal review page without opening live accounts.
const assert=require('node:assert/strict')
const fs=require('node:fs'),path=require('node:path')
const {pathToFileURL}=require('node:url')
const {chromium}=require('playwright-core')
const dir=path.resolve(__dirname,'../docs/acceptance198')
const read=name=>JSON.parse(fs.readFileSync(path.join(dir,name+'.json'),'utf8'))
const playback=read('replay'),batch=read('run'),times=read('http')
async function main(){
 assert.equal(batch.sha256['ROOT.war'],times.war)
 assert.equal(read('no-data').status,'NO_DATA')
 assert.equal(Object.keys(batch.isolated).length,6)
 const browser=await chromium.launch(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})
 try{
  for(const width of [1440,390,320]){
   const page=await browser.newPage({viewport:{width,height:900},offline:true})
   const errors=[]
   page.on('pageerror',e=>errors.push(e.message))
   page.on('request',r=>{if(!r.url().startsWith('file:'))errors.push('unexpected remote request')})
   await page.goto(pathToFileURL(path.join(dir,'index.html')).href)
   for(const [i,value] of playback.projected_path.entries()){
    await page.locator('button').nth(i).click()
    assert.equal(await page.locator('#amount').innerText(),String(value))
    assert.equal(await page.locator('#bars span:not([class=""])').count(),value)
    await page.evaluate(()=>Promise.all(Array.from(document.images,im=>im.decode())))
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
   }
   const text=await page.locator('main').innerText()
   for(const v of [playback.equal_budget.mix_covered,playback.equal_budget.minutes_saved,playback.comparison.mix.projected_covered])
    assert.ok(text.includes(v.toLocaleString('en-US')))
   for(const x of Object.values(times.samples)){
    assert.equal(x.milliseconds.length,60)
    assert.equal(x.p95,[...x.milliseconds].sort((a,b)=>a-b)[56])
    assert.ok(text.includes(x.p95.toFixed(2)))
   }
   for(const link of await page.locator('a').evaluateAll(links=>links.map(a=>a.getAttribute('href'))))
    assert.ok(fs.statSync(path.join(dir,link)).isFile())
   assert.deepEqual(errors,[])
   if(process.env.OUT)await page.screenshot({path:path.join(process.env.OUT,'review-'+width+'.png')})
   await page.close()
   console.log('PASS offline review',width,'px, four states, assets, KPI and links')
  }
 }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
